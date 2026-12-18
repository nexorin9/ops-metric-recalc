# UI 技术选型（落地对照）

本文件是研究阶段 UI 技术选型六项决策在本项目上的**落地对照**；硬约束见 `uis/UI_BASELINE.md`。

**视觉北极星**：像医院纸质交班本的结构（逐行逐条、可勾可追）＋ 本产品自己的那一下——每行差异都带录音里那一句原话和时间戳。

## 六项决策

| # | 决策项 | 结论 |
|---|---|---|
| 1 | **渲染栈** | **PySide6 桌面应用**（主窗口 + 系统托盘常驻）。理由：产品要在统计员的办公机上常驻、监看投递目录、就地拖一场会进来跑；单机桌面程序不占院内端口，出站访问院内系统。令牌先行、控件自绘成本高于写 HTML，但本产品是「核对类表格工具」而非表单应用，Qt 的表格性能与桌面集成更合适。若后续要做浏览器端共享看板，再评估本机 Web 工作台。 |
| 2 | **组件与样式方案** | 原生控件 + **自建令牌层**，不引重型 UI 框架（默认皮肤正是「模板感」的来源）。令牌真值文件：**项目根 `tokens.json`**（机器读）+ **项目根 `theme.qss`**（样式表模板，双花括号占位符由 **`src/ops_metric_recalc/ui/theme.py`** 在启动时注入）+ `docs/DESIGN.md`（语义表与七态清单）。生成产物在 `design-system/default/`（渲染后的两套 QSS 与 CSS 变量导出）。界面代码里除 `0` / `1px` / `100%` 外不出现裸色值与裸字号。 |
| 3 | **图标与字体** | 图标：**Lucide SVG**（`assets/icons/`，写回 / 导出 / 证据 / 冲突 / 空态 / 错态 / 加载 / 筛选 / 重试 / 录音 共 10 个），描边色写 `currentColor`，真实颜色由 `ui/icons.py` 在装载时从令牌注入；**禁用 emoji 当图标**，也不用 PNG 缩放与 Qt 内置方块图标。字体：中文系统字体栈 `"PingFang SC", "HarmonyOS Sans SC", "Source Han Sans SC", "Microsoft YaHei", system-ui`；数值列右对齐并开 `tabular-nums`（QSS 无此属性，改用等宽字体）。 |
| 4 | **动效** | 四档时长 120 / 180 / 240 / 320ms，**全局只用三处**：按下位移 120ms、证据面板滑入 240ms、视图切换 320ms；其余保持静态。降级：系统开启减少动效时把三处时长统一置 0（Qt 侧以 `OPS_METRIC_RECALC_REDUCED_MOTION=1` + `theme.reduced_motion_enabled()` 实现，Web 端对应 `prefers-reduced-motion` 块）。 |
| 5 | **数据可视化** | 主界面是**核查型表格**而非图表页：`QTableView` + `QAbstractTableModel`（九列），粘性表头、行高 36px、行悬停、数值右对齐 + `tabular-nums`、超长原话省略号 + 悬浮全文；超过 200 行走分页。空态给下一步动作（换一场会 / 查看拒判条目），错态给端点 + 状态码 + 受影响指标数 + 重试按钮。 |
| 6 | **视觉验收方式** | 离屏渲染：`QT_QPA_PLATFORM=offscreen` + `QWidget.grab()`。视口清单 **1440 / 1024 / 768 / 390**；必备状态 **空 / 错 / 加载 / 满数据 / 证据面板**。截图落 `docs/screenshots/`（令牌样张已由 `scripts/render_theme_specimen.py` 真实渲染落盘，界面截图 Phase 4 收尾采集），骨架阶段先落 `out/_preview/`。机检：`python3 cf_ui_ref.py --audit .` 要求 **0 error**（当前 0 error / 1 warn，warn 为 `PX_FONT_SIZE`：QSS 无 rem 单位，基线的 rem 规则只适用于 Web 端）。 |

## 七态齐备清单（设计系统任务逐条落地）

| 态 | 表现 | 落点 |
|---|---|---|
| 默认 | 表格行高 36px，白底，主文字 `#1A1F24` | `theme.qss` `QTableView` |
| 悬停 | 行底色 `#F2F5F6`，左侧 2px 主色标记 | `theme.qss` `QTableView::item:hover` |
| 按下 | 控件位移 1px，时长 120ms | `theme.py` 动效令牌 |
| 焦点可见 | 2px 主色外环，键盘 Tab 可见 | `theme.qss` `:focus-visible` |
| 禁用 | 文字 `#5B6670`、底色 `#F7F8F8`、不响应 | `QPalette::Disabled` 角色 |
| 加载 | `QProgressBar` + 四段分步日志（转写中 → 抽取中 → 复算中 → 写回中） | 底部状态条 |
| 空 | 「本场会未发现口径或数值差异」+ 两个下一步动作按钮 | 中部表格区 |
| 错 | 端点 + 状态码 + 受影响指标数 + 重试按钮 | 顶部横幅 |

## 一屏一个主角

主角 = 中部差异清单表。**唯一**同权重主按钮是「写回已勾选条目」；「导出」「重试」「查看拒判」一律次级按钮，导出与重试走图标按钮 + 文字。
