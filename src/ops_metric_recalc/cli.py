"""命令行入口：run-once 跑一场会，doctor 自检环境。

run-once 的主路径（输入 → 处理 → 可核对产物）：
    会议投递目录 → 音频解码 → 转写片段（锚点交叉校验）→ 指标四元组
      → 系统侧权威记录 → 按口径复算 → 差异归因 → out/<MEETING_ID>/ 差异清单
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from .alias_table import AliasEntry, TableFormatError, load_alias_table
from .audio import AudioDecodeError, decode_audio, ffmpeg_available
from .caliber.attribute import attribute
from .caliber.recalc import load_calibers
from .config import ENV_SPEC, Config
from .extract import extract_quads
from .indicator_table import IndicatorFact, load_indicator_facts
from .report.export import export_recalc_table, export_undecided, format_timestamp
from .transcript import TranscriptError, load_transcript

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_INBOX = PROJECT_ROOT / "tests" / "samples" / "meeting-inbox"
DEFAULT_CALIBERS = PROJECT_ROOT / "src" / "ops_metric_recalc" / "data" / "calibers.seed.json"
RECORDING_SUFFIXES = (".wav", ".mp3", ".m4a", ".flac")


def _find_indicator_export(meeting_dir: Path) -> Path | None:
    """挑运营部导出的指标表：排除别名词表 / 参会名单 / 议程这三张辅助表。"""
    tables = [
        path
        for path in sorted(meeting_dir.iterdir())
        if path.suffix.lower() in (".xlsx", ".csv")
        and not any(key in path.name for key in ("alias", "attendees", "agenda"))
    ]
    if not tables:
        return None
    preferred = [path for path in tables if path.name.startswith("indicator-values")]
    # xlsx 优先于 csv：xlsx 保留合并单元格与多表头的信息更完整
    ordered = sorted(preferred or tables, key=lambda path: (path.suffix.lower() != ".xlsx", path.name))
    return ordered[0]


def _find(meeting_dir: Path, suffixes: tuple[str, ...], exclude: str = "") -> Path | None:
    for path in sorted(meeting_dir.iterdir()):
        if path.suffix.lower() not in suffixes:
            continue
        if exclude and exclude in path.name:
            continue
        return path
    return None


def _meeting_dir(meeting_id: str, inbox: Path) -> Path:
    path = inbox / meeting_id
    if not path.is_dir():
        raise FileNotFoundError(f"投递目录下没有这场会：{path}")
    return path


def _audit_path(project_root: Path) -> Path:
    path = project_root / "audit" / "recalc-ledger.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def cmd_run_once(args: argparse.Namespace) -> int:
    config = Config.load(PROJECT_ROOT / ".env")
    inbox = Path(args.inbox) if args.inbox else Path(config.get("MEETING_INBOX_DIR") or DEFAULT_INBOX)
    project_root = Path(args.out_root) if args.out_root else PROJECT_ROOT
    meeting_dir = _meeting_dir(args.meeting_id, inbox)

    recording = _find(meeting_dir, RECORDING_SUFFIXES)
    if recording is None:
        print(f"[失败] 投递目录 {meeting_dir.name} 下没有录音文件", file=sys.stderr)
        return 2

    alias_file = meeting_dir / "indicator-aliases.xlsx"
    if not alias_file.is_file():
        print(f"[失败] 缺少指标别名词表 indicator-aliases.xlsx", file=sys.stderr)
        return 2

    try:
        aliases: list[AliasEntry] = load_alias_table(alias_file)
        audio = decode_audio(recording)
        transcript = load_transcript(meeting_dir, audio)
    except (TableFormatError, AudioDecodeError, TranscriptError) as exc:
        print(f"[失败] {exc}", file=sys.stderr)
        return 2

    if not transcript.segments:
        print(f"[失败] 转写片段全部被拒收（{transcript.unanchored_count} 条）", file=sys.stderr)
        return 3

    export_file = _find_indicator_export(meeting_dir)
    if export_file is None:
        print("[失败] 投递目录下没有运营部导出的指标表（*.xlsx / *.csv）", file=sys.stderr)
        return 2

    period = args.period or "2026-10"
    try:
        calibers = load_calibers(DEFAULT_CALIBERS)
        facts = load_indicator_facts(export_file, period, calibers.component_aliases)
    except (TableFormatError, RuntimeError) as exc:
        print(f"[失败] 取数或口径表不可用：{exc}", file=sys.stderr)
        return 2

    outcome = extract_quads(transcript.segments, aliases)
    facts_by_code = {fact.indicator_code: fact for fact in facts}
    facts_by_period = {fact.indicator_code: fact for fact in facts if fact.period == period}

    rows: list[dict] = []
    undecided: list[dict] = []
    ledger: list[dict] = []

    for quad in outcome.quads:
        fact: IndicatorFact | None = facts_by_period.get(quad.indicator_code) or facts_by_code.get(
            quad.indicator_code
        )
        result = attribute(
            indicator_code=quad.indicator_code,
            spoken_value=quad.value,
            spoken_caliber=quad.caliber_code,
            system_value=fact.value if fact else None,
            system_caliber=fact.caliber_code if fact else "",
            fact=fact,
            calibers=calibers.specs,
        )
        spec_version = _caliber_version(calibers, quad.indicator_code, quad.caliber_code)
        base_row = {
            "指标编码": quad.indicator_code,
            "指标名称": quad.indicator_name,
            "会上值": quad.value,
            "系统值": result.system_value,
            "复算值": result.recalc_value,
            "差异": result.diff,
            "归因": result.attribution,
            "口径": f"会上{quad.caliber_code or '未登记'}/系统{result.system_caliber or '未登记'}",
            "证据时间戳": format_timestamp(quad.evidence_start_ms),
            "证据原话": quad.evidence_quote,
            "置信度": quad.confidence,
            "口径版本": f"{quad.caliber_code} v{spec_version}" if spec_version else "",
            "来源引用": fact.source_ref if fact else "",
        }
        ledger.append(
            {
                "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "meeting_id": args.meeting_id,
                "indicator_code": quad.indicator_code,
                "spoken_value": quad.value,
                "system_value": result.system_value,
                "recalc_value": result.recalc_value,
                "diff": result.diff,
                "attribution": result.attribution,
                "reason_code": result.reason_code,
                "caliber_spoken": quad.caliber_code,
                "caliber_system": result.system_caliber,
                "evidence_start_ms": quad.evidence_start_ms,
                "evidence_quote": quad.evidence_quote,
                "confidence": quad.confidence,
                "origin": quad.origin,
            }
        )
        if result.attribution == "不可判定":
            undecided.append(
                {
                    "指标编码": quad.indicator_code,
                    "指标名称": quad.indicator_name,
                    "会上值": quad.value,
                    "原因码": result.reason_code,
                    "原因": result.detail,
                    "证据时间戳": base_row["证据时间戳"],
                    "证据原话": quad.evidence_quote,
                }
            )
            continue
        rows.append(base_row)

    out_dir = project_root / "out" / args.meeting_id
    paths = export_recalc_table(rows, out_dir, args.meeting_id)
    undecided_path = export_undecided(undecided, out_dir, args.meeting_id)

    with _audit_path(project_root).open("a", encoding="utf-8") as handle:
        for entry in ledger:
            handle.write(json.dumps(entry, ensure_ascii=False) + "\n")

    print(f"会议 {args.meeting_id} 处理完成")
    print(f"  录音      : {recording.name}（{audio.duration_ms / 1000:.1f}s，{audio.decoder} 解码）")
    print(f"  转写片段  : {len(transcript.segments)} 条可用，{transcript.unanchored_count} 条被拒收（锚点校验）")
    print(f"  四元组    : {len(outcome.quads)} 条（丢弃 {len(outcome.dropped)} 条：数值/期间不明确）")
    print(f"  差异清单  : {len(rows)} 行 → {paths['csv'].relative_to(project_root)}")
    if undecided:
        print(f"  未纳入    : {len(undecided)} 行 → {undecided_path.relative_to(project_root)}")
    for row in rows:
        print(
            f"    - {row['指标名称']}：会上 {row['会上值']} / 系统 {row['系统值']} "
            f"→ {row['归因']}（{row['口径']}，证据 {row['证据时间戳']}）"
        )
    return 0


def _caliber_version(calibers, indicator_code: str, caliber_code: str) -> int | None:
    spec = calibers.specs.get((indicator_code, caliber_code))
    return spec.caliber_version if spec else None


def cmd_doctor(args: argparse.Namespace) -> int:
    """自检：缺什么报什么变量名与组件名，不静默跳过。"""
    config = Config.load(PROJECT_ROOT / ".env")
    problems: list[str] = []

    print("经营分析指标复算 · 环境自检")
    print(f"  项目根目录      : {PROJECT_ROOT}")
    print(f"  ffmpeg          : {'已安装' if ffmpeg_available() else '未安装（非 wav 录音需要它解码）'}")
    print(f"  会议投递目录    : {config.get('MEETING_INBOX_DIR') or f'未配置（默认 {DEFAULT_INBOX}）'}")

    for name, default, sensitive, note in ENV_SPEC:
        value = config.get(name)
        if sensitive and value:
            print(f"  {name:<18}: 已设置")
        elif value:
            print(f"  {name:<18}: {value}（默认 {default}）" if default else f"  {name:<18}: {value}")
        else:
            print(f"  {name:<18}: 未设置 —— {note}")
            if name not in ("OPS_BASE_URL", "FIN_BASE_URL", "OA_BASE_URL", "OPS_DB_DSN"):
                problems.append(f"{name} 未设置：{note}")

    if not problems:
        print("自检通过：必需环境变量已就绪")
        return 0
    print(f"自检未通过：{len(problems)} 项待配置")
    return 1


#: check-auth 逐个探测的端点：名称 →（基址变量、令牌变量、探测路径）
AUTH_ENDPOINTS: tuple[tuple[str, str, str, str], ...] = (
    ("运营统计", "OPS_BASE_URL", "OPS_API_TOKEN", "/api/v1/health"),
    ("财务口径", "FIN_BASE_URL", "FIN_API_TOKEN", "/api/v1/health"),
    ("督办转办", "OA_BASE_URL", "OA_API_TOKEN", "/api/v1/health"),
    ("推理服务", "MODEL_BASE_URL", "MODEL_API_KEY", "/models"),
)


def cmd_check_auth(args: argparse.Namespace) -> int:
    """逐个端点验凭据：401 报凭据变量名，5xx 报状态码，鉴权失败不重试。"""
    import requests

    config = Config.load(PROJECT_ROOT / ".env")
    failures: list[str] = []
    print("凭据探测（不重试鉴权失败，令牌值不打印）")
    for name, base_key, token_key, path in AUTH_ENDPOINTS:
        base = config.get(base_key)
        token = config.get(token_key)
        if not base or not token:
            msg = f"{base_key} / {token_key} 未配置"
            print(f"  {name:<8}: 未配置（{msg}）")
            failures.append(name)
            continue
        try:
            response = requests.get(
                base.rstrip("/") + path,
                headers={"Authorization": f"Bearer {token}"},
                timeout=5,
            )
            status = response.status_code
        except requests.RequestException as exc:
            status = None
            print(f"  {name:<8}: 连接失败（{type(exc).__name__}）—— 检查 {base_key}")
            failures.append(name)
            continue
        if status == 200:
            print(f"  {name:<8}: 200 通过")
        elif status in (401, 403):
            print(f"  {name:<8}: {status} 鉴权失败 —— 检查 {token_key} 的值")
            failures.append(name)
        elif status is not None and status >= 500:
            print(f"  {name:<8}: {status} 服务端错误 —— 联系 {name} 系统管理员")
            failures.append(name)
        else:
            print(f"  {name:<8}: {status} 非预期响应")
            failures.append(name)
    if failures:
        print(f"探测未通过：{len(failures)} 个端点 —— {', '.join(failures)}")
        return 1
    print("全部端点凭据有效")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ops_metric_recalc", description="经营分析指标复算")
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run-once", help="跑一场会的复算，产出差异清单")
    run.add_argument("--meeting-id", required=True, help="会议 ID（投递目录下的子目录名）")
    run.add_argument("--inbox", default="", help="投递根目录（默认取 MEETING_INBOX_DIR）")
    run.add_argument("--out-root", default="", help="产物根目录（默认项目根目录）")
    run.add_argument("--period", default="", help="统计期间，如 2026-10")
    run.set_defaults(func=cmd_run_once)

    doctor = sub.add_parser("doctor", help="自检环境与凭据位")
    doctor.set_defaults(func=cmd_doctor)

    check_auth = sub.add_parser("check-auth", help="逐个端点验凭据")
    check_auth.set_defaults(func=cmd_check_auth)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
