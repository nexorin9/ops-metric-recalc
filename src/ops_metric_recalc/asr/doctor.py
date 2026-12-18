"""ASR 权重自检：doctor 子命令逐个组件检查权重齐全性。

权重走本地离线目录（ASR_MODEL_DIR），doctor 自检四个组件
（paraformer-zh / fsmn-vad / ct-punc / cam++）是否齐全，缺哪个报组件名与
期望路径，不静默跳过；模型加载失败给显式错误码。
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

COMPONENTS = ("paraformer-zh", "fsmn-vad", "ct-punc", "cam++")


@dataclass(frozen=True)
class ComponentCheck:
    name: str
    present: bool
    expected_path: str


def check_weights(model_dir: str | Path = "") -> dict:
    """逐个组件自检；返回齐全性 + 缺失清单（含组件名与期望路径）。"""
    root = Path(model_dir or os.environ.get("ASR_MODEL_DIR", "").strip())
    checks: list[ComponentCheck] = []
    for name in COMPONENTS:
        # 组件目录存在，或 root 下有名字匹配的条目（ModelScope 缓存命名）
        present = root.is_dir() and any(root.glob(f"*{name}*"))
        checks.append(ComponentCheck(name, present, str(root / f"<{name}>")))
    missing = [c for c in checks if not c.present]
    return {
        "root": str(root),
        "checks": checks,
        "complete": not missing,
        "missing": [{"name": c.name, "expected": c.expected_path} for c in missing],
    }


def doctor_exit_code(model_dir: str | Path = "") -> int:
    """缺权重返回非 0，供 doctor 子命令退出码。"""
    return 0 if check_weights(model_dir)["complete"] else 1
