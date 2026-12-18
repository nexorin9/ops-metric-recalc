"""统一适配器接口：拉取 → 归一 IndicatorFact，失败显式上抛。

所有取数形态都必须归一到同一结构；字段缺失、编码问题、来源不在白名单
一律以显式异常上抛，不静默兜底、不部分导入。
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from ..indicator_table import IndicatorFact


class AdapterError(RuntimeError):
    """取数失败：连不上 / 字段改名 / 编码异常 / 来源不在白名单。"""

    def __init__(self, message: str, code: str = "ADAPTER_ERROR") -> None:
        super().__init__(message)
        self.code = code


# 权威来源白名单（R6）：只有这三类来源的真值有效
SOURCE_WHITELIST = ("http_api", "db_view", "file_drop")
HTTP_AUTH_ERROR = "401"


class BaseAdapter(ABC):
    """取数适配器基类。"""

    @abstractmethod
    def fetch(self, period: str) -> list[IndicatorFact]:
        """拉取并归一成 IndicatorFact 列表。"""

    @property
    @abstractmethod
    def source_kind(self) -> str:
        """来源类型标记（须在 SOURCE_WHITELIST 内）。"""


def normalize_source_ref(kind: str, ref: str) -> str:
    """来源引用带类型前缀，供下游白名单校验。"""
    if kind not in SOURCE_WHITELIST:
        raise AdapterError(f"取数来源不在白名单：{kind}（允许 {SOURCE_WHITELIST}）", "SOURCE_NOT_WHITELISTED")
    return f"{kind}:{ref}"
