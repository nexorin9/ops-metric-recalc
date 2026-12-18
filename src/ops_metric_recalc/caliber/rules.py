"""R1–R7 可执行规则表：每条规则带依据（文件 + 文号 + 条款）与判定算子。

规则不是散文：每条规则落成 ``Rule`` 数据结构 + 一个可调用的判定算子，
测试直接驱动算子，依据原文锚定到 domain 语料。R7 数值容差无官方依据，
显式标 ``经验推断`` 并进待确认清单，不混进硬规则。

判不了的口径（缺公式 / 跨期无量化 / 前瞻性表述）在 ``UNDECIDABLE_CASES``
里单列，不伪装成可判定。
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Decidability(str, Enum):
    """规则可判定性。"""

    DETERMINISTIC = "可判定"
    MODEL_ASSISTED = "需模型辅助"
    EXPERIENCE = "经验推断"


@dataclass(frozen=True)
class Rule:
    """一条可执行规则。"""

    code: str
    title: str
    basis_file: str
    basis_doc: str
    basis_clause: str
    operator: str
    decidability: Decidability
    note: str = ""


# 依据锚定到 spec.md §6 已检索的 domain 语料（文号与条款见 basis_* 字段）
RULES: tuple[Rule, ...] = (
    Rule(
        "R1",
        "指标数值必须落到明确口径的权威记录",
        "domain/dictionaries/医保结算清单字段规范.md",
        "《医疗保障基金结算清单填写规范》医保办发〔2021〕34 号修订版",
        "§1 数据指标分区·医疗收费信息",
        "(indicator_code, caliber_code, period) 精确匹配权威记录；未命中拒算",
        Decidability.DETERMINISTIC,
    ),
    Rule(
        "R2",
        "口径调整必须落在成分与幅度上、可复算",
        "domain/corpus/grouper/case_payment_mgmt_2025",
        "《医疗保障按病种付费管理暂行办法》2025 年印发",
        "第四条",
        "写回 payload 必含 formula/components/components_resolved；缺任一拒写",
        Decidability.DETERMINISTIC,
    ),
    Rule(
        "R3",
        "差异条目须写明数据来源并经人工确认方可进台账",
        "domain/corpus/regulation/hosp_fixed_mgmt_no2",
        "国家医疗保障局令第 2 号",
        "第二十一条",
        "必备字段齐全性校验；缺一不允许写回/转办",
        Decidability.DETERMINISTIC,
    ),
    Rule(
        "R4",
        "对外公开的收入支出结余数据口径一致且可复算",
        "domain/corpus/regulation/regulation_735",
        "《医疗保障基金使用监督管理条例》国务院令第 735 号",
        "第十条",
        "标记已统一口径前必须跑通一次复算",
        Decidability.DETERMINISTIC,
    ),
    Rule(
        "R5",
        "口径写回不得引入对医务人员个人的考核/绩效字段",
        "domain/corpus/grouper/drg_dip_20_notice",
        "医保办发〔2024〕DRG/DIP 2.0 版分组方案通知",
        "分组方案总则",
        "payload 白名单：出现人员考核类字段即拒写并记审计",
        Decidability.DETERMINISTIC,
    ),
    Rule(
        "R6",
        "指标真值只允许来自权威系统接口/视图/正式导出",
        "domain/corpus/regulation/hosp_fixed_mgmt_no2",
        "国家医疗保障局令第 2 号",
        "第二十五条",
        "取数来源白名单；人工填数该真值无效、差异判定拒算",
        Decidability.DETERMINISTIC,
    ),
    Rule(
        "R7",
        "数值比对容差",
        "无官方依据",
        "经验推断",
        "—",
        "tol = max(相对 0.5%, 绝对 0.01)，由运营部按指标类型确认",
        Decidability.EXPERIENCE,
        "进待确认清单，不得混进硬规则",
    ),
)

# 需模型辅助判定（规则与检索无法覆盖）的语义类，不作为硬规则
MODEL_ASSISTED_TASKS: tuple[str, ...] = (
    "同音多义消歧（使用率/周转率/使用人数）",
    "期间修饰叠加（同比/上半年/截至八月）",
    "否定与改口（不是 78 是 77）",
    "口径限定语映射到确定 caliber_code",
    "这句话根本不是指标的拒判",
)

UNDECIDABLE_CASES: tuple[str, ...] = (
    "会上说的「成本」含不含分摊/折旧——口径未登记且无公式",
    "这个月比上个季度好——跨期且无量化口径",
    "预计下季度能到八成——前瞻性表述非当期事实",
)


def rule_by_code(code: str) -> Rule:
    """按规则编码取规则；未登记显式报错。"""
    for rule in RULES:
        if rule.code == code:
            return rule
    raise KeyError(f"未登记规则：{code}")


def experience_rules() -> list[Rule]:
    """进待确认清单的经验推断规则。"""
    return [rule for rule in RULES if rule.decidability is Decidability.EXPERIENCE]


def has_basis(rule: Rule) -> bool:
    """规则是否有官方依据（经验推断无依据，返回 False）。"""
    return rule.decidability is not Decidability.EXPERIENCE and bool(rule.basis_doc)
