"""设计令牌 → QSS 渲染器。

令牌真源是项目根的 ``tokens.json``（按 ``uis/UI_BASELINE.md`` 改写后的 DTCG 结构），
样式表模板是项目根的 ``theme.qss``（只含 ``{{令牌路径}}`` 占位符）。本模块做三件事：

1. 把 DTCG 令牌树摊平成 ``color.brand`` / ``font.size.base`` 这样的点号路径，
   并解析 ``{color.brand}`` 形式的引用；
2. 用模板渲染出最终 QSS——模板里不出现任何具体色值，颜色、字号、间距、圆角
   全部来自令牌；
3. 提供界面侧的运行时入口（:func:`apply_theme`、:func:`token_value`、
   :func:`set_state`、:func:`tabular_font`）。

**为什么不用 ``.format``**：QSS 自身就是大括号语法，模板只能走 ``{{占位符}}``
加字符串替换。

**QSS 的三个先天限制**（映射关系记在 ``docs/DESIGN.md``）：

* QSS 无 ``box-shadow``：卡片分层改用 hairline 边框 + surface 层级表达；
* QSS 无 ``font-variant-numeric: tabular-nums``：表格数值列改用等宽字体
  （:func:`tabular_font`），达到数字不跳字的同等效果；
* QSS 无 ``transition``：动效走 ``QPropertyAnimation``，时长取 ``duration`` 令牌；
  Web 端的 ``prefers-reduced-motion`` 降级在 Qt 侧对应 :func:`reduced_motion_enabled`
  （环境变量 ``OPS_METRIC_RECALC_REDUCED_MOTION``），动效关闭但信息不丢失。
"""

from __future__ import annotations

import json
import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

#: 项目根（src/ops_metric_recalc/ui/theme.py → 上溯三级）
PROJECT_ROOT = Path(__file__).resolve().parents[3]
#: 令牌真源
TOKENS_JSON = PROJECT_ROOT / "tokens.json"
#: QSS 模板（只含 {{令牌路径}} 占位符）
QSS_TEMPLATE = PROJECT_ROOT / "theme.qss"
#: 生成产物目录（渲染后的 QSS 与 CSS 变量导出）
DESIGN_SYSTEM_DIR = PROJECT_ROOT / "design-system" / "default"

VARIANTS = ("light", "dark")

#: 界面状态（QSS 里用动态属性选择器落地，见 :func:`set_state`）
UI_STATES = ("default", "hover", "pressed", "focus", "disabled", "loading", "empty", "error")

#: 全站只允许这三处动效（基线「动效不超过三处」），时长全部取自 duration 令牌
MOTION_PLAN = {
    "button-press": 1,  # 按下位移 1px
    "panel-enter": 3,   # 证据面板滑入 240ms
    "view-switch": 4,   # 视图切换 320ms
}


# --------------------------------------------------------------------------- 令牌读取

def load_tokens(path: Path | None = None) -> dict[str, Any]:
    """读取令牌真源文件。"""
    target = Path(path) if path else TOKENS_JSON
    if not target.exists():
        raise FileNotFoundError(f"令牌文件不存在：{target}")
    return json.loads(target.read_text(encoding="utf-8"))


def _flatten(node: Any, prefix: str, out: dict[str, Any]) -> None:
    """把 DTCG 树摊平成点号路径；``$`` 前缀的键（DTCG 元信息）跳过。"""
    if not isinstance(node, dict):
        return
    for key, val in node.items():
        if key.startswith("$"):
            continue
        path = f"{prefix}.{key}" if prefix else key
        if isinstance(val, dict) and "$value" in val:
            out[path] = val["$value"]
        elif isinstance(val, dict):
            _flatten(val, path, out)
        else:
            out[path] = val


def _resolve_refs(flat: dict[str, Any]) -> dict[str, Any]:
    """解析 ``{color.brand}`` 形式的引用（可多级）。"""
    resolved: dict[str, Any] = {}
    for key, val in flat.items():
        value = val
        for _ in range(10):
            if isinstance(value, str) and value.startswith("{") and value.endswith("}"):
                ref = value[1:-1]
                if ref not in flat:
                    raise KeyError(f"令牌 {key} 引用了不存在的路径：{ref}")
                value = flat[ref]
                continue
            break
        resolved[key] = value
    return resolved


