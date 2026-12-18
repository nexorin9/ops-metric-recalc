"""竖切回归：真实形态输入 → 带依据的判定 → 落盘产物。

覆盖：样例会的整条主路径、锚点交叉校验、三类归因、拒判另出表、
GB18030 投递表与 xlsx 归一结果一致、口径公式的安全求值边界。
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from ops_metric_recalc.caliber.attribute import attribute, within_tolerance
from ops_metric_recalc.caliber.recalc import FormulaError, evaluate_formula, load_calibers
from ops_metric_recalc.cli import DEFAULT_CALIBERS, main
from ops_metric_recalc.indicator_table import load_indicator_facts

MEETING_ID = "M202610-OPS-01"
SAMPLE_DIR = Path(__file__).resolve().parent / "samples" / "meeting-inbox" / MEETING_ID


def _read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def test_run_once_produces_checkable_artifacts(tmp_path: Path) -> None:
    exit_code = main(
        [
            "run-once",
            "--meeting-id",
            MEETING_ID,
            "--out-root",
            str(tmp_path),
            "--period",
            "2026-10",
        ]
    )
    assert exit_code == 0

    table = tmp_path / "out" / MEETING_ID / "recalc-table.csv"
    assert table.is_file()
    rows = _read_csv(table)
    assert len(rows) == 3, "样例会应产出 3 行可核对差异"

    required = ["会上值", "系统值", "复算值", "差异", "归因", "口径", "证据时间戳", "证据原话", "置信度"]
    assert all(column in rows[0] for column in required)

    by_code = {row["指标编码"]: row for row in rows}
    assert by_code["BED_OCC"]["归因"] == "口径差"
    assert by_code["ALOS"]["归因"] == "一致"
    assert by_code["INSURANCE_RATIO"]["归因"] == "数据差"

    # 证据锚点：时间戳可解析，原话是录音片段里的原句
    for row in rows:
        minutes, seconds = row["证据时间戳"].split(":")
        assert int(minutes) >= 0 and 0 <= int(seconds) < 60
        assert row["证据原话"].startswith("本月")

    # 留痕：每条一行，含会议号、归因、证据锚点
    ledger = [
        json.loads(line)
        for line in (tmp_path / "audit" / "recalc-ledger.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(ledger) == 4, "四句口播各留一行痕（含不可判定那条）"
    assert all(entry["meeting_id"] == MEETING_ID for entry in ledger)


def test_undecided_rows_do_not_leak_into_main_table(tmp_path: Path) -> None:
    main(["run-once", "--meeting-id", MEETING_ID, "--out-root", str(tmp_path), "--period", "2026-10"])
    undecided = _read_csv(tmp_path / "out" / MEETING_ID / "recalc-undecided.csv")
    main_rows = _read_csv(tmp_path / "out" / MEETING_ID / "recalc-table.csv")

    assert len(undecided) == 1
    assert undecided[0]["原因码"] == "COMPONENT_MISSING"
    assert "total_cost" in undecided[0]["原因"]
    assert all(row["指标编码"] != "COST_PER_VISIT" for row in main_rows)


def test_silent_segment_is_rejected_by_anchor_check() -> None:
    """样例转写稿里有一条落在首段静音的幻听，必须被拒收。"""
    from ops_metric_recalc.audio import decode_audio
    from ops_metric_recalc.transcript import load_transcript

    audio = decode_audio(SAMPLE_DIR / "recording.wav")
    transcript = load_transcript(SAMPLE_DIR, audio)

    assert len(transcript.segments) == 4
    assert transcript.unanchored_count == 1
    rejected = transcript.rejected[0]
    assert rejected.start == 2000
    assert "语音能量" in rejected.reason


def test_gbk_csv_and_xlsx_normalize_to_the_same_facts() -> None:
    """同一张表的 GB18030 投递版与 xlsx 版，归一后逐字段相等。"""
    calibers = load_calibers(DEFAULT_CALIBERS)
    xlsx = load_indicator_facts(SAMPLE_DIR / "indicator-values-2026-10.xlsx", "2026-10", calibers.component_aliases)
    csv_facts = load_indicator_facts(
        SAMPLE_DIR / "indicator-values-2026-10-gbk.csv", "2026-10", calibers.component_aliases
    )

    assert len(xlsx) == len(csv_facts) == 5
    for left, right in zip(xlsx, csv_facts):
        assert left.indicator_code == right.indicator_code
        assert left.value == right.value
        assert left.unit == right.unit
        assert left.caliber_code == right.caliber_code
        assert left.components == right.components

    # 生僻字科室名在 GB18030 投递版里不能丢
    revenue = next(f for f in csv_facts if f.indicator_code == "TOTAL_REVENUE")
    assert revenue.dept == "㐀城院区"
    assert revenue.value == 100000000.0  # 10,000 万元 → 元


def test_formula_evaluation_is_restricted() -> None:
    assert evaluate_formula("a / b * 100", {"a": 785.0, "b": 1000.0}) == pytest.approx(78.5)
    with pytest.raises(FormulaError):
        evaluate_formula("__import__('os').system('ls')", {})
    with pytest.raises(FormulaError):
        evaluate_formula("a / 0", {"a": 1.0})
    with pytest.raises(FormulaError):
        evaluate_formula("unknown_component * 2", {"a": 1.0})


def test_tolerance_follows_r7_experience_inference() -> None:
    assert within_tolerance(78.5, 78.5)
    assert within_tolerance(100.0, 100.2)  # 相对 0.5% 容差内
    assert not within_tolerance(100.0, 101.0)  # 超出容差


def test_attribution_rejects_when_no_authoritative_record() -> None:
    calibers = load_calibers(DEFAULT_CALIBERS)
    result = attribute(
        indicator_code="BED_OCC",
        spoken_value=78.5,
        spoken_caliber="HOSP",
        system_value=None,
        system_caliber="",
        fact=None,
        calibers=calibers.specs,
    )
    assert result.attribution == "不可判定"
    assert result.reason_code == "NO_AUTHORITATIVE_RECORD"
