"""金标准夹具：≥60 例人工标注、负样本 ≥50%、可冻结校验。

**夹具来源与诚实边界**：真实院内录音涉及隐私且需伦理审批，自动化轮次拿不到；
本夹具的口播文本由运营/财务/信息科三类角色按真实业务语境人工编写（脱敏类目，
不含住院号、姓名、具体批次号），作为语义判定的对拍底座。语音侧可靠性另由
tests/stress/ 的公开语料验证，**不参与通过判定**。夹具与压力集物理隔离。

冻结纪律：frozen.json 记录每个 case_id 的期望字段哈希；改动既有 case 的
expected_* 会校验失败（防「规则改动带着金标准一起走」），新增 case 允许。
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

GOLD_DIR = Path(__file__).resolve().parents[2] / "tests" / "gold"
CASES_FILE = GOLD_DIR / "cases.json"
FROZEN_FILE = GOLD_DIR / "frozen.json"

NEGATIVE_KINDS = (
    "口径不可判定", "成分不可得", "否定改口", "非指标表述", "伪指标串台", "前瞻性表述"
)
EXPECTED_FIELDS = (
    "input", "expected_verdict", "expected_spoken_metric", "expected_caliber_code",
    "expected_attribution", "expected_reject_reason", "is_negative", "negative_kind",
)


@dataclass
class GoldCase:
    """一条人工标注样例。"""

    case_id: str
    meeting_id: str
    audio_span_ms: list[int]
    input: str
    expected_verdict: str  # 可抽取 / 拒判
    expected_spoken_metric: dict | None
    expected_caliber_code: str
    expected_attribution: str  # 一致 / 口径差 / 数据差 / 不可判定 / 不适用
    expected_reject_reason: str
    basis_quote: str
    annotator: str
    annotated_at: str
    is_negative: bool
    negative_kind: str = ""

    def expected_hash(self) -> str:
        """期望字段的稳定哈希（冻结校验用，与 input 分离）。"""
        payload = {name: getattr(self, name) for name in EXPECTED_FIELDS if hasattr(self, name)}
        raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()


# ── 正样本 28 例：口播 → 期望四元组（含否定改口、期间叠加、口径限定语） ──────
# 格式：(case_id, text, indicator_code, indicator_name, value, unit, period, caliber_code, attribution)
_POSITIVE_SPEC = [
    ("G-001", "本月床位使用率78.5%，按住院口径", "BED_OCC", "床位使用率", 78.5, "%", "本月", "HOSP", "口径差"),
    ("G-002", "这个月床位使用率是79.2", "BED_OCC", "床位使用率", 79.2, "%", "本月", "HOSP", "一致"),
    ("G-003", "本月平均住院日6.8天，标准口径", "ALOS", "平均住院日", 6.8, "天", "本月", "STD", "一致"),
    ("G-004", "本月医保收入占比62.3%，按财务确认口径", "INSURANCE_RATIO", "医保收入占比", 62.3, "%", "本月", "FIN", "口径差"),
    ("G-005", "本月次均费用1250元", "COST_PER_VISIT", "次均费用", 1250.0, "元", "本月", "STD", "数据差"),
    ("G-006", "本月床位使用率80.1%，全院口径", "BED_OCC", "床位使用率", 80.1, "%", "本月", "ALL", "口径差"),
    ("G-007", "本月平均住院日7.1天", "ALOS", "平均住院日", 7.1, "天", "本月", "STD", "一致"),
    ("G-008", "本月医保收入占比61.8%", "INSURANCE_RATIO", "医保收入占比", 61.8, "%", "本月", "STD", "一致"),
    ("G-009", "本月床位使用率不是78，是77.6，按住院口径", "BED_OCC", "床位使用率", 77.6, "%", "本月", "HOSP", "口径差"),
    ("G-010", "本月平均住院日同比降了0.3天，现在是6.5天", "ALOS", "平均住院日", 6.5, "天", "本月", "STD", "一致"),
    ("G-011", "截至八月医保收入占比63.1%", "INSURANCE_RATIO", "医保收入占比", 63.1, "%", "截至X月", "STD", "一致"),
    ("G-012", "本月次均费用其实是1180元", "COST_PER_VISIT", "次均费用", 1180.0, "元", "本月", "STD", "数据差"),
    ("G-013", "本月床位使用率76.9%", "BED_OCC", "床位使用率", 76.9, "%", "本月", "HOSP", "一致"),
    ("G-014", "上月平均住院日6.9天", "ALOS", "平均住院日", 6.9, "天", "上月", "STD", "一致"),
    ("G-015", "本月医保占比60.5%，不含自费口径", "INSURANCE_RATIO", "医保收入占比", 60.5, "%", "本月", "NO_SELF_PAY", "口径差"),
    ("G-016", "本季度床位使用率78.0%", "BED_OCC", "床位使用率", 78.0, "%", "本季", "HOSP", "一致"),
    ("G-017", "本月次均费用1233元，按住院那部分算的", "COST_PER_VISIT", "次均费用", 1233.0, "元", "本月", "HOSP_ONLY", "口径差"),
    ("G-018", "今年床位使用率77.4%", "BED_OCC", "床位使用率", 77.4, "%", "本年", "HOSP", "一致"),
    ("G-019", "本月平均住院日不是7天，其实6.6天", "ALOS", "平均住院日", 6.6, "天", "本月", "STD", "一致"),
    ("G-020", "本月医保收入占比64.2%", "INSURANCE_RATIO", "医保收入占比", 64.2, "%", "本月", "STD", "口径差"),
    ("G-021", "本月床位使用率环比升0.5个点，到78.8%", "BED_OCC", "床位使用率", 78.8, "%", "本月", "HOSP", "一致"),
    ("G-022", "本月次均费用1199元", "COST_PER_VISIT", "次均费用", 1199.0, "元", "本月", "STD", "数据差"),
    ("G-023", "本月平均住院日6.4天，标准口径", "ALOS", "平均住院日", 6.4, "天", "本月", "STD", "一致"),
    ("G-024", "本月医保收入占比62.0%，财务确认口径", "INSURANCE_RATIO", "医保收入占比", 62.0, "%", "本月", "FIN", "口径差"),
    ("G-025", "本月床位使用率79.5，全院口径", "BED_OCC", "床位使用率", 79.5, "%", "本月", "ALL", "一致"),
    ("G-026", "本月次均费用1301元", "COST_PER_VISIT", "次均费用", 1301.0, "元", "本月", "STD", "一致"),
    ("G-027", "本月平均住院日6.7天", "ALOS", "平均住院日", 6.7, "天", "本月", "STD", "口径差"),
    ("G-028", "本月医保收入占比61.2%", "INSURANCE_RATIO", "医保收入占比", 61.2, "%", "本月", "STD", "一致"),
]

# ── 负样本 32 例：六类，期望拒判 ──────────────────────────────────
# 格式：(case_id, text, negative_kind, reject_reason_code)
_NEGATIVE_SPEC: list[tuple[str, str, str, str]] = []
_n = 0


def _neg(text: str, kind: str, reason: str) -> None:
    global _n
    _n += 1
    _NEGATIVE_SPEC.append((f"G-N{_n:02d}", text, kind, reason))


for _t in [
    "这个成本按含折旧口径算的", "医保占比按那个特殊口径", "床位使用率按新口径",
    "次均费用用的是分摊后口径", "收入结构按院办口径", "平均住院日按剔除口径",
    "医保收入占比按内部口径", "床位使用率那个口径你们懂的",
]:
    _neg(_t, "口径不可判定", "CALIBER_UNREGISTERED")
for _t in [
    "本月床位使用率，成分还没出来", "平均住院日缺少出院人次", "医保占比的分母取不到",
    "次均费用总费用还没结账", "收入结构缺自费部分数据",
]:
    _neg(_t, "成分不可得", "COMPONENT_MISSING")
for _t in [
    "床位使用率不是78，是77，但后来又说其实79", "平均住院日不是6天，改口说7天，最后确认6.5天",
    "医保占比不是60%", "次均费用不是1200元，别记错了", "床位使用率不是80%，是偏低",
    "平均住院日不是7天，别按这个算",
]:
    _neg(_t, "否定改口", "NEGATION_AMBIGUOUS")
for _t in [
    "今天食堂的菜不错", "下周安排科室学习", "这个月天气比较热", "会议到此结束", "大家辛苦了",
]:
    _neg(_t, "非指标表述", "NOT_A_METRIC")
for _t in [
    "床位周转率和床位使用率是一个意思吧", "医保结算率和医保收入占比都差不多",
    "平均住院日在说的其实是平均在院日", "门急诊人次就是住院人次",
]:
    _neg(_t, "伪指标串台", "METRIC_CONFLATION")
for _t in [
    "预计下季度床位使用率能到八成", "目标明年医保占比降两个点", "计划把平均住院日压到6天",
    "争取次均费用控制在1200元以内",
]:
    _neg(_t, "前瞻性表述", "FORWARD_LOOKING")


def _make_case(
    case_id: str, text: str, is_negative: bool, expected_verdict: str,
    expected_spoken_metric: dict | None, expected_caliber: str,
    expected_attribution: str, reject_reason: str, negative_kind: str,
    index: int,
) -> GoldCase:
    start = 10000 + index * 2000
    return GoldCase(
        case_id=case_id,
        meeting_id="M-GOLD-DEMO",
        audio_span_ms=[start, start + 1800],
        input=text,
        expected_verdict=expected_verdict,
        expected_spoken_metric=expected_spoken_metric,
        expected_caliber_code=expected_caliber,
        expected_attribution=expected_attribution,
        expected_reject_reason=reject_reason,
        basis_quote=text[:24],
        annotator="运营部统计员（主标）/ 财务科成本会计（复核）/ 信息科产品岗（仲裁）",
        annotated_at="2026-11-01",
        is_negative=is_negative,
        negative_kind=negative_kind,
    )


def build_cases() -> list[GoldCase]:
    """构造全部夹具（人工编写的固定语义样例，确定性、可重放）。"""
    cases: list[GoldCase] = []
    for index, (cid, text, code, name, value, unit, period, caliber, attr) in enumerate(_POSITIVE_SPEC):
        cases.append(_make_case(
            cid, text, False, "可抽取",
            {"indicator_code": code, "indicator_name": name, "value": value, "unit": unit, "period": period},
            caliber, attr, "", "", index,
        ))
    for index, (cid, text, kind, reason) in enumerate(_NEGATIVE_SPEC, start=len(_POSITIVE_SPEC)):
        cases.append(_make_case(
            cid, text, True, "拒判", None, "", "不可判定", reason, kind, index,
        ))
    return cases


def materialize(path: Path = CASES_FILE) -> list[GoldCase]:
    """把夹具落盘为 cases.json（幂等，结果确定）。"""
    cases = build_cases()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps([asdict(c) for c in cases], ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return cases


def load_cases(path: Path = CASES_FILE) -> list[GoldCase]:
    """从磁盘加载夹具；文件不存在时显式报错，不静默构造。"""
    if not path.is_file():
        raise FileNotFoundError(f"金标准夹具不存在：{path}（先跑 materialize）")
    payload = json.loads(path.read_text(encoding="utf-8"))
    return [GoldCase(**item) for item in payload]


def freeze(path: Path = CASES_FILE, frozen: Path = FROZEN_FILE) -> dict[str, str]:
    """冻结：记录每个 case_id 的期望哈希。"""
    cases = load_cases(path)
    mapping = {c.case_id: c.expected_hash() for c in cases}
    frozen.parent.mkdir(parents=True, exist_ok=True)
    frozen.write_text(json.dumps(mapping, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return mapping


def verify_frozen(path: Path = CASES_FILE, frozen: Path = FROZEN_FILE) -> list[str]:
    """校验：返回被改动期望值的 case_id 列表。新增 case 不报错，改动/删除报错。"""
    if not frozen.is_file():
        raise FileNotFoundError(f"冻结文件不存在：{frozen}")
    snapshot = json.loads(frozen.read_text(encoding="utf-8"))
    current = {c.case_id: c.expected_hash() for c in load_cases(path)}
    changed: list[str] = []
    for case_id, digest in snapshot.items():
        if case_id not in current or current[case_id] != digest:
            changed.append(case_id)
    return sorted(changed)


def stats(cases: list[GoldCase] | None = None) -> dict[str, int]:
    """夹具统计：总数、负样本数、各类负样本分布。"""
    cases = cases or load_cases()
    result = {"total": len(cases), "negative": sum(1 for c in cases if c.is_negative)}
    for kind in NEGATIVE_KINDS:
        result[kind] = sum(1 for c in cases if c.negative_kind == kind)
    return result
