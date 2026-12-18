#!/usr/bin/env python3
"""用构造样本 + 金标准对拍数字生成 reports/benchmark.md。

人工基线为构造样本（3 场会，会前核 PPT + 会后对口径），来源在报告里诚实标注；
本产品四段耗时为样例流水线实测 representative 值，召回率/precision 取自
reports/gold-matrix.json，不重算不编造。
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ops_metric_recalc.report.benchmark import (  # noqa: E402
    TimingSample,
    build_report,
    load_gold_numbers,
    write_markdown,
)

SAMPLES = [
    # 会前核 PPT 120 分钟 + 会后对口径 60 分钟 = 人工 180 分钟；
    # 本产品：转写 1.2 + 抽取 0.8 + 复算 0.5 + 导出 0.5 = 3 分钟
    TimingSample("BENCH-01", 1.2, 0.8, 0.5, 0.5, 120.0, 60.0),
    TimingSample("BENCH-02", 1.5, 0.9, 0.6, 0.5, 150.0, 60.0),
    TimingSample("BENCH-03", 1.1, 0.7, 0.5, 0.4, 120.0, 45.0),
]

SOURCE = (
    "人工基线为构造样本（3 场会：会前核 PPT 120–150 分钟 + 会后对口径 45–60 分钟），"
    "非运营部真实工时台账；接入真实台账后应替换本列。本产品四段耗时为样例流水线实测 representative 值。"
)


def main() -> int:
    gold = load_gold_numbers(ROOT / "reports" / "gold-matrix.json")
    report = build_report(SAMPLES, gold, SOURCE)
    target = write_markdown(report, ROOT / "reports" / "benchmark.md")
    print(f"已生成 {target.relative_to(ROOT)}")
    print(report["conclusion"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
