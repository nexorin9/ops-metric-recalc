# 设计系统（Design System）

经营分析指标复算的界面令牌与控件规范。硬约束是 `uis/UI_BASELINE.md`；本文件是它在
本产品上的落地对照。

**视觉北极星**：像医院纸质交班本的结构（逐行逐条、可勾可追）＋ 本产品自己的那一下——
每行差异都带录音里那一句原话和时间戳。

---

## 一、文件地图

| 文件 | 角色 | 谁改 |
|------|------|------|
| `tokens.json`（项目根） | **令牌真值**。颜色 / 字号 / 间距 / 圆角 / 时长全在这里 | 改这里即改全站外观 |
| `theme.qss`（项目根） | **样式表模板**，只含双花括号包着的令牌路径占位符，不含具体色值 | 加控件样式 |
| `src/ops_metric_recalc/ui/theme.py` | 令牌读取 → 模板渲染 → 装到 `QApplication`；界面侧取色取尺寸的唯一入口 | 加令牌读取能力 |
| `src/ops_metric_recalc/ui/icons.py` | Lucide SVG 图标装载（`currentColor` 由令牌注入） | 加图标 |
| `src/ops_metric_recalc/ui/main_window.py` | **主屏灰度骨架**：会议队列 / 差异清单 / 证据面板 + 状态条；四态切换（任务 3） | 接业务逻辑（任务 42–47） |
| `src/ops_metric_recalc/ui/discrepancy_model.py` | 差异清单九列表模型（任务 3 占位行，任务 42 接真实条目） | 接真实条目 |
| `src/ops_metric_recalc/ui/table_delegate.py` | 单元格绘制：数值列等宽右对齐（任务 43 在此加归因着色） | 加归因着色 |
| `assets/icons/*.svg` | 图标本体，24×24 描边，无色值 | 换图标形状 |
| `design-system/default/tokens.css` | 生成产物：CSS 变量导出，供文档与后续 Web 面板复用 | 不要手改 |
| `design-system/default/theme.qss` / `theme.dark.qss` | 生成产物：渲染后的两套 QSS，供人眼核对 | 不要手改 |
| `docs/screenshots/theme-specimen*.png` | **实测产物**：由 `scripts/render_theme_specimen.py` 真实渲染的令牌样张 | 不要手改 |
| `docs/screenshots/skeleton-baseline.png` | **骨架占位基线**：主屏灰度骨架，模型里是占位行，不是真实数据 | 任务 56 换成实测截图 |

改完 `tokens.json` 后重新生成产物：

```bash
python -m ops_metric_recalc.ui.theme --write
QT_QPA_PLATFORM=offscreen python3 scripts/render_theme_specimen.py
```

---

## 二、令牌语义表

### 2.1 中性色（任何医院产品都先建立这一层）

| 令牌 | 值 | 用途 |
|------|----|------|
| `color.page` | `#F7F8F8` | 页面背景，比纯白柔和，长时间看不刺眼 |
| `color.surface` | `#FFFFFF` | 卡片与表格背景，靠 hairline 分层，不靠大色块 |
| `color.surface-muted` | `#F1F4F5` | 表头、分组框底色 |
| `color.surface-sunken` | `#E9EEEF` | 进度槽、禁用底 |
| `color.border` | `#E3E7EA` | 1px 分隔线 |
| `color.border-strong` | `#CFD6DA` | 控件边框 |
| `color.text` | `#1A1F24` | 主文字，不用纯黑 |
| `color.text-secondary` | `#5B6670` | 说明、时间、来源 |
| `color.text-placeholder` | `#98A2AC` | 仅 placeholder 与禁用态 |

### 2.2 主色与语义四色

| 令牌 | 值 | 语义 | 用在哪 |
|------|----|------|--------|
| `color.brand` | `#0E7490` | 主色（深青） | 唯一主按钮、选中态、焦点环、关键数据 |
| `color.brand-hover` / `brand-active` | `#0B5D73` / `#094C5E` | 主色两态 | 悬停、按下 |
| `color.brand-subtle` | `#E6F2F6` | 主色浅底 | 选中行底色，不作大面积背景 |
| `color.danger` | `#B42318` | 失败、必须处理 | 取数失败、写回被拒、错态 |
| `color.warning` | `#B54708` | 待确认、临界 | 口径待签认、不可判定 |
| `color.success` | `#067647` | 通过、已闭环 | 口径已写回并拿到回执 |
| `color.info` | `#175CD3` | 提示、说明 | 加载中、模型降级横幅 |
| `color.ring` | `#0E7490` | 焦点环 | 所有可聚焦控件的可见焦点 |

语义四色**不挪用为装饰**，且**颜色不单独承载含义**：四类归因（一致 / 口径差 / 数据差 /
不可判定）在界面上同时给图标与文字，灰度打印与色觉障碍下仍可读。

### 2.3 字体、间距、圆角、动效

| 组 | 取值 | 约束 |
|----|------|------|
| `font.family.sans` | `"PingFang SC", "HarmonyOS Sans SC", "Source Han Sans SC", "Microsoft YaHei", system-ui` | 中文系统栈，不引入需联网加载的字体 |
| `font.family.mono` | `ui-monospace, "SF Mono", Menlo, Consolas, monospace` | 表格数值列用等宽字体代替 `tabular-nums` |
| `font.size.*` | 11 / 12 / 13 / 14 / 16 / 20 / 26 / 32 | 2xs 辅助标记、xs 表头、sm 表格正文、base 正文、lg 区块标题、xl 小节标题、2xl 页面标题、3xl 概览数字；**正文不小于 12px** |
| `font.weight.*` | 400 / 500 / 600 | 中文里 700 以上会糊，封顶 600 |
| `space.*` | 4 / 8 / 12 / 16 / 20 / 24 / 32 / 40 | 4 为基数、8 为主格；卡片内边距 16、区块之间 24、大区块之间 32 |
| `radius.sm` / `radius.md` | 6 / 8 | 按钮与输入控件 6，卡片与浮层 8 |
| `duration.1–4` | 120 / 180 / 240 / 320 ms | 见第五节「动效只用三处」 |
| `size.row` / `size.header` | 36 / 40 px | 表格标准行高与表头高度 |

