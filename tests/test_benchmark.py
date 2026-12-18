"""T53 验收：benchmark 脚本在构造耗时样本上正确计算压缩倍数；报告含五个数字。"""

from __future__ import annotations

from pathlib import Path

from ops_metric_recalc.report.benchmark import (
    TimingSample,
    build_report,
    compression_ratio,
    load_gold_numbers,
    write_markdown,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_compression_ratio() -> None:
    samples = [
        TimingSample("BENCH-01", 1, 1, 1, 1, 60, 60),   # 产品 4，人工 120
        TimingSample("BENCH-02", 2, 1, 1, 0, 90, 30),   # 产品 4，人工 120
    ]
    assert compression_ratio(samples) == 30.0  # 240 / 8


def test_zero_product_rejected() -> None:
    import pytest

    with pytest.raises(ValueError):
        compression_ratio([TimingSample("BENCH-X", 0, 0, 0, 0, 60, 60)])


def test_load_gold_numbers_real_report() -> None:
    gold = load_gold_numbers(PROJECT_ROOT / "reports" / "gold-matrix.json")
    assert gold["recall"] >= 0.85
    assert gold["precision"] >= 0.9


def test_report_has_five_numbers(tmp_path: Path) -> None:
    gold = load_gold_numbers(PROJECT_ROOT / "reports" / "gold-matrix.json")
    samples = [TimingSample("BENCH-01", 1.2, 0.8, 0.5, 0.5, 120, 60)]
    report = build_report(samples, gold, "构造样本")
    md = write_markdown(report, tmp_path / "benchmark.md")
    text = md.read_text(encoding="utf-8")
    for token in ("人工基线总耗时", "本产品总耗时", "压缩倍数",
                  "差异召回率", "归因准确率"):
        assert token in text
    assert "构建" not in report["conclusion"]  # 结论是一句可核对的话
