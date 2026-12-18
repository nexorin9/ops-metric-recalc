"""口径限定语 → caliber_code 映射专项。

模型相对规则与检索不可替代的一类能力：把口径限定语映射到一个确定的 caliber_code。
限定语未登记一律落「口径不可判定」，不返回任意候选列表冒充确定值。

- 先精确命中，再按显式登记的同义限定语命中；命中不到即不可判定。
- 多限定语并存按注册顺序组合成复合 caliber_code，组合未登记 → 不可判定。
- 限定语与已抽取 caliber_code 冲突 → 标冲突并要求人工复核。
"""

from __future__ import annotations

from dataclasses import dataclass

# 限定语 → caliber_code（从运营部维护的别名表扩展表加载；这里给出内置登记示例）
QUALIFIER_MAP: dict[str, str] = {
    "按住院那部分算的": "HOSP",
    "住院口径": "HOSP",
    "全院口径": "ALL",
    "不含自费": "NO_SELF_PAY",
    "剔除自费": "NO_SELF_PAY",
    "财务确认口径": "FIN",
    "财务口径": "FIN",
    "标准口径": "STD",
    "分摊后口径": "ALLOCATED",
}
# 同义限定语 → 规范限定语
SYNONYMS: dict[str, str] = {
    "住院部分": "按住院那部分算的",
    "仅住院": "按住院那部分算的",
    "财务确认": "财务确认口径",
    "按财务": "财务确认口径",
}
# 复合口径（按注册顺序拼接后查表）
COMPOSITE_MAP: dict[tuple[str, ...], str] = {
    ("HOSP", "NO_SELF_PAY"): "HOSP_NO_SELF_PAY",
}


@dataclass
class QualifierResult:
    caliber_code: str
    decidable: bool
    conflict: bool = False
    reason_code: str = ""
    matched: list[str] | None = None


def _canonical(phrase: str) -> str:
    return SYNONYMS.get(phrase, phrase)


def resolve_qualifier(
    phrases: list[str], extracted_caliber: str = ""
) -> QualifierResult:
    """把限定语短语列表解析为确定的 caliber_code。"""
    matched: list[str] = []
    codes: list[str] = []
    for phrase in phrases:
        canonical = _canonical(phrase.strip())
        code = QUALIFIER_MAP.get(canonical)
        if code is None:
            return QualifierResult(
                caliber_code="", decidable=False,
                reason_code="CALIBER_UNREGISTERED", matched=matched,
            )
        matched.append(canonical)
        if code not in codes:
            codes.append(code)

    if not codes:
        return QualifierResult(caliber_code="", decidable=False, reason_code="NO_QUALIFIER")

    resolved = ""
    if len(codes) == 1:
        resolved = codes[0]
    else:
        key = tuple(codes)
        if key in COMPOSITE_MAP:
            resolved = COMPOSITE_MAP[key]
        else:
            return QualifierResult(
                caliber_code="", decidable=False,
                reason_code="COMPOSITE_UNREGISTERED", matched=matched,
            )

    conflict = bool(extracted_caliber) and extracted_caliber != resolved
    return QualifierResult(
        caliber_code=resolved, decidable=True, conflict=conflict,
        reason_code="CALIBER_CONFLICT" if conflict else "", matched=matched,
    )
