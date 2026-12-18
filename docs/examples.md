# 典型场景（可复制命令）

本文是 README「典型场景」的完整版，包含三个岗位的端到端工作流。命令中的会议号与
数值均为脱敏构造样例，院内实际使用时替换为你自己的投递目录与会议号。

## 场景 1：运营部统计员 · 会后 5 分钟出差异清单

会开完了，录音和运营部导出的月度指标表都躺在投递目录里。统计员不想再翻 PPT。

```bash
# 1) 确认这场会的材料齐了（录音 + 别名词表 + 导出表）
ls /data/meeting-inbox/M202610-OPS-01/

# 2) 跑复算
python -m ops_metric_recalc.cli run-once --meeting-id M202610-OPS-01

# 3) 看结果：每行一个差异，带证据时间戳
column -s, -t out/M202610-OPS-01/recalc-table.csv | less -S
```

产出：一份三行的差异清单——床位使用率是**口径差**（会上按住院口径说 78.5，系统按全院口径记 82.3，两边各自复算都对得上）、平均住院日**一致**、医保收入占比是**数据差**（系统值 38.5 与系统自己的成分复算 41.0 对不上）。

## 场景 2：财务科成本会计 · 复核口径差

差异清单里有一行是口径差，财务科要看清到底差在哪。

```bash
# 看这一行的留痕：会上值、系统值、复算值、两套口径的版本
grep BED_OCC audit/recalc-ledger.jsonl | python -m json.tool

# 看未纳入清单：哪些数没进主表、为什么
cat out/M202610-OPS-01/recalc-undecided.csv
```

产出：留痕里能看清「会上按 HOSP v3 复算 78.50，系统按 ALL v2 复算 82.30」；次均费用因为总费用成分缺失进了未纳入清单，理由码写明是缺哪个成分——不用再翻系统问一遍。

## 场景 3：运营部主管 · 确认后再改口径

主管不逐条听录音，只看差异行点开的那句原话。

```bash
# 按会议号与时间点反查该分钟的全部留痕
grep 'M202610-OPS-01' audit/recalc-ledger.jsonl | grep '"evidence_start_ms": 10000'
```

产出：定位到「本月床位使用率是 78.5%」这一句，连同当时的口径版本一起确认；未确认的条目不会进入写回，写回后还会留下回执号，重跑同一场会不会写第二遍。

## 场景 4：信息科 · 离线部署与体检

```bash
# 权重与凭据自检
python -m ops_metric_recalc.cli doctor

# 逐个端点验凭据（401 报变量名、5xx 报状态码）
python -m ops_metric_recalc.cli check-auth

# 一键验证（离线预装依赖后）
OPS_VERIFY_SKIP_INSTALL=1 ./verify.sh
```

完整离线部署步骤见 `docs/deploy-offline.md`。
