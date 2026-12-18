# 院内离线部署说明

适用：内网无外网、录音不出院的经营分析指标复算部署。科员按本页从零到跑出差异清单。

## 1. 部署拓扑

```
会议系统导出稿 / 投递目录  →  本机复算服务（本产品）  →  out/<MEETING_ID>/ 差异清单
             │                        │
       录音（不出院）            审计 JSONL（只追加）
                                 │
                    运营统计接口 / 财务口径接口 / OA（院内 HTTP）
                    院内 Oracle 只读视图（可选）
```

录音、转写、抽取、复算全部在本机完成；只有取数与写回走院内 HTTP（凭据来自环境变量，
仓库内不存）。模型调用走院内自建 OpenAI 兼容服务，不走外网。

## 2. ASR 权重四组件（本地离线获取与摆放）

无外网时从院内模型仓库获取下列四组件，落到 `ASR_MODEL_DIR` 指向的目录：

| 组件 | 默认模型名 | 用途 | 必备 |
|---|---|---|---|
| 识别模型 | `paraformer-zh` | 语音转文字 | 是 |
| VAD 模型 | `fsmn-vad` | 语音活动检测、切分 | 是 |
| 标点模型 | `ct-punc` | 断句标点 | 否（缺则无标点） |
| 说话人模型 | `cam++` | 说话人分离 | 否（缺则全标 spk0） |

摆放示例（`ASR_MODEL_DIR=/opt/ops-metric-recalc/asr-models`）：

```
asr-models/
├── paraformer-zh/
├── fsmn-vad/
├── ct-punc/
└── cam++/
```

缺 VAD 或识别模型时 `doctor` 报出缺失组件与期望路径，不静默跳过；仅有会议系统导出的
`recording.transcript.json` 时可完全不装 ASR 权重（转写走导出稿）。权重下载脚本见
`scripts/fetch_public_corpora.py --offline`（离线降级退出码 3，不伪造权重）。

## 3. 环境变量清单（16 个）

复制 `.env.example` 为 `.env` 后填写；凭据值不入库、不落明文日志。

| 变量 | 默认值 | 敏感 | 说明 |
|---|---|---|---|
| `OPS_BASE_URL` | 空 | 否 | 运营统计接口基址 |
| `OPS_API_TOKEN` | 空 | 是 | 运营统计接口令牌 |
| `FIN_BASE_URL` | 空 | 否 | 财务口径接口基址 |
| `FIN_API_TOKEN` | 空 | 是 | 财务口径接口令牌 |
| `OA_BASE_URL` | 空 | 否 | 督办转办接口基址 |
| `OA_API_TOKEN` | 空 | 是 | 督办接口令牌 |
| `OPS_DB_DSN` | 空 | 否 | Oracle 只读视图连接串 |
| `OPS_DB_USER` | 空 | 否 | 只读账号 |
| `OPS_DB_PASSWORD` | 空 | 是 | 只读口令 |
| `MODEL_BASE_URL` | 空 | 否 | 院内推理服务基址（OpenAI 兼容） |
| `MODEL_API_KEY` | 空 | 是 | 推理服务令牌 |
| `MODEL_NAME` | 空 | 否 | 模型名 |
| `MODEL_TIMEOUT_S` | 30 | 否 | 调用超时秒 |
| `MODEL_MAX_RETRIES` | 2 | 否 | 429/5xx 退避重试次数 |
| `ASR_MODEL_DIR` | 空 | 否 | 本地离线权重目录 |
| `MEETING_INBOX_DIR` | 空 | 否 | 会议投递根目录 |

## 4. 体检命令

```bash
# 权重齐全性 + 凭据位自检（逐项报变量名与错误码，不打印令牌值）
python -m ops_metric_recalc.cli doctor

# 逐个端点验凭据（含错误码与凭据变量名提示）
python -m ops_metric_recalc.cli check-auth

# 一键验证：建环境→跑样例会→校验产物→pytest 子集（离线预装依赖后设跳过安装）
OPS_VERIFY_SKIP_INSTALL=1 ./verify.sh
```

`doctor` 检查模型/分离/标点/VAD 四组件与路径；`check-auth` 对 OPS/FIN/OA/推理服务
逐个发探测请求，401 报「凭据变量名 + 端点」，5xx 报状态码，不重试鉴权失败。

## 5. 录音保留期与合规

* 录音只在本机解码与转写，不上传外网；`OPS_API_TOKEN` 等凭据从环境变量读，日志脱敏
  （Bearer 令牌、患者可识别路径段一律替换占位）。
* 录音保留期由院方策略决定（建议复算完成并签认后 30 天），超出后从投递目录清理；
  差异清单的审计链（复算留痕 + 写回回执）长期保留供飞检回查。
* 会议投递目录的文件名须脱敏：含住院号 / 身份证 / 患者标识的文件名被拒收（见 ingest），
  不进入复算。

## 6. 降级行为

院内推理服务不可达时：连续失败 3 次自动降级，界面顶部横幅写明「仅显示词典命中条目
（N 条），写回已锁定」；此时写回与督办零网络调用，不产生口径版本变更与督办单；
本地 ASR 转写仍可完成。恢复后显式解除降级并重新签认口径才解锁写回。
