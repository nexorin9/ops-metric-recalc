"""文件投递适配器：多表头 / 合并单元格 / GB18030 生僻字 / 万元归一 / 合计行剔除。

复用 indicator_table.load_indicator_facts 的脏数据处理；本适配器补来源白名单
标记与缺列失败路径（缺列即停该文件，不做部分导入）。
"""

from __future__ import annotations

from pathlib import Path

from ..alias_table import TableFormatError
from ..indicator_table import IndicatorFact, load_indicator_facts
from .base import AdapterError, BaseAdapter, normalize_source_ref


class FileDropAdapter(BaseAdapter):
    """文件投递适配器。"""

    def __init__(self, path: Path | str, component_aliases: dict[str, str] | None = None) -> None:
        self.path = Path(path)
        self.component_aliases = component_aliases or {}

    @property
    def source_kind(self) -> str:
        return "file_drop"

    def fetch(self, period: str) -> list[IndicatorFact]:
        try:
            facts = load_indicator_facts(self.path, period, self.component_aliases)
        except TableFormatError as exc:
            raise AdapterError(str(exc), "FILE_FORMAT") from exc
        for fact in facts:
            fact.source_ref = normalize_source_ref(self.source_kind, self.path.name)
        return facts
