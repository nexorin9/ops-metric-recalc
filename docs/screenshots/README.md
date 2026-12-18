# 实测截图目录

这里放的必须是**真实运行采集**的渲染结果，禁止用设计稿、示意图或概念图充数。

| 文件 | 性质 | 来源 |
|------|------|------|
| `theme-specimen.png` | 实测产物：浅色设计令牌样张 | `QT_QPA_PLATFORM=offscreen python3 scripts/render_theme_specimen.py`（真实 QSS + 真实控件渲染） |
| `theme-specimen.dark.png` | 实测产物：深色设计令牌样张 | 同上 |
| `skeleton-baseline.png` | **骨架占位基线**（非最终实测证据）：主屏灰度骨架，表里是占位行 | `QT_QPA_PLATFORM=offscreen python3 scripts/capture_skeleton.py` |

界面本体（主屏满数据 / 空态 / 错态 / 加载态 / 证据面板，以及 1440 / 1024 / 768 /
390 四档视口）的截图在收尾任务采集，同样落本目录。

**诚实标注**：`skeleton-baseline.png` 看的是**布局与状态长什么样**（任务 3 的灰度
骨架），不是产品跑起来的样子——模型里是占位行，界面没接任何业务逻辑。收尾任务
会在真实数据跑通后重采一遍实测截图并替换它。四种界面模式的预览图在
`out/_preview/`（运行期产物，发布前清理任务会删）。

`docs/concepts/` 是视觉目标（设计意图），本目录是实测证据，两者不可互相冒充。
