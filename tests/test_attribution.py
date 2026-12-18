"""T43 验收：四类归因 + 四态各有图标+文字，颜色不单独承载含义，无裸色值。"""

from __future__ import annotations

import os
import re
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from ops_metric_recalc.ui.attribution_delegate import icon_and_label
from ops_metric_recalc.ui.discrepancy_entry import (
    ATTRIBUTIONS,
    ATTRIBUTION_ICONS,
    ATTRIBUTION_TOKENS,
    STATUS_ICONS,
    STATUS_TOKENS,
    STATUSES,
)
from ops_metric_recalc.ui.icons import svg_source
from ops_metric_recalc.ui.theme import PROJECT_ROOT, token_value

HEX_RE = re.compile(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b")
UI_DIR = PROJECT_ROOT / "src" / "ops_metric_recalc" / "ui"


def test_four_attributions_have_icon_and_text() -> None:
    for value in ATTRIBUTIONS:
        icon, label = icon_and_label(value, "attribution")
        assert icon == ATTRIBUTION_ICONS[value]
        assert label == value  # 文字标签在场，不只靠颜色
        assert svg_source(icon).strip()  # 图标真实存在


def test_four_statuses_have_icon_and_text() -> None:
    for value in STATUSES:
        icon, label = icon_and_label(value, "status")
        assert icon == STATUS_ICONS[value]
        assert label == value
        assert svg_source(icon).strip()


def test_attribution_icons_are_distinct_shapes() -> None:
    """四类归因图标形状互不相同（灰度可辨）。"""
    sources = [svg_source(ATTRIBUTION_ICONS[v]) for v in ATTRIBUTIONS]
    assert len(set(sources)) == 4


def test_semantic_tokens_exist() -> None:
    for value in ATTRIBUTIONS:
        assert token_value(ATTRIBUTION_TOKENS[value])  # 颜色来自令牌
    for value in STATUSES:
        assert token_value(STATUS_TOKENS[value])


def test_ui_source_has_no_bare_hex() -> None:
    for path in sorted(UI_DIR.glob("*.py")):
        assert not HEX_RE.findall(path.read_text(encoding="utf-8")), f"{path.name} 有裸色值"


def test_unknown_value_rejected() -> None:
    import pytest

    with pytest.raises(ValueError):
        icon_and_label("不存在", "attribution")
