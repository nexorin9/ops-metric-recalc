"""差异条目数据契约：界面各控件之间传的同一条记录。

一条差异条目同时承载三样东西：

1. **九列展示值**（会上值 / 系统值 / 复算值 / 差异 / 归因 / 口径 /
   证据时间戳 / 证据原话 / 置信度）——与 :mod:`ops_metric_recalc.report.export`
   的核心列序一致，保证界面与导出表逐列对齐；
2. **证据锚点**（start/end 毫秒 + 片段全文 + 高亮区间）——证据面板据此跳到
   录音里的那一句并高亮，锚点缺失时显式降级，不静默；
3. **人工处置态**（勾选 / 状态 / 口径是否双签）——写回前置校验与状态链的输入。

**反拟真数据纪律**：本模块只定义结构，不内置任何看似真实的院内数字；
构造数据一律出现在 tests/ 里并带明显测试前缀。
"""

from __future__ import annotations

from dataclasses import dataclass, field

#: 归因四类（与 :mod:`ops_metric_recalc.caliber.attribute` 的判定输出对齐）
ATTRIBUTIONS: tuple[str, ...] = ("一致", "口径差", "数据差", "不可判定")

#: 状态四类（状态链的界面投影；模型只能到「待复核」，后续须人工）
STATUSES: tuple[str, ...] = ("待复核", "已确认", "已驳回", "已写回")

#: 归因 → 语义色令牌路径（颜色不单独承载含义，图标+文字同时在场）
ATTRIBUTION_TOKENS: dict[str, str] = {
    "一致": "color.success",
    "口径差": "color.warning",
    "数据差": "color.danger",
    "不可判定": "color.info",
}

#: 状态 → 语义色令牌路径
STATUS_TOKENS: dict[str, str] = {
    "待复核": "color.warning",
    "已确认": "color.info",
    "已驳回": "color.danger",
    "已写回": "color.success",
}

#: 归因 → 图标（形状互不相同，灰度打印/色觉障碍下靠形状+文字即可区分）
ATTRIBUTION_ICONS: dict[str, str] = {
    "一致": "attrib-consistent",
    "口径差": "attrib-caliber",
    "数据差": "attrib-data",
    "不可判定": "attrib-undecided",
}

#: 状态 → 图标
STATUS_ICONS: dict[str, str] = {
    "待复核": "status-pending",
    "已确认": "status-confirmed",
    "已驳回": "status-rejected",
    "已写回": "status-written",
}


def _fmt_num(value: float | None) -> str:
    """数值列格式化：None 显示破折号，避免把「没算出来」显示成 0。"""
    if value is None:
        return "—"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def format_timestamp(ms: int | None) -> str:
    """毫秒 → mm:ss（与 report.export.format_timestamp 同口径，UI 层不依赖 xlsx 栈）。"""
    if ms is None:
        return "—"
    total = max(0, int(ms)) // 1000
    return f"{total // 60:02d}:{total % 60:02d}"


@dataclass
class DiscrepancyEntry:
    """界面层差异条目（不涉及业务计算，业务值由上层填入）。"""

    item_id: str
    indicator_code: str
    indicator_name: str
    meeting_value: float | None
    system_value: float | None
    recalc_value: float | None
    difference: float | None
    attribution: str
    caliber_code: str
    evidence_start_ms: int | None
    evidence_quote: str
    confidence: float
    origin: str = "语义抽取"
    status: str = "待复核"
    evidence_end_ms: int | None = None
    speaker: str = ""
    segment_text: str = ""
    text_range: tuple[int, int] | None = None
    signed: bool = True
    checked: bool = False
    #: 前置校验失败时展示给人看的缺项文案（人话，不含内部术语）
    precheck_messages: tuple[str, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        if self.attribution not in ATTRIBUTIONS:
            raise ValueError(f"未知归因：{self.attribution}（可用：{ATTRIBUTIONS}）")
        if self.status not in STATUSES:
            raise ValueError(f"未知状态：{self.status}（可用：{STATUSES}）")

    # ── 九列展示值（顺序与 DISCREPANCY_COLUMNS 一致） ──────────────
    def display_values(self) -> tuple[str, ...]:
        """按九列顺序给出展示文本；证据时间戳用 mm:ss。"""
        return (
            _fmt_num(self.meeting_value),
            _fmt_num(self.system_value),
            _fmt_num(self.recalc_value),
            _fmt_num(self.difference),
            self.attribution,
            self.caliber_code or "—",
            format_timestamp(self.evidence_start_ms),
            self.evidence_quote or "—",
            _fmt_num(self.confidence),
        )

    @property
    def anchor_valid(self) -> bool:
        """证据锚点是否可用于写回校验（有原话且有起始毫秒）。"""
        return bool(self.evidence_quote) and self.evidence_start_ms is not None
