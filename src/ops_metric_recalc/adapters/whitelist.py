"""取数来源白名单（R6）与「无对应权威记录则拒算」（R1）。

指标真值只允许来自权威系统接口 / 只读视图 / 正式导出；不在白名单的数一律
不认。白名单校验在差异判定入口执行，早于复算与归因。
"""

from __future__ import annotations

from .base import SOURCE_WHITELIST, AdapterError
from ..indicator_table import IndicatorFact


def source_allowed(source_ref: str) -> bool:
    """来源引用是否带白名单类型前缀。"""
    return any(source_ref.startswith(kind + ":") for kind in SOURCE_WHITELIST)


def require_authoritative(fact: IndicatorFact | None) -> IndicatorFact:
    """R1：未命中权威记录 → 拒算，不进差异清单。"""
    if fact is None:
        raise AdapterError("无对应权威记录（indicator_code/period/caliber_code 未命中）", "NO_AUTHORITATIVE_RECORD")
    if not source_allowed(fact.source_ref):
        raise AdapterError(f"来源不在白名单：{fact.source_ref}（人工填数无效）", "SOURCE_NOT_WHITELISTED")
    return fact
