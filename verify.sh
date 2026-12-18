#!/usr/bin/env bash
# 可重复验证脚本：建虚拟环境 → 装依赖 → 跑一场样例会 → 校验差异清单 → 跑 pytest 子集。
# 幂等：产物落 out/ 与 .venv/（均为可清理目录），重复执行结果一致，不污染源码。
# 退出码 0 = 全部通过；任一步失败即非零退出并打印失败步骤。
set -euo pipefail

cd "$(dirname "$0")"
ROOT="$PWD"
echo "[1/5] 准备虚拟环境 .venv"
if [ ! -x .venv/bin/python ]; then
  # 继承系统 site-packages：离线跳过安装时可复用预装依赖；联网时 pip 覆盖安装
  python3 -m venv --system-site-packages .venv
fi
PY=".venv/bin/python"

echo "[2/5] 安装依赖（离线环境可跳过，用系统已装依赖）"
if [ "${OPS_VERIFY_SKIP_INSTALL:-0}" != "1" ]; then
  "$PY" -m pip install --quiet -r requirements.txt || {
    echo "依赖安装失败：离线环境请设 OPS_VERIFY_SKIP_INSTALL=1 并预装依赖" >&2
    exit 1
  }
fi

echo "[3/5] 跑一场样例会（脱敏样例，全部构造数据）"
export PYTHONPATH="$ROOT/src"
"$PY" -m ops_metric_recalc.cli run-once \
  --meeting-id M202610-OPS-01 \
  --inbox tests/samples/meeting-inbox \
  --period 2026-10

echo "[4/5] 校验差异清单存在且九列齐"
CSV="$ROOT/out/M202610-OPS-01/recalc-table.csv"
if [ ! -s "$CSV" ]; then
  echo "差异清单不存在或为空：$CSV" >&2
  exit 1
fi
"$PY" - "$CSV" <<'PY'
import csv, sys
with open(sys.argv[1], encoding="utf-8-sig", newline="") as f:
    rows = list(csv.reader(f))
expected = ["会上值", "系统值", "复算值", "差异", "归因", "口径", "证据时间戳", "证据原话", "置信度"]
header = rows[0]
missing = [c for c in expected if c not in header]
if missing:
    raise SystemExit(f"差异清单缺列：{missing}")
if len(rows) < 2:
    raise SystemExit("差异清单没有数据行")
print(f"  九列齐、{len(rows)-1} 行数据")
PY

echo "[5/5] 跑 pytest 子集（核心不变量）"
OPS_API_TOKEN=testtok OA_API_TOKEN=testtok \
  "$PY" -m pytest -q \
  tests/test_vertical_slice.py \
  tests/test_matrix_gate.py \
  tests/test_ui_skeleton.py \
  tests/test_gold_freeze.py

echo "verify.sh 全部通过"
exit 0
