"""口径字典写回客户端：PUT 报文契约 + payload 白名单（R5）+ 端到端写回调用。

写回院内指标主数据（PUT {ops_base_url}/api/v1/indicators/{code}/caliber），
带 If-Match: {caliber_version} 与 Idempotency-Key 头。凭据从环境变量读
（OPS_BASE_URL / OPS_API_TOKEN），401/403 提示凭据变量名并停，不重试。

payload 白名单（R5）：仅允许写回口径口径字段；出现人员考核类字段即拒写并记审计。
412 冲突、幂等重放、前置四校验、回滚、督办拆到独立模块；这里做客户端与白名单。
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Callable

PAYLOAD_WHITELIST = frozenset({
    "indicator_code", "caliber_code", "caliber_version", "formula",
    "components", "components_resolved", "updated_by", "unit",
    "evidence_start_ms", "evidence_end_ms", "evidence_quote", "effective_period",
})
# 人员考核类字段（R5 禁止进入口径字典）
PERSONNEL_FIELDS = frozenset({
    "performance", "kpi", "score", "employee_rating", "考核", "绩效", "评分",
})


class WritebackError(RuntimeError):
    """写回失败：凭据缺失 / 401 / 5xx / 白名单拒绝。"""


@dataclass
class WritebackRequest:
    indicator_code: str
    payload: dict
    if_match_version: int
    idempotency_key: str
    meeting_id: str = ""


@dataclass
class WritebackResponse:
    status: int
    receipt: str = ""
    server_version: int = 0
    body: dict = field(default_factory=dict)


def validate_payload(payload: dict) -> list[str]:
    """payload 白名单校验：返回违规字段列表（空=通过）。"""
    violations: list[str] = []
    for key in payload:
        if key in PERSONNEL_FIELDS:
            violations.append(f"人员考核字段禁止写回：{key}（R5）")
        elif key not in PAYLOAD_WHITELIST:
            violations.append(f"不在白名单的字段：{key}")
    return violations


class WritebackClient:
    """写回客户端。``transport`` 可注入协议替身用于测试。"""

    def __init__(self, transport: Callable | None = None) -> None:
        self._transport = transport or self._http

    def _http(self, url: str, payload: dict, headers: dict) -> WritebackResponse:
        import requests
        token = os.environ.get("OPS_API_TOKEN", "").strip()
        resp = requests.put(
            url, json=payload, headers={**headers, "Authorization": f"Bearer {token}"},
            timeout=30,
        )
        body = {}
        try:
            body = resp.json()
        except ValueError:
            body = {}
        return WritebackResponse(
            status=resp.status_code,
            receipt=str(body.get("receipt", "")),
            server_version=int(body.get("caliber_version", 0)),
            body=body,
        )

    def writeback(self, request: WritebackRequest, *, base_url: str = "") -> WritebackResponse:
        """发一次写回。校验白名单；凭据从环境变量读。"""
        violations = validate_payload(request.payload)
        if violations:
            raise WritebackError("；".join(violations))  # 白名单拒绝，零网络调用
        base = base_url or os.environ.get("OPS_BASE_URL", "").strip()
        if not base:
            raise WritebackError("OPS_BASE_URL 未配置：检查环境变量")
        token = os.environ.get("OPS_API_TOKEN", "").strip()
        if not token:
            raise WritebackError("OPS_API_TOKEN 未配置：检查环境变量")
        url = f"{base.rstrip('/')}/api/v1/indicators/{request.indicator_code}/caliber"
        headers = {
            "If-Match": str(request.if_match_version),
            "Idempotency-Key": request.idempotency_key,
            "Content-Type": "application/json",
        }
        response = self._transport(url, request.payload, headers)
        if response.status in (401, 403):
            raise WritebackError(f"鉴权失败（HTTP {response.status}）：检查 OPS_API_TOKEN（不重试）")
        return response
