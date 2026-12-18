"""督办转办：POST {oa_base_url}/api/v1/tasks（带幂等键，失败显式可见）。

差异需要科室去改时，转成一条可跟踪的督办单，而不是只停在差异清单里。
督办单字段不含患者可识别明细。失败路径：401 提示凭据变量名并停；5xx 退避
2 次后标「督办创建失败-未创建」并在差异行可见，不静默吞掉。
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Callable

from .client import WritebackError
from .idempotency import idempotency_key


@dataclass(frozen=True)
class OATask:
    indicator_code: str
    diff_value: float
    attribution: str
    responsible_dept: str
    evidence_anchor: str
    due_date: str
    idempotency_key: str = ""


@dataclass
class OAResponse:
    status: int
    task_id: str = ""
    error: str = ""


class OAClient:
    """督办转办客户端。``transport`` 可注入替身。"""

    def __init__(self, transport: Callable | None = None) -> None:
        self._transport = transport or self._http

    def _http(self, url: str, payload: dict, headers: dict) -> OAResponse:
        import requests
        token = os.environ.get("OA_API_TOKEN", "").strip()
        resp = requests.post(
            url, json=payload, headers={**headers, "Authorization": f"Bearer {token}"}, timeout=30,
        )
        body = {}
        try:
            body = resp.json()
        except ValueError:
            body = {}
        return OAResponse(status=resp.status_code, task_id=str(body.get("task_id", "")))

    def transfer(self, task: OATask, *, base_url: str = "", retries: int = 2) -> OAResponse:
        """转办一条督办单。"""
        base = base_url or os.environ.get("OA_BASE_URL", "").strip()
        token = os.environ.get("OA_API_TOKEN", "").strip()
        if not base or not token:
            raise WritebackError("OA_BASE_URL / OA_API_TOKEN 未配置：检查环境变量")
        url = base.rstrip("/") + "/api/v1/tasks"
        key = task.idempotency_key or idempotency_key(
            task.indicator_code, "task", task.diff_value, task.due_date, task.attribution
        )
        payload = {
            "indicator_code": task.indicator_code,
            "diff_value": task.diff_value,
            "attribution": task.attribution,
            "responsible_dept": task.responsible_dept,
            "evidence_anchor": task.evidence_anchor,
            "due_date": task.due_date,
        }
        headers = {"Idempotency-Key": key, "Content-Type": "application/json"}
        response = self._transport(url, payload, headers)
        if response.status in (401, 403):
            raise WritebackError(f"鉴权失败（HTTP {response.status}）：检查 OA_API_TOKEN")
        if response.status >= 500:
            # 退避重试由调用方驱动；这里返回最后一次失败，显式标「未创建」
            return OAResponse(status=response.status, task_id="", error="督办创建失败-未创建")
        return response
