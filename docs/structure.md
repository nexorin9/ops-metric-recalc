# 项目结构（完整目录树）

每个目录与关键文件后跟一句职责注释。README 只保留精简版，完整树在此。

```text
ops-metric-recalc/
├── README.md                       产品说明（用户向，不含过程文档）
├── qrcode.jpg                      公众号二维码
├── verify.sh                       一键可重复验证脚本（建环境→跑样例→校验→pytest）
├── .env.example                    16 个凭据位样例，无真实凭据
├── requirements.txt                依赖清单（离线语音引擎 + 界面 + 接口）
├── pyproject.toml                  打包与命令行入口配置
├── tokens.json                     设计令牌真值（颜色/字号/间距/圆角/动效）
├── theme.qss                       样式表模板（只含令牌占位符，由 theme.py 注入）
├── assets/icons/                   Lucide SVG 图标集（当前色注入，无 emoji）
├── design-system/default/          生成产物：两套渲染 QSS + tokens.css
├── src/ops_metric_recalc/
│   ├── cli.py                      CLI 入口：run-once / doctor / check-auth
│   ├── config.py                   16 个环境变量配置面（凭据集中一处）
│   ├── audio.py                    音频解码为 16k 单声道 + 能量包络
│   ├── transcript.py               转写片段装载与锚点交叉校验
│   ├── alias_table.py              别名词表接入（多表头 / 合并单元格）
│   ├── indicator_table.py          运营部导出表接入（万元归一 / GB18030）
│   ├── state_store.py              SQLite 状态链 + 断点续跑
│   ├── degradation.py              模型不可达降级（横幅 / 写回锁定 / 零网络）
│   ├── obs.py                      结构化日志 + 错误码 + 运行摘要
│   ├── audit_chain.py              审计 JSONL 链（复算留痕→回执，按锚点反查）
│   ├── fixture_guard.py            夹具冻结 / 目录隔离 / prompt 防泄漏校验
│   ├── extract.py                  指标四元组抽取入口
│   ├── asr/                        本地离线 ASR（流水线 / 权重自检 / 热词 AB /
│   │                               说话人合并 / 片段单调性 / 流式双通道）
│   ├── ingest/                     投递目录监听 / 文件名脱敏 / 解码策略
│   ├── nlp/                        网关 / 语义抽取 / 否定改口 / 口径限定语 /
│   │                               错误分级 / 规则基线
│   ├── caliber/                    口径表 / 规则 R1-R7 / 复算 / 归因 / 签认 /
│   │                               拒判 / 边界用例
│   ├── adapters/                   取数三形态（HTTP 双读 / Oracle 只读视图 /
│   │                               文件投递）+ conformance + 来源白名单
│   ├── writeback/                  写回客户端 / 幂等 / 回执 / 412 冲突 /
│   │                               前置四校验 / 回滚 / 督办转办
│   ├── eval/                       金标准夹具 / 混淆矩阵 / 门槛 / 复算对拍
│   ├── report/                     差异清单导出（CSV BOM + XLSX）/ benchmark
│   ├── ui/                         桌面界面（主窗口 / 差异模型 / 归因 delegate /
│   │                               证据面板 / 写回交互 / 托盘 / 令牌主题 / 图标）
│   └── data/calibers.seed.json     首批 5 个指标的种子口径表
├── scripts/
│   ├── make_samples.py             样例会生成器（真实语音 + 脏表格）
│   ├── capture_skeleton.py         骨架离屏渲染
│   ├── capture_previews.py         UI 任务组骨架预览渲染
│   ├── capture_screens.py          真实运行截图采集（金标准回归后）
│   ├── render_theme_specimen.py    令牌样张渲染器
│   ├── fetch_public_corpora.py     公开语料获取（离线降级）
│   └── make_benchmark.py           benchmark 报告生成
├── tests/
│   ├── samples/meeting-inbox/      样例会投递目录（录音 / 词表 / 导出表 / 名单）
│   ├── gold/  src/tests/gold/      金标准夹具（cases / frozen，冻结防篡改）
│   ├── ui_fixtures.py              UI 构造数据（TEST- 前缀，反拟真）
│   └── test_*.py                   全量回归（状态 / 导出 / 降级 / 日志 / 审计 /
│                                   benchmark / 防泄漏 / UI / 写回 / 语音 / 取数）
├── docs/
│   ├── cli.md                      命令 / 配置 / 错误 / 对接详细参考
│   ├── examples.md                 典型场景完整版
│   ├── structure.md                本文件：完整目录树
│   ├── deploy-offline.md           院内离线部署说明
│   ├── ui-stack.md                 UI 技术选型六项决策
│   ├── DESIGN.md                   令牌语义表 / 七态清单 / 动效三处
│   ├── concepts/                   结构化视觉目标卡（非效果图）
│   └── screenshots/                真实运行截图（脚本采集，非概念图）
├── reports/                        判定证据：金标准矩阵 / 复算对拍 / benchmark
├── audit/                          运行期留痕（复算 / 回执，发布前清理）
├── out/                            运行期产物（差异清单，发布前清理）
└── logs/                           运行期结构化日志（发布前清理）
```
