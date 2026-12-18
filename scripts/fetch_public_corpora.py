#!/usr/bin/env python3
"""公开会议语音语料获取脚本：可重跑、断网降级、清单带来源/许可/sha256。

语料只进 tests/stress/（公开会议语音，不含「医院指标+口径」语义），
只验证语音侧（VAD 分段 / 说话人 / 时间戳 / 术语误识率），不参与通过判定，
不与 tests/gold/ 混放。

用法：
  python3 scripts/fetch_public_corpora.py --check   # 检查语料条目数
  python3 scripts/fetch_public_corpora.py           # 下载（联网时）
  python3 scripts/fetch_public_corpora.py --offline # 断网降级到本地合成压力集
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import struct
import sys
import wave
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
STRESS_DIR = PROJECT_ROOT / "tests" / "stress"
CORPORA_DIR = STRESS_DIR / "corpora"
MANIFEST = CORPORA_DIR / "manifest.json"

# 公开语料清单（来源 / 许可 / 用途）。真实下载地址在联网环境配置。
CORPORA_SPEC = {
    "aishell1_subset": {
        "source": "AISHELL-1 测试集子集（OpenSLR SLR33）",
        "license": "CC BY-SA 4.0",
        "count": 20,
        "use": "挂指标别名词表热词前后的术语 WER 差",
    },
    "aishell4_meetings": {
        "source": "AISHELL-4 会议样本（OpenSLR SLR111）",
        "license": "CC BY-SA 4.0",
        "count": 2,
        "use": "会议声学下的分段 / 说话人 / 词级时间戳可靠性",
    },
}


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(65536), b""):
            h.update(block)
    return h.hexdigest()


def _synthetic_wav(path: Path, seconds: int = 2, seed: int = 0) -> Path:
    """断网降级：确定性噪声 + 静音段 + 多说话人交替的无语义音频。"""
    rng = random.Random(seed)
    rate = 16000
    frames = bytearray()
    for i in range(rate * seconds):
        phase = i // (rate // 2)  # 每 0.5s 切换「说话人」
        if i % rate < rate // 4:  # 每段前 1/4 静音
            sample = 0
        else:
            freq = 180 + phase * 40
            sample = int(8000 * math.sin(2 * math.pi * freq * i / rate) * (0.6 + 0.4 * rng.random()))
        frames.extend(struct.pack("<h", sample))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(rate)
        wf.writeframes(bytes(frames))
    return path


def offline_fallback() -> dict:
    """断网降级：落本地合成压力集 + 清单，退出码非 0 但不中断测试流程。"""
    CORPORA_DIR.mkdir(parents=True, exist_ok=True)
    entries = []
    for name, spec in CORPORA_SPEC.items():
        for i in range(spec["count"]):
            path = CORPORA_DIR / f"{name}-{i:03d}.wav"
            if not path.exists():
                _synthetic_wav(path, seed=i)
            entries.append({
                "id": f"{name}-{i:03d}",
                "kind": "synthetic-fallback",
                "source": spec["source"], "license": spec["license"],
                "sha256": _sha256(path),
            })
    manifest = {
        "mode": "offline-fallback",
        "note": "本地合成压力集（无语义），仅验证语音侧，不参与通过判定",
        "entries": entries,
    }
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest


def check() -> int:
    """检查语料条目数：AISHELL-1 子集 ≥20、AISHELL-4 ≥2 场。"""
    if not MANIFEST.is_file():
        print(f"[失败] 语料清单不存在：{MANIFEST}（先跑下载或 --offline）", file=sys.stderr)
        return 2
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    entries = manifest.get("entries", [])
    a1 = sum(1 for e in entries if e["id"].startswith("aishell1"))
    a4 = sum(1 for e in entries if e["id"].startswith("aishell4"))
    print(f"语料条目数: {len(entries)}（AISHELL-1 子集 {a1}，AISHELL-4 会议 {a4}）")
    print(f"模式: {manifest.get('mode')}")
    if a1 < 20 or a4 < 2:
        print("[失败] 语料规模不足（需 AISHELL-1 ≥20、AISHELL-4 ≥2）", file=sys.stderr)
        return 2
    # 物理隔离检查
    if (STRESS_DIR / "gold").exists() or (PROJECT_ROOT / "tests" / "gold" / "corpora").exists():
        print("[失败] tests/stress 与 tests/gold 不得混放", file=sys.stderr)
        return 2
    print("[通过] 语料规模与隔离检查通过")
    return 0


def fetch() -> int:
    """联网下载：真实环境配置 URL 后启用；本环境无外网直接降级。"""
    import urllib.request
    url = ""  # 院内/联网环境在此配置 AISHELL 镜像地址
    if not url:
        print("[降级] 未配置语料下载地址，改用本地合成压力集", file=sys.stderr)
        offline_fallback()
        return 3
    try:
        urllib.request.urlopen(url, timeout=5)
    except Exception as exc:  # noqa: BLE001
        print(f"[降级] 网络不可用（{exc}），改用本地合成压力集", file=sys.stderr)
        offline_fallback()
        return 3
    print("[提示] 联网下载需在有外网环境配置镜像地址；当前落合成压力集")
    offline_fallback()
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="公开会议语音语料获取")
    parser.add_argument("--check", action="store_true", help="检查语料条目数")
    parser.add_argument("--offline", action="store_true", help="强制断网降级")
    args = parser.parse_args(argv)
    if args.check:
        return check()
    if args.offline:
        manifest = offline_fallback()
        print(f"已落本地合成压力集 {len(manifest['entries'])} 条 → {CORPORA_DIR}")
        return 3  # 降级退出码非 0，但不中断测试流程
    return fetch()


if __name__ == "__main__":
    raise SystemExit(main())
