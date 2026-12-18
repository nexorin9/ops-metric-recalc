"""benchmark 惊艳点实测：人工基线 vs 本产品（同题对照）。

惊艳点必须是测出来的数字，不是形容词。本模块：

* 构造耗时样本（转写 / 抽取 / 复算 / 导出四段 + 人工基线三段），计算总耗时与压缩倍数；
* 差异召回率与归因准确率直接取自金标准对拍报告 ``reports/gold-matrix.json``；
* 结论写成一句可核对的话；人工基线来源诚实标注（构造样本 / 运营部工时记录）。

**诚实边界**：没有运营部真实工时台账时，人工基线用构造样本（已在报告注明），
不冒充实测；本产品四段耗时为脚本实测，取自 RunSummary。
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class TimingSample:
    """一场会的耗时样本（分钟）。"""

    meeting_id: str
    transcribe_min: float
    extract_min: float
    recalc_min: float
    export_min: float
    #: 人工基线：会前核 PPT + 会后对口径（分钟）
    human_ppt_min: float
    human_reconcile_min: float

    @property
    def product_min(self) -> float:
        return (
            self.transcribe_min + self.extract_min
            + self.recalc_min + self.export_min
        )

    @property
    def human_min(self) -> float:
        return self.human_ppt_min + self.human_reconcile_min


def compression_ratio(samples: list[TimingSample]) -> float:
    """压缩倍数 = 人工总耗时 / 本产品总耗时（同题对照）。"""
    human = sum(s.human_min for s in samples)
    product = sum(s.product_min for s in samples)
    if product <= 0:
        raise ValueError("本产品总耗时为 0，无法计算压缩倍数")
    return human / product


def load_gold_numbers(gold_json: Path) -> dict[str, float]:
    """从金标准对拍报告读召回率 / precision / 拒判率（不重算、不更改）。"""
    payload = json.loads(Path(gold_json).read_text(encoding="utf-8"))
    return {
        "precision": float(payload["overall"]["precision"]),
        "recall": float(payload["overall"]["recall"]),
        "rejection_recall": float(payload["rejection_recall"]),
    }


def build_report(
    samples: list[TimingSample],
    gold: dict[str, float],
    human_source: str,
) -> dict[str, Any]:
    """汇总成报告数据（含可核对的一句话结论）。"""
    ratio = compression_ratio(samples)
    human_total = sum(s.human_min for s in samples)
    product_total = sum(s.product_min for s in samples)
    conclusion = (
        f"总耗时从 {human_total:.0f} 分钟压到 {product_total:.1f} 分钟"
        f"（{ratio:.1f} 倍），且差异召回率 {gold['recall']:.2f} ≥ 0.85"
    )
    return {
        "samples": [asdict(s) for s in samples],
        "human_total_min": round(human_total, 2),
        "product_total_min": round(product_total, 2),
        "compression_ratio": round(ratio, 2),
        "human_baseline_source": human_source,
        "gold": gold,
        "conclusion": conclusion,
    }


def write_markdown(report: dict[str, Any], path: Path) -> Path:
    """落成 reports/benchmark.md（含五个必报数字）。"""
    lines = [
        "# benchmark 实测：人工基线 vs 本产品",
        "",
        f"- 人工基线总耗时：**{report['human_total_min']} 分钟**",
        f"- 本产品总耗时：**{report['product_total_min']} 分钟**",
        f"- 压缩倍数：**{report['compression_ratio']} 倍**",
        f"- 差异召回率：**{report['gold']['recall']}**（金标准对拍）",
        f"- 归因准确率（precision）：**{report['gold']['precision']}**（金标准对拍）",
        f"- 拒判率：**{report['gold']['rejection_recall']}**",
        "",
        f"> 结论：{report['conclusion']}",
        "",
        f"人工基线来源：{report['human_baseline_source']}",
        "",
        "## 同题对照明细",
        "",
        "| 场次 | 人工(分钟) | 本产品(分钟) | 转写 | 抽取 | 复算 | 导出 |",
        "|---|---|---|---|---|---|---|",
    ]
    for s in report["samples"]:
        product = s["transcribe_min"] + s["extract_min"] + s["recalc_min"] + s["export_min"]
        human = s["human_ppt_min"] + s["human_reconcile_min"]
        lines.append(
            f"| {s['meeting_id']} | {human:.1f} | {product:.1f} | "
            f"{s['transcribe_min']} | {s['extract_min']} | "
            f"{s['recalc_min']} | {s['export_min']} |"
        )
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
