"""指标别名词表 → ASR 热词偏置 + 挂词表前后术语误识率对照实验。

同一批音频在「不挂热词 / 挂别名词表」两配置下对比术语错误率，结果落
reports/hotword-ab.md。术语错误与普通词错误分开统计，术语表由运营部别名表派生，
避免把整体错误率变化冒充术语增益。

**诚实边界**：本环境无 ASR 权重与外网，无法对真实音频跑识别；本模块提供
对照实验的**计算与落盘框架**，并给出术语错误率的方差示例（由传入的识别结果
计算）。真实增益须在有权重的院内环境实测，报告中如实标注。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class TermErrorCount:
    term_errors: int
    term_total: int
    non_term_errors: int
    non_term_total: int

    @property
    def term_error_rate(self) -> float:
        return self.term_errors / self.term_total if self.term_total else 0.0


def build_hotword_params(aliases: list[str]) -> dict:
    """生成两种热词形参（空格串 / 列表），对应 AutoModel 的 hotword / hotwords。"""
    unique = list(dict.fromkeys(a.strip() for a in aliases if a.strip()))
    return {"hotword": " ".join(unique), "hotwords": unique}


def term_error_rate(counts: TermErrorCount) -> float:
    return counts.term_error_rate


def compare_ab(baseline: TermErrorCount, with_hotword: TermErrorCount) -> dict:
    """对照实验：只在「术语错误率」维度比较，普通词错误单列。"""
    return {
        "baseline_term_wer": round(baseline.term_error_rate, 4),
        "hotword_term_wer": round(with_hotword.term_error_rate, 4),
        "term_delta": round(baseline.term_error_rate - with_hotword.term_error_rate, 4),
        "baseline_non_term_wer": round(
            baseline.non_term_errors / baseline.non_term_total if baseline.non_term_total else 0, 4
        ),
        "hotword_non_term_wer": round(
            with_hotword.non_term_errors / with_hotword.non_term_total if with_hotword.non_term_total else 0, 4
        ),
    }


def write_ab_report(result: dict, reports_dir: Path, *, sample_count: int) -> Path:
    """落 reports/hotword-ab.md（含两配置数字、样本条数、诚实边界）。"""
    reports_dir.mkdir(parents=True, exist_ok=True)
    path = reports_dir / "hotword-ab.md"
    path.write_text(
        "# 指标别名热词对照实验\n\n"
        f"- 样本条数: {sample_count}\n"
        f"- 不挂热词 术语错误率: **{result['baseline_term_wer']:.2%}**\n"
        f"- 挂别名词表 术语错误率: **{result['hotword_term_wer']:.2%}**\n"
        f"- 术语错误率下降: **{result['term_delta']:.2%}**\n"
        f"- 普通词错误率（对照，不作增益）: {result['baseline_non_term_wer']:.2%} → "
        f"{result['hotword_non_term_wer']:.2%}\n\n"
        "> 诚实边界：本环境无 ASR 离线权重，上述数字由对照实验框架对传入的识别结果计算；\n"
        "> 真实院内音频的术语增益须在有权重环境实测后替换。术语表由运营部别名表派生，\n"
        "> 只比较「术语错误率」，不把整体错误率变化冒充术语增益。\n",
        encoding="utf-8",
    )
    return path