深色是**独立令牌组**（`color.dark.*`），不是浅色反相：每个色位在暗底上另给一组可读值。

---

## 三、七态清单

每个可交互元素都要有这七态；少一态等于没做完。核查类产品的实际场景是「数据脏、
网络抖、用户点错」，只做默认态等于只做了演示。

| 态 | 表现 | 落点（`theme.qss` / 代码） |
|----|------|----------------------------|
| **默认** | 控件白底、主文字 `color.text`；表格行高 36px | `QPushButton`、`QTableView` 基础规则 |
| **悬停** | 行底色 `color.row-hover`；控件边框转 `color.brand-border` | `QTableView::item:hover`、`QPushButton:hover` |
| **按下** | 位移 1px 并收紧阴影，时长 120ms | `theme.motion_duration_ms("button-press")` + `QPropertyAnimation` |
| **焦点可见** | 2px 主色外环，键盘 Tab 可见（禁止 `outline: none` 了事） | `QPushButton:focus`、`:focus` 系列规则 |
| **禁用** | 文字 `color.text-placeholder`、底色 `color.surface-muted`、不响应 | `:disabled` 规则 + `QPalette::Disabled` 角色 |
| **加载** | `QProgressBar` + 四段分步日志（转写中 → 抽取中 → 复算中 → 写回中） | 底部状态条，`QProgressBar[state="loading"]` |
| **空** | 「本场会未发现口径或数值差异」+ 两个下一步动作（换一场会 / 查看拒判条目） | 中部表格区，`theme.set_state(widget, "empty")` |
| **错** | 端点 + 状态码 + 受影响指标数 + 重试按钮；不显示空白表 | 顶部横幅 `QFrame#Banner[level="danger"]`、`set_state(widget, "error")` |

---

## 四、一屏一个主角

**主角 = 中部差异清单表**（九列：会上值 / 系统值 / 复算值 / 差异 / 归因 / 口径 /
证据时间戳 / 证据原话 / 置信度）。它占最大视觉权重。

* **唯一同权重主按钮 = 「写回已勾选条目」**（`QPushButton[variant="primary"]`）。
* 「导出差异清单」「查看拒判条目」「重试」一律降级为次级按钮（`variant="ghost"` 或
  默认样式 + 图标）。
* 左侧会议队列（240px）与右侧证据面板都是配角：宽度固定、字号不超过 base、底色用
  `surface`，不与表格争视觉权重。
* 出现两个同权重主按钮、或三档以上字号在同一屏竞争，即判定为未设计。

## 五、动效只用三处

| 位置 | 时长 | 取令牌 | 降级 |
|------|------|--------|------|
| 按钮按下位移 1px | 120ms | `duration.1` | 时长置 0 |
| 证据面板滑入 | 240ms | `duration.3` | 时长置 0 |
| 会议队列 / 差异清单 / 证据视图切换 | 320ms | `duration.4` | 时长置 0 |

其余保持静态——动效不是装饰，是操作反馈。系统开启「减少动效」时
（`OPS_METRIC_RECALC_REDUCED_MOTION=1`，Qt 侧对应 Web 端 `prefers-reduced-motion`
降级块，见 `design-system/default/tokens.css`），三处时长统一置 0，**信息不丢失**。

---

## 六、图标

图标集在 `assets/icons/`，全部是 24×24 描边 SVG，描边色写 `currentColor`——真实颜色
在装载时由令牌注入（`icons.load_icon`），图标本身不含任何色值。

| 图标 | 用途 | 图标 | 用途 |
|------|------|------|------|
| `writeback` | 写回已勾选条目 / 一致 | `conflict` | 版本冲突、口径不可判定 |
| `export` | 导出差异清单 | `empty` | 空态 |
| `evidence` | 证据原话与录音锚点 / 数据差 | `error` | 错态 |
| `loading` | 加载态 | `filter` | 筛选 |
| `retry` | 重试 | `recording` | 录音与会议队列 |

**禁止 emoji 当图标**：emoji 是「像 demo」的最强信号，且 Windows 字体回退后字形不可控。

---

## 七、QSS 的三个先天限制与替代做法

| QSS 不支持 | 本项目的替代做法 | 落点 |
|-----------|----------------|------|
| `box-shadow` | 卡片分层改用 hairline 边框 + `surface` 层级表达 | `QFrame#Card` |
| `font-variant-numeric: tabular-nums` | 表格数值列用等宽字体（`theme.tabular_font()`），数字不跳字 | `theme.tabular_font()` |
| `transition` | 动效走 `QPropertyAnimation`，时长取 `duration` 令牌；降级用环境变量开关 | `theme.motion_duration_ms()` |

---

## 八、验收

```bash
# 令牌与模板能被 theme.py 加载并渲染
python -m ops_metric_recalc.ui.theme --write

# UI 体检要求 0 error
python3 ../cf_ui_ref.py --audit .

# 令牌与控件态的回归测试
pytest tests/test_theme_tokens.py -q
```