def resolve_tokens(tokens: dict[str, Any], variant: str = "light") -> dict[str, Any]:
    """摊平并解析令牌，得到该变体下的点号路径字典。

    ``color`` 组按变体取值：``color.brand`` 在浅色下是深青，在深色下是暗底可读变体。
    其余组（字体、间距、圆角、时长、尺寸）与配色无关，两个变体共用。
    """
    if variant not in VARIANTS:
        raise ValueError(f"未知配色变体：{variant}（可选：{VARIANTS}）")
    flat: dict[str, Any] = {}
    for key, val in tokens.items():
        if key.startswith("$") or key in {"meta", "color", "motion"}:
            continue
        _flatten(val, key, flat)
    colors = tokens.get("color", {})
    _flatten(colors.get(variant, {}), "color", flat)
    return _resolve_refs(flat)


def token_keys(tokens: dict[str, Any] | None = None, variant: str = "light") -> list[str]:
    """列出该变体下全部令牌路径（供文档与一致性测试用）。"""
    data = tokens if tokens is not None else load_tokens()
    return sorted(resolve_tokens(data, variant))


def token_value(path: str, variant: str = "light", default: Any = None) -> Any:
    """按点号路径取一个令牌值。

    自绘控件拿不到 QSS，只能直接读令牌——这个函数就是它们的入口，保证界面上
    不出现写死的色值与尺寸。路径不存在时返回 ``default``；``default`` 也没给则抛
    ``KeyError``。
    """
    flat = resolve_tokens(load_tokens(), variant)
    if path in flat:
        return flat[path]
    if default is not None:
        return default
    raise KeyError(f"令牌不存在：{path}（变体 {variant}）")


# --------------------------------------------------------------------------- QSS 渲染

def load_template(path: Path | None = None) -> str:
    """读 QSS 模板文本。"""
    target = Path(path) if path else QSS_TEMPLATE
    if not target.exists():
        raise FileNotFoundError(f"样式表模板不存在：{target}")
    return target.read_text(encoding="utf-8")


def render_qss(tokens: dict[str, Any] | None = None, variant: str = "light") -> str:
    """渲染该变体的 QSS 文本。模板里只出现 ``{{令牌路径}}`` 占位符。"""
    data = tokens if tokens is not None else load_tokens()
    flat = resolve_tokens(data, variant)
    out = load_template().replace("{{variant}}", variant)
    for key, value in flat.items():
        out = out.replace("{{" + key + "}}", str(value))
    leftover = unresolved_placeholders(out)
    if leftover:
        raise KeyError(f"模板占位符未解析：{leftover}")
    return out


#: 双花括号里「像令牌路径」的片段（点号 + 字母数字）；散文里的花括号不误报
_PLACEHOLDER_RE = re.compile(r"\{\{([A-Za-z0-9_.-]+)\}\}")


def unresolved_placeholders(qss: str) -> list[str]:
    """列出渲染结果里仍是令牌路径形态的占位符（正常应为空）。"""
    return sorted(set(_PLACEHOLDER_RE.findall(qss)))


@lru_cache(maxsize=4)
def load_qss(variant: str = "light") -> str:
    """取渲染后的 QSS 文本（按变体缓存）。"""
    return render_qss(variant=variant)


def write_tokens_css(tokens: dict[str, Any] | None = None, path: Path | None = None) -> Path:
    """导出 CSS 变量（``tokens.css``），供文档与后续 Web 面板复用同一套令牌。"""
    data = tokens if tokens is not None else load_tokens()
    target = Path(path) if path else (DESIGN_SYSTEM_DIR / "tokens.css")
    lines = [
        "/* tokens.css —— 由 src/ops_metric_recalc/ui/theme.py 从项目根 tokens.json 导出。",
        "   浅色为默认；深色为独立令牌组，不是浅色反相。 */",
        "",
    ]
    for variant in VARIANTS:
        flat = resolve_tokens(data, variant)
        selector = ":root" if variant == "light" else '[data-theme="dark"]'
        lines.append(f"{selector} {{")
        for key in sorted(flat):
            if not key.startswith(("color.", "font.", "space.", "radius.", "duration.", "size.")):
                continue
            value = flat[key]
            if isinstance(value, (int, float)):
                if key.startswith(("space.", "radius.", "size.")):
                    value = f"{value}px"
                elif key.startswith("duration."):
                    value = f"{value}ms"
            lines.append(f"  --{key.replace('.', '-')}: {value};")
        lines.append("}")
        lines.append("")
    lines += [
        "/* 动效降级：时长归零，只保留透明度变化，信息不丢失。",
        "   Qt 侧对应 theme.reduced_motion_enabled()（环境变量 OPS_METRIC_RECALC_REDUCED_MOTION）。 */",
        "@media (prefers-reduced-motion: reduce) {",
        "  :root {",
        "    --duration-1: 0ms;",
        "    --duration-2: 0ms;",
        "    --duration-3: 0ms;",
        "    --duration-4: 0ms;",
        "  }",
        "}",
        "",
    ]
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(lines), encoding="utf-8")
    return target


