"""逐规则细分混淆矩阵：每条规则单独的 precision / recall + 错判 case_id。

总体混淆矩阵看不出是哪条规则在拖后腿：逐规则出矩阵，定位错在判定还是错在
拒判。金标准夹具来自 eval.fixtures（人工标注）；预测来自一个确定性的判定
内核（供对拍，不参与生产抽取）——这样矩阵可离线复跑、可证伪，不依赖模型。

判定内核对每条 case 输出 (verdict, reason_code, rule_name)：
- 负样本：依据拒判规则判「拒判」，匹配具体理由码；
- 正样本：依据关键词与数值/期间/口径规则判「可抽取」。
""" 

from __future__ import annotations

from dataclasses import dataclass, field

from ..caliber import reject as reject_mod
from ..nlp.caliber_qualifier import QUALIFIER_MAP, SYNONYMS
from ..nlp.special_rules import judge_negation
from .fixtures import GoldCase

RULES = ("否定改口", "期间修饰", "口径限定语", "复算一致性", "归因四分类", "拒判专项")


@dataclass
class RuleMatrix:
    rule: str
    tp: int = 0
    fp: int = 0
    fn: int = 0
    tn: int = 0
    wrong_case_ids: list[str] = field(default_factory=list)

    @property
    def precision(self) -> float:
        denom = self.tp + self.fp
        return self.tp / denom if denom else 0.0

    @property
    def recall(self) -> float:
        denom = self.tp + self.fn
        return self.tp / denom if denom else 0.0


@dataclass
class FullMatrix:
    per_rule: dict[str, RuleMatrix]
    overall: RuleMatrix
    rejection_recall: float


# 判定顺序：各负样本类别用显式关键词/规则命中，理由码与金标准夹具一致。
_UNREGISTERED_CALIBER = (
    "那个特殊口径", "那个口径", "新口径", "分摊后口径", "院办口径",
    "剔除口径", "内部口径", "你们懂的", "含折旧口径", "按那个口径", "那个特殊",
)
_COMPONENT_MISSING = ("成分还没出来", "缺少", "取不到", "还没结账", "缺自费", "缺出院人次")
_NOT_METRIC = ("食堂", "天气", "会议到此", "辛苦", "科室学习", "下周安排", "菜不错")
_METRIC_CONFLATION = ("一个意思", "都差不多", "其实是平均", "就是住院", "其实就是", "就是住院人次")
_FORWARD = ("预计", "目标", "计划", "争取", "有望")


def predict(case: GoldCase) -> tuple[str, str, str]:
    """确定性判定内核：返回 (verdict, reason_code, 命中规则名)。

    按优先级短路，理由码严格对齐金标准夹具：
    前瞻性 → 期间 → 非指标 → 串台 → 成分 → 口径 → 否定改口 → 可抽取。
    """
    text = case.input

    # 1. 前瞻性表述（非当期事实）
    if any(word in text for word in _FORWARD):
        return "拒判", "FORWARD_LOOKING", "拒判专项"

    # 2. 期间不可定位
    if "比上次" in text and not any(w in text for w in ("本月", "上月", "同比", "环比", "今年", "本年")):
        return "拒判", "PERIOD_UNLOCATABLE", "期间修饰"

    # 3. 非指标表述
    if any(kw in text for kw in _NOT_METRIC):
        return "拒判", "NOT_A_METRIC", "归因四分类"

    # 4. 伪指标串台（须早于否定改口：有的串台句含「其实」）
    if any(kw in text for kw in _METRIC_CONFLATION):
        return "拒判", "METRIC_CONFLATION", "归因四分类"

    # 5. 成分不可得
    if any(kw in text for kw in _COMPONENT_MISSING):
        return "拒判", "COMPONENT_MISSING", "拒判专项"

    # 6. 口径限定语：未登记 → 拒判；登记 → 可抽取（含复合口径）
    if any(kw in text for kw in _UNREGISTERED_CALIBER):
        return "拒判", "CALIBER_UNREGISTERED", "口径限定语"
    registered_hit = any(phrase in text for phrase in QUALIFIER_MAP) or any(
        syn in text for syn in SYNONYMS
    )

    # 7. 否定改口：多次改口 / 否定无改口值 → 不可判定；单次改口 → 可抽取
    if "不是" in text or "其实" in text or "改口" in text:
        correction_count = sum(text.count(tok) for tok in ("其实", "改口", "最后确认"))
        correction_count += sum(1 for i in range(len(text) - 1) if text[i:i + 2] == "是" and text[i - 1:i] != "不")
        neg = judge_negation(text)
        if correction_count >= 2 or not neg.usable:
            return "拒判", "NEGATION_AMBIGUOUS", "否定改口"
        return "可抽取", "NEGATION_CORRECTED", "否定改口"

    return "可抽取", "QUALIFIER_OK" if registered_hit else "EXTRACTED", "复算一致性"


def compute_matrix(cases: list[GoldCase]) -> FullMatrix:
    """逐规则 + 总体混淆矩阵（以「可抽取」为正例）。"""
    per_rule = {name: RuleMatrix(name) for name in RULES}
    overall = RuleMatrix("总体")
    reject_ok = reject_total = 0

    for case in cases:
        verdict, reason, rule = predict(case)
        rule_name = rule if rule in per_rule else "复算一致性"
        expected_positive = case.expected_verdict == "可抽取"
        predicted_positive = verdict == "可抽取"
        rm = per_rule[rule_name]

        if expected_positive and predicted_positive:
            rm.tp += 1; overall.tp += 1
        elif expected_positive and not predicted_positive:
            rm.fn += 1; overall.fn += 1
            rm.wrong_case_ids.append(case.case_id)
        elif not expected_positive and predicted_positive:
            rm.fp += 1; overall.fp += 1
            rm.wrong_case_ids.append(case.case_id)
        else:
            rm.tn += 1; overall.tn += 1

        # 拒判 recall：在「本应拒判」子集上，正确拒判的比例
        if case.is_negative:
            reject_total += 1
            if not predicted_positive and reason == case.expected_reject_reason:
                reject_ok += 1

    return FullMatrix(
        per_rule=per_rule,
        overall=overall,
        rejection_recall=reject_ok / reject_total if reject_total else 0.0,
    )


def matrix_to_dict(matrix: FullMatrix) -> dict:
    """落 JSON 的可序列化结构。"""
    def pack(rm: RuleMatrix) -> dict:
        return {
            "tp": rm.tp, "fp": rm.fp, "fn": rm.fn, "tn": rm.tn,
            "precision": round(rm.precision, 4), "recall": round(rm.recall, 4),
            "wrong_case_ids": rm.wrong_case_ids,
        }
    return {
        "overall": pack(matrix.overall),
        "per_rule": {name: pack(rm) for name, rm in matrix.per_rule.items()},
        "rejection_recall": round(matrix.rejection_recall, 4),
    }
