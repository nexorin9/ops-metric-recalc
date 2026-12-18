# design-system/ —— 生成产物目录

**令牌真值不在这里**，在项目根的 `tokens.json`。本目录只放由
`src/ops_metric_recalc/ui/theme.py` 渲染出来的产物，供人眼核对与后续复用。

| 文件 | 内容 | 生成命令 |
|------|------|----------|
| `default/theme.qss` | 浅色变体渲染后的 QSS（令牌已注入，可直接读） | `python -m ops_metric_recalc.ui.theme --write` |
| `default/theme.dark.qss` | 深色变体渲染后的 QSS | 同上 |
| `default/tokens.css` | CSS 变量导出（含 `prefers-reduced-motion` 降级块），供文档与后续 Web 面板复用同一套令牌 | 同上 |

骨架来源：`python3 ../cf_ui_ref.py --design-system -p "经营分析指标复算" --query
"hospital operations metric recalculation desktop workbench discrepancy list" --stack pyqt --out .`
—— 生成器只给初稿，配色与字体已按 `uis/UI_BASELINE.md` 逐项改写进项目根的
`tokens.json`；重跑生成器会覆盖本目录产物，**不会**覆盖令牌真值。

令牌语义表、七态清单、一屏一个主角与动效三处，见 `docs/DESIGN.md`。
