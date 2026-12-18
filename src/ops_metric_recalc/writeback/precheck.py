"""写回前置四条校验：人工勾选 / caliber_code 明确 / 版本校验通过 / 证据锚点有效。

真正改变业务状态前的最后一道闸：四条齐备才发网络调用，缺一即本地拒绝且零
网络调用。拒绝原因写进审计并映射到界面提示文案（人话，不含内部状态机术语）。
"""

from __future__ import annotations

from dataclasses import dataclass

from ..caliber.recalc import CaliberSpec
from ..caliber.signoff import check_signoff


@dataclass(frozen=True)
class PrecheckResult:
    passed: bool
    missing: tuple[str, ...]
    messages: tuple[str, ...]


_MESSAGES = {
    "human_check": "这条差异还没有人工勾选确认，请先在清单里勾选",
    "caliber_code": "会上口径还没对应到明确的口径编码，暂不能写回",
    "version": "口径版本校验未通过（未签认或版本回退），请联系运营部与财务科",
    "anchor": "证据锚点无效（时间戳越界或原话不在录音片段内），请核对原话",
}


def precheck(
    *,
    human_checked: bool,
    caliber_code: str,
    spec: CaliberSpec | None,
    anchor_valid: bool,
) -> PrecheckResult:
    """按顺序跑四条校验，命中任一条即返回带具体缺项名的拒绝原因。"""
    missing: list[str] = []
    if not human_checked:
        missing.append("human_check")
    if not caliber_code:
        missing.append("caliber_code")
    if spec is None or not check_signoff(spec).signed or spec.caliber_version < 1:
        missing.append("version")
    if not anchor_valid:
        missing.append("anchor")
    return PrecheckResult(
        passed=not missing,
        missing=tuple(missing),
        messages=tuple(_MESSAGES[m] for m in missing),
    )
