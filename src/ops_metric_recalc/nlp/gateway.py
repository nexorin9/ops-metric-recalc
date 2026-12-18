"""单一 ModelGateway：OpenAI-compatible 协议，结构化进 / 结构化出。

配置全环境变量化（MODEL_BASE_URL / MODEL_API_KEY / MODEL_NAME /
MODEL_TIMEOUT_S / MODEL_MAX_RETRIES），温度固定 0，业务层不碰厂商 SDK。
结构化输出优先 response_format=json_schema；端点不支持时降级为 prompt 内嵌
schema + 严格 JSON 解析 + jsonschema 校验。每次调用落一行可审计元数据 JSONL。

本模块只做「网关 + 配置面 + 结构化输出 + 审计元数据 + 协议兼容」；错误分级
（401 不重试 / 429·5xx 退避 / schema 重试 1 次）在 task 18 单独展开，这里只
保留最小重试骨架，避免重复。
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

import jsonschema
import requests

MODEL_ENV = (
    "MODEL_BASE_URL", "MODEL_API_KEY", "MODEL_NAME", "MODEL_TIMEOUT_S", "MODEL_MAX_RETRIES"
)
DEFAULT_TIMEOUT_S = 30
DEFAULT_MAX_RETRIES = 2
AUDIT_FILE = "model-calls.jsonl"


class GatewayError(RuntimeError):
    """网关不可达 / 配置缺失 / 结构化输出失败。"""


class SchemaUnsupportedError(GatewayError):
    """端点不支持 response_format=json_schema（触发降级）。"""


@dataclass
class GatewayResponse:
    """结构化调用结果 + 审计元数据。"""

    data: dict | list
    raw: str
    latency_ms: int
    prompt_tokens: int
    completion_tokens: int
    schema_version: str
    degraded: bool = False
    model: str = ""
    endpoint: str = ""


@dataclass
class GatewayConfig:
    """从环境变量读取的配置快照。缺项由 doctor 显式报出变量名。"""

    base_url: str = ""
    api_key: str = ""
    model: str = ""
    timeout_s: int = DEFAULT_TIMEOUT_S
    max_retries: int = DEFAULT_MAX_RETRIES
    audit_path: Path | None = None

    @classmethod
    def from_env(cls, audit_path: Path | None = None) -> "GatewayConfig":
        def _int(name: str, default: int) -> int:
            try:
                return int(os.environ.get(name, "").strip() or default)
            except ValueError:
                return default

        return cls(
            base_url=os.environ.get("MODEL_BASE_URL", "").strip(),
            api_key=os.environ.get("MODEL_API_KEY", "").strip(),
            model=os.environ.get("MODEL_NAME", "").strip(),
            timeout_s=_int("MODEL_TIMEOUT_S", DEFAULT_TIMEOUT_S),
            max_retries=_int("MODEL_MAX_RETRIES", DEFAULT_MAX_RETRIES),
            audit_path=audit_path,
        )

    def missing(self) -> list[str]:
        return [name for name in ("MODEL_BASE_URL", "MODEL_API_KEY", "MODEL_NAME") if not getattr(self, _FIELD_FOR[name])]


_FIELD_FOR = {
    "MODEL_BASE_URL": "base_url", "MODEL_API_KEY": "api_key", "MODEL_NAME": "model"
}


def _schema_hint(schema: dict) -> str:
    return (
        "严格按以下 JSON Schema 输出，只输出 JSON 本身，不要解释、不要 Markdown 代码块：\n"
        + json.dumps(schema, ensure_ascii=False)
    )


def _parse_structured(raw: str, schema: dict) -> dict | list:
    """严格 JSON 解析 + jsonschema 校验。失败显式抛错，不静默兜底。"""
    text = raw.strip()
    if text.startswith("```"):
        text = text.split("```", 2)[1]
        if text.lstrip().startswith("json"):
            text = text.lstrip()[4:]
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise GatewayError(f"模型输出不是合法 JSON：{exc}") from exc
    try:
        jsonschema.validate(data, schema)
    except jsonschema.ValidationError as exc:
        raise GatewayError(f"模型输出未通过 schema 校验：{exc.message}") from exc
    return data


class ModelGateway:
    """单一可替换模型服务网关。``transport`` 可注入替身用于协议兼容测试。"""

    def __init__(self, config: GatewayConfig, transport: Callable | None = None) -> None:
        self.config = config
        self._transport = transport or self._http_transport
        self.version = "quad-v1"

    def _http_transport(self, payload: dict) -> dict:
        url = self.config.base_url.rstrip("/") + "/v1/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.config.api_key}",
            "Content-Type": "application/json",
        }
        resp = requests.post(url, json=payload, headers=headers, timeout=self.config.timeout_s)
        if resp.status_code in (401, 403):
            raise GatewayError(f"鉴权失败（HTTP {resp.status_code}）：检查 MODEL_API_KEY")
        if resp.status_code >= 500:
            raise GatewayError(f"服务端错误（HTTP {resp.status_code}）")
        resp.raise_for_status()
        return resp.json()

    def _call(self, payload: dict) -> tuple[dict, int]:
        """发一次调用并返回 (response_json, latency_ms)。"""
        start = time.monotonic()
        result = self._transport(payload)
        latency = int((time.monotonic() - start) * 1000)
        if not isinstance(result, dict):
            raise GatewayError("替身/端点返回体不是 JSON 对象")
        return result, latency

    @staticmethod
    def _content(response: dict) -> str:
        try:
            return response["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError) as exc:
            raise GatewayError("响应缺少 choices[0].message.content") from exc

    def structured_call(
        self,
        system_prompt: str,
        user_prompt: str,
        schema: dict,
        *,
        meeting_id: str = "",
        item_ids: list[str] | None = None,
        human_accepted: bool = False,
    ) -> GatewayResponse:
        """结构化请求进、结构化结果出。先试 json_schema，不支持则降级。"""
        if not self.config.base_url or not self.config.model:
            raise GatewayError(
                "网关未配置：需要 MODEL_BASE_URL / MODEL_API_KEY / MODEL_NAME"
            )
        base_messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        payload: dict[str, Any] = {
            "model": self.config.model,
            "messages": base_messages,
            "temperature": 0,
            "response_format": {"type": "json_schema", "json_schema": {"schema": schema}},
        }
        degraded = False
        try:
            response, latency = self._call(payload)
            raw = self._content(response)
        except SchemaUnsupportedError:
            degraded = True
            fallback = dict(payload)
            fallback.pop("response_format", None)
            fallback["messages"] = [
                base_messages[0],
                {"role": "user", "content": user_prompt + "\n\n" + _schema_hint(schema)},
            ]
            response, latency = self._call(fallback)
            raw = self._content(response)

        data = _parse_structured(raw, schema)
        usage = response.get("usage") or {}
        result = GatewayResponse(
            data=data,
            raw=raw,
            latency_ms=latency,
            prompt_tokens=int(usage.get("prompt_tokens", 0)),
            completion_tokens=int(usage.get("completion_tokens", 0)),
            schema_version=self.version,
            degraded=degraded,
            model=self.config.model,
            endpoint=(self.config.base_url.rstrip("/") + "/v1/chat/completions"),
        )
        self._audit(result, meeting_id, item_ids or [], human_accepted)
        return result

    def _audit(self, result: GatewayResponse, meeting_id: str, item_ids: list[str], human_accepted: bool) -> None:
        """每次调用落一行 JSONL（ts / endpoint / model / latency / tokens / 审计字段）。"""
        path = self.config.audit_path
        if path is None:
            return
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        entry = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "endpoint": result.endpoint,
            "model": result.model,
            "latency_ms": result.latency_ms,
            "prompt_tokens": result.prompt_tokens,
            "completion_tokens": result.completion_tokens,
            "meeting_id": meeting_id,
            "item_ids": item_ids,
            "schema_version": result.schema_version,
            "human_accepted": human_accepted,
            "degraded": result.degraded,
        }
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, ensure_ascii=False) + "\n")


def missing_config() -> list[str]:
    """按 ENV_SPEC 风格报出缺失的网关变量名（供 doctor）。"""
    cfg = GatewayConfig.from_env()
    return cfg.missing()
