# 命令 / API / 配置详细参考

README 保留速查，本文件是完整参考。所有命令在项目根执行，凭据一律从环境变量读取。

## CLI 子命令

| 命令 | 用途 | 关键参数 |
|------|------|----------|
| `run-once` | 跑一场会的复算，产出差异清单 | `--meeting-id`（必填）、`--inbox`、`--out-root`、`--period` |
| `doctor` | 自检环境、凭据位、权重目录 | 无 |
| `check-auth` | 逐个端点验凭据（401 报变量名，5xx 报状态码，不重试鉴权失败） | 无 |

```bash
python -m ops_metric_recalc.cli run-once --meeting-id M202610-OPS-01 --period 2026-10
python -m ops_metric_recalc.cli doctor
python -m ops_metric_recalc.cli check-auth
```

## 关键配置项（失败时表现）

| 配置项 | 默认值 | 说明 |
|--------|--------|------|
| `MEETING_INBOX_DIR` | 项目内样例目录 | 每场会一个子目录；目录内放录音、别名词表、参会名单、指标导出表 |
| 录音文件名 | 任意 `*.wav/mp3/m4a/flac` | 文件名含住院号/姓名/身份证样式串时拒收并提示改名 |
| 指标别名词表 | `indicator-aliases.xlsx` | 列：别名 / 指标编码 / 指标名称 / 默认口径编码 / 单位 |
| 指标导出表 | `indicator-values*.xlsx` 或 `.csv` | 运营部月度指标表，多表头与合并单元格自动处理 |
| 口径换算表 | `src/ops_metric_recalc/data/calibers.seed.json` | 公式 + 成分项 + 版本；正式版双签后落院内口径字典 |
| 数值容差 R7 | 相对 0.5% 与绝对 0.01 取大者 | 经验推断、无官方依据，界面与导出表均标注 |

完整 16 个环境变量（含默认值与敏感标记）见 `.env.example` 与 `docs/deploy-offline.md`。

## 接口端点与产物

| 路径 | 用途 | 关键字段 |
|------|------|----------|
| `GET {ops_base_url}/api/v1/indicators` | 取系统侧指标值 | period / indicator_code |
| `GET {fin_base_url}/api/v1/caliber` | 取财务口径 | caliber_code / version |
| `PUT /api/v1/indicators/{code}/caliber` | 口径版本写回 | `If-Match` + `Idempotency-Key` |
| `POST {oa_base_url}/api/v1/tasks` | 督办转办 | 差异条目 + 责任人 |
| `out/<会议号>/recalc-table.csv` | 差异清单主表（UTF-8 BOM） | 九列 + 指标编码/名称/口径版本/来源引用 |
| `out/<会议号>/recalc-table.xlsx` | 差异清单主表（数值按数值型落） | 同上 |
| `out/<会议号>/recalc-undecided.csv` | 未纳入清单：拒判条目 + 原因 | 编码/名称/会上值/原因码/原因/时间戳/原话 |
| `audit/recalc-ledger.jsonl` | 复算留痕，一行一条 | 会议号/三方取值/归因/理由码/证据锚点 |
| `audit/caliber-receipts.jsonl` | 写回回执 | 回执号/条目/版本 |
| `logs/run.jsonl` | 结构化运行日志 | ts/level/stage/code/endpoint/meeting_id/item_id |

## 错误与降级

| 场景 | 表现 | 处理方式 |
|------|------|----------|
| 录音是 mp3/m4a 且无 ffmpeg | 报「需要 ffmpeg 解码」 | 装 ffmpeg 后重跑；wav 不受影响 |
| 录音损坏或为空 | 报「音频不可用」并保留原文件 | 重新导出；不产生半份清单 |
| 转写片段落在静音处 | 该片段拒收并计数 | 换会议系统转写导出稿或修录音 |
| 导出表缺列 | 报缺失列清单并停该文件 | 补齐后重跑；不做部分导入 |
| 导出表 GB18030 | 自动回退解码 | 无需人工处理 |
| 口径未登记 | 归因「不可判定」并写明理由 | 补口径表或人工判定 |
| 成分不可得 | 归因「不可判定（成分不可得）」 | 进未纳入清单，不进主表 |
| 401/403 | 停批次不重试，报凭据变量名 | 检查对应 `*_TOKEN` / `MODEL_API_KEY` |
| 429/5xx/超时 | 退避重试 2 次（0.8s/2.4s） | 仍失败则批次失败、不写回 |
| 412 版本冲突 | 弹双方差异，人工二选一 | 以我的为准重提（If-Match+1）或采纳服务端现值 |
| 推理服务不可达 | 连续失败 3 次降级，只出基线条目 | 写回与督办锁定、零网络；恢复并重新签认后解锁 |

## 写回前置四校验

写回请求发出前必须同时满足：人工勾选、口径编码明确、版本签认通过、证据锚点有效。
缺任一即本地拒绝、零网络调用，缺项文案留在差异行原位。
