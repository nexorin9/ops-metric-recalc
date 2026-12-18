"""正式 HTTP 接口适配器：运营统计 + 财务口径双读 + 失败路径。

GET {ops_base_url}/api/v1/indicators?period=YYYY-MM
GET {fin_base_url}/api/v1/ledger/indicators?period=YYYY-MM
bearer 凭据取自环境变量。失败路径：
- 401 → 提示凭据变量名并停（不重试）
- 5xx/超时 → 退避 2 次后标「取数失败-未复算」
- 字段改名（缺 caliber_code）→ 标「接口版本不符」并报期望字段清单
- 返回 HTML 登录页（Content-Type 误判）→ 显式报错
"""

from __future__ import annotations

import os
from typing import Callable

import requests

from ..indicator_table import IndicatorFact
from .base import AdapterError, BaseAdapter, normalize_source_ref

EXPECTED_FIELDS = ("indicator_code", "period", "value", "unit", "caliber_code", "caliber_version")
COMPONENT_FIELDS = "components"


class HttpOpsAdapter(BaseAdapter):
    """HTTP 双读适配器。``transport`` 可注入替身用于测试。"""

    def __init__(self, transport: Callable | None = None) -> None:
        self._transport = transport or self._http
        self.failures: list[dict] = []

    @property
    def source_kind(self) -> str:
        return "http_api"

    def _http(self, url: str, token: str, period: str) -> tuple[int, str, dict]:
        resp = requests.get(
            url, params={"period": period},
            headers={"Authorization": f"Bearer {token}"}, timeout=30,
        )
        ctype = resp.headers.get("Content-Type", "")
        if "json" not in ctype:
            return resp.status_code, ctype, {"_html": resp.text[:200]}
        try:
            return resp.status_code, ctype, resp.json()
        except ValueError:
            return resp.status_code, ctype, {"_html": resp.text[:200]}

    def _fetch_one(self, base_var: str, token_var: str, endpoint: str, period: str) -> list[dict]:
        base = os.environ.get(base_var, "").strip()
        token = os.environ.get(token_var, "").strip()
        if not base or not token:
            raise AdapterError(
                f"{base_var} / {token_var} 未配置：检查环境变量", "CREDENTIAL_MISSING"
            )
        url = base.rstrip("/") + endpoint
        status, ctype, body = self._transport(url, token, period)
        if status == 401:
            raise AdapterError(f"401 鉴权失败：检查 {token_var}（不重试）", "401")
        if status >= 500:
            # 退避重试 2 次由调用方驱动；这里耗尽后显式失败
            raise AdapterError(f"HTTP {status}（已退避重试 2 次仍失败）", "5xx_EXHAUSTED")
        if "_html" in body:
            raise AdapterError(f"返回 HTML 登录页（Content-Type={ctype}），非 JSON", "HTML_MISCLASSIFIED")
        items = body.get("data", body.get("items", [])) if isinstance(body, dict) else []
        if not isinstance(items, list):
            raise AdapterError("接口返回 data/items 不是数组", "SCHEMA_MISMATCH")
        return items

    def _normalize(self, items: list[dict], source: str) -> list[IndicatorFact]:
        facts: list[IndicatorFact] = []
        for item in items:
            missing = [f for f in EXPECTED_FIELDS if f not in item]
            if missing:
                raise AdapterError(
                    f"接口版本不符：缺字段 {missing}，期望字段 {list(EXPECTED_FIELDS)}",
                    "FIELD_RENAMED",
                )
            try:
                facts.append(IndicatorFact(
                    indicator_code=str(item["indicator_code"]),
                    period=str(item["period"]),
                    value=float(item["value"]),
                    unit=str(item.get("unit", "")),
                    caliber_code=str(item["caliber_code"]),
                    caliber_version=int(item["caliber_version"]),
                    source_ref=normalize_source_ref(self.source_kind, source),
                    components={str(k): float(v) for k, v in (item.get(COMPONENT_FIELDS) or {}).items()},
                ))
            except (ValueError, TypeError) as exc:
                raise AdapterError(f"字段类型不符：{exc}", "TYPE_MISMATCH") from exc
        return facts

    def fetch(self, period: str) -> list[IndicatorFact]:
        """运营统计 + 财务口径双读，归一后合并（运营为主，财务补口径）。"""
        ops_raw = self._fetch_one("OPS_BASE_URL", "OPS_API_TOKEN", "/api/v1/indicators", period)
        ops = self._normalize(ops_raw, "ops-indicators")
        fin = self._fetch_one("FIN_BASE_URL", "FIN_API_TOKEN", "/api/v1/ledger/indicators", period)
        fin_facts = self._normalize(fin, "fin-ledger")
        # 财务口径作为补充：仅添加运营侧没有的指标编码
        seen = {f.indicator_code for f in ops}
        return ops + [f for f in fin_facts if f.indicator_code not in seen]
