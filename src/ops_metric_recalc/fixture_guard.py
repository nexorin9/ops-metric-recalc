"""夹具冻结与防泄漏校验：规则改动只允许新增 case，不得改既有期望值。

金标准一旦冻结就不能被规则改动带着走，否则对拍没有意义。四道闸：

1. **冻结哈希**：``tests/gold/frozen.json`` 记录的既有 case 哈希被改动即失败，
   报出被改的 case_id；
2. **只增不改**：提交夹具变更时既有 case 的哈希必须未变；
3. **物理隔离**：``tests/gold/`` 与 ``tests/stress/`` 不得互相引用，压力集结果
   不得出现在准确率报告里；
4. **prompt 防泄漏**：抽取模型的 prompt 与示例不得包含夹具原话。
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

#: 参与冻结哈希的期望字段（与 eval/fixtures.py 的 GoldCase.expected_hash 同源）
EXPECTED_FIELDS = (
    "input", "expected_verdict", "expected_spoken_metric", "expected_caliber_code",
    "expected_attribution", "expected_reject_reason", "is_negative", "negative_kind",
)


class FixtureGuardError(RuntimeError):
    """夹具冻结/隔离/防泄漏校验失败。"""


def case_hash(case: dict[str, Any]) -> str:
    """对一条 case 的期望字段算稳定哈希（与 fixtures.py 算法逐字节一致）。"""
    payload = {name: case.get(name) for name in EXPECTED_FIELDS if name in case}
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def verify_frozen(gold_dir: str | Path) -> list[str]:
    """校验既有 case 的冻结哈希；返回被改动的 case_id 列表（空=通过）。

    ``frozen.json`` 是 ``{case_id: hash}`` 映射。新增 case 不在快照里，不影响；
    既有 case 被改或被删都判为改动并报出 case_id。
    """
    from .eval.fixtures import load_cases

    gold_dir = Path(gold_dir)
    cases_path = gold_dir / "cases.json"
    frozen_path = gold_dir / "frozen.json"
    if not cases_path.is_file() or not frozen_path.is_file():
        raise FixtureGuardError("缺少 cases.json 或 frozen.json")
    snapshot = json.loads(frozen_path.read_text(encoding="utf-8"))
    current = {c.case_id: c.expected_hash() for c in load_cases(cases_path)}
    changed: list[str] = []
    for case_id, digest in snapshot.items():
        if case_id not in current or current[case_id] != digest:
            changed.append(case_id)
    return sorted(changed)


def check_isolation(gold_dir: str | Path, stress_dir: str | Path) -> list[str]:
    """两目录不得互相引用；返回违规说明列表（空=通过）。"""
    gold_dir, stress_dir = Path(gold_dir), Path(stress_dir)
    violations: list[str] = []
    gold_text = "\n".join(
        p.read_text(encoding="utf-8", errors="ignore")
        for p in gold_dir.glob("*") if p.is_file()
    ) if gold_dir.is_dir() else ""
    stress_text = "\n".join(
        p.read_text(encoding="utf-8", errors="ignore")
        for p in stress_dir.glob("*") if p.is_file()
    ) if stress_dir.is_dir() else ""
    if stress_dir.name in gold_text or "stress/" in gold_text:
        violations.append("gold 目录引用了 stress 压力集")
    if gold_dir.name in stress_text or "gold/" in stress_text:
        violations.append("stress 目录引用了 gold 金标准")
    return violations


def check_prompt_leak(prompt_path: str | Path, gold_dir: str | Path) -> list[str]:
    """prompt 模板不得包含夹具原话；返回泄漏的原话片段（空=通过）。"""
    prompt_path = Path(prompt_path)
    if not prompt_path.is_file():
        return []
    prompt = prompt_path.read_text(encoding="utf-8")
    cases_path = Path(gold_dir) / "cases.json"
    if not cases_path.is_file():
        return []
    cases = json.loads(cases_path.read_text(encoding="utf-8"))
    leaks: list[str] = []
    for case in cases:
        quote = str(case.get("evidence_quote") or case.get("utterance") or "").strip()
        if len(quote) >= 6 and quote in prompt:
            leaks.append(quote)
    return sorted(set(leaks))
