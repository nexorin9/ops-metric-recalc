"""四元组 JSON schema：指标 / 数值 / 期间 / 口径 + 证据锚点。

``evidence_quote`` 必须是原话子串、``evidence_start_ms`` 必须落在片段时间窗内——
越界即拒收该条目（在 semantic.py 落地），schema 只定义结构与类型。
"""

from __future__ import annotations

QUAD_SCHEMA: dict = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "MetricQuad",
    "type": "object",
    "required": [
        "items",
    ],
    "properties": {
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "required": [
                    "indicator_code", "value", "unit", "period",
                    "evidence_quote", "evidence_start_ms", "evidence_end_ms", "confidence",
                ],
                "properties": {
                    "indicator_code": {"type": "string", "minLength": 1},
                    "value": {"type": "number"},
                    "unit": {"type": "string"},
                    "period": {"type": "string", "minLength": 1},
                    "caliber_code": {"type": "string"},
                    "evidence_quote": {"type": "string", "minLength": 1},
                    "evidence_start_ms": {"type": "integer", "minimum": 0},
                    "evidence_end_ms": {"type": "integer", "minimum": 0},
                    "speaker": {"type": "string"},
                    "confidence": {"type": "number", "minimum": 0, "maximum": 1},
                    "reason_code": {"type": "string"},
                },
                "additionalProperties": False,
            },
        }
    },
    "additionalProperties": False,
}

SYSTEM_PROMPT = (
    "你是医院经营分析会的指标抽取助手。只做文书层面的结构化抽取：把录音转写片段里"
    "口播的指标抽成四元组（指标编码、数值、单位、期间、口径、原话锚点）。"
    "不输出诊断或治疗建议，不评价任何个人。不确定或相互矛盾时给出 reason_code 而不是猜测。"
    "evidence_quote 必须逐字来自原话，evidence_start_ms/end_ms 必须落在该片段时间窗内。"
)