def write_rendered_qss(tokens: dict[str, Any] | None = None, out_dir: Path | None = None) -> list[Path]:
    """把两个变体渲染后的 QSS 落盘，供人眼核对（生成产物，勿手改）。"""
    data = tokens if tokens is not None else load_tokens()
    base = Path(out_dir) if out_dir else DESIGN_SYSTEM_DIR
    base.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for variant in VARIANTS:
        target = base / ("theme.qss" if variant == "light" else "theme.dark.qss")
        target.write_text(render_qss(data, variant), encoding="utf-8")
        written.append(target)
    return written


# --------------------------------------------------------------------------- 运行时辅助

def reduced_motion_enabled() -> bool:
    """动效降级开关（Web 端 ``prefers-reduced-motion`` 的 Qt 对应）。

    读取环境变量 ``OPS_METRIC_RECALC_REDUCED_MOTION``，取 ``1/true/on`` 即视为开启：
    动效关闭，但信息不丢失（进度条改为静态色块，提示改为直接显示文案）。
    """
    raw = os.environ.get("OPS_METRIC_RECALC_REDUCED_MOTION", "").strip().lower()
    return raw in {"1", "true", "on", "yes"}


def motion_duration_ms(name: str) -> int:
    """按 :data:`MOTION_PLAN` 取动效时长（毫秒）。

    只有三个允许的动效点；降级开启时返回 0。
    """
    if name not in MOTION_PLAN:
        raise KeyError(f"未定义的动效点：{name}（允许：{sorted(MOTION_PLAN)}）")
    if reduced_motion_enabled():
        return 0
    flat = resolve_tokens(load_tokens(), "light")
    return int(flat[f"duration.{MOTION_PLAN[name]}"])


def apply_theme(app: Any, variant: str = "light") -> str:
    """把该变体的 QSS 装到 ``QApplication`` 上，返回装入的 QSS 文本。

    深浅两套令牌都备好；跟随系统时由调用方按 ``QApplication`` 的调色板决定变体。
    """
    qss = load_qss(variant)
    app.setStyleSheet(qss)
    return qss


def set_state(widget: Any, state: str) -> None:
    """切控件状态（``loading`` / ``empty`` / ``error`` …），QSS 动态属性生效。

    Qt 的动态属性选择器要求属性变更后重新抛光控件，否则不重绘。
    """
    if state not in UI_STATES:
        raise ValueError(f"未知界面状态：{state}（允许：{UI_STATES}）")
    widget.setProperty("state", state)
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)
    widget.update()


def tabular_font(size: int = 13, weight: int = 400) -> Any:
    """表格数字列用的等宽数字字体。

    QSS 不支持 ``font-variant-numeric: tabular-nums``，这里用等宽字体达到同样的
    「数字不跳字」效果——时间列、计数列、金额列必须走这个字体。
    """
    from PySide6.QtGui import QFont

    font = QFont()
    font.setStyleHint(QFont.StyleHint.TypeWriter)
    font.setFixedPitch(True)
    font.setPointSize(max(6, round(size * 0.75)))
    font.setWeight(QFont.Weight(weight))
    return font


def main(argv: list[str] | None = None) -> int:
    """``python -m ops_metric_recalc.ui.theme --write``：渲染 QSS 并导出 CSS 变量。"""
    import argparse

    parser = argparse.ArgumentParser(description="从 tokens.json 渲染 theme.qss")
    parser.add_argument("--write", action="store_true", help="落盘渲染后的 QSS 与 tokens.css")
    parser.add_argument("--variant", default="light", choices=list(VARIANTS))
    parser.add_argument("--tokens", default="", help="令牌文件路径（默认项目根 tokens.json）")
    args = parser.parse_args(argv)

    tokens = load_tokens(Path(args.tokens)) if args.tokens else load_tokens()
    if args.write:
        for path in write_rendered_qss(tokens):
            print(f"已生成 {path}")
        print(f"已生成 {write_tokens_css(tokens)}")
    else:
        print(render_qss(tokens, args.variant))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
