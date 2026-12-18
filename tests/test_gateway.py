"""T6 · ModelGateway：配置面、结构化输出、协议兼容、审计元数据。"""

import json
from pathlib import Path

import pytest

from ops_metric_recalc.nlp.gateway import (
    GatewayConfig, GatewayError, ModelGateway, SchemaUnsupportedError, missing_config,
)

SCHEMA = {
    "type": "object",
    "required": ["items"],
    "properties": {"items": {"type": "array"}},
    "additionalProperties": False,
}


def _cfg(audit: Path | None = None) -> GatewayConfig:
    return GatewayConfig(
        base_url="https://model.hospital.local", api_key="k", model="qwen", audit_path=audit
    )


def _ok_response(content: str) -> dict:
    return {
        "choices": [{"message": {"content": content}}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5},
    }


def test_json_schema_success_path() -> None:
    seen = {}

    def transport(payload):
        seen.update(payload)
        return _ok_response('{"items": [{"x": 1}]}')

    gw = ModelGateway(_cfg(), transport=transport)
    result = gw.structured_call("sys", "user", SCHEMA, meeting_id="M1")
    assert result.data == {"items": [{"x": 1}]}
    assert result.degraded is False
    assert result.prompt_tokens == 10 and result.completion_tokens == 5
    assert seen["temperature"] == 0
    assert seen["response_format"]["type"] == "json_schema"
    assert seen["model"] == "qwen"


def test_schema_unsupported_degrades_and_still_valid() -> None:
    calls = []

    def transport(payload):
        calls.append(payload)
        if "response_format" in payload:
            raise SchemaUnsupportedError("不支持 json_schema")
        return _ok_response('```json\n{"items": []}\n```')

    gw = ModelGateway(_cfg(), transport=transport)
    result = gw.structured_call("sys", "user", SCHEMA)
    assert result.data == {"items": []}
    assert result.degraded is True
    assert len(calls) == 2
    assert "response_format" not in calls[1]
    assert "JSON Schema" in calls[1]["messages"][1]["content"]


def test_invalid_json_raises() -> None:
    gw = ModelGateway(_cfg(), transport=lambda p: _ok_response("not json"))
    with pytest.raises(GatewayError, match="不是合法 JSON"):
        gw.structured_call("sys", "user", SCHEMA)


def test_schema_validation_failure_raises() -> None:
    bad_schema = {"type": "object", "required": ["items"], "properties": {"items": {"type": "array"}}}
    gw = ModelGateway(_cfg(), transport=lambda p: _ok_response('{"items": "not-array"}'))
    with pytest.raises(GatewayError, match="schema 校验"):
        gw.structured_call("sys", "user", bad_schema)


def test_audit_metadata_written(tmp_path: Path) -> None:
    audit = tmp_path / "model-calls.jsonl"
    gw = ModelGateway(_cfg(audit), transport=lambda p: _ok_response('{"items": []}'))
    gw.structured_call("sys", "user", SCHEMA, meeting_id="M1", item_ids=["a", "b"], human_accepted=True)
    lines = [json.loads(x) for x in audit.read_text(encoding="utf-8").splitlines() if x.strip()]
    assert len(lines) == 1
    entry = lines[0]
    for key in ("ts", "endpoint", "model", "latency_ms", "prompt_tokens", "completion_tokens",
                "meeting_id", "item_ids", "schema_version", "human_accepted"):
        assert key in entry
    assert entry["item_ids"] == ["a", "b"] and entry["human_accepted"] is True


def test_missing_config_raises_and_reports_names(monkeypatch) -> None:
    for name in ("MODEL_BASE_URL", "MODEL_API_KEY", "MODEL_NAME"):
        monkeypatch.delenv(name, raising=False)
    gw = ModelGateway(GatewayConfig.from_env())
    with pytest.raises(GatewayError, match="MODEL_BASE_URL"):
        gw.structured_call("s", "u", SCHEMA)
    assert set(missing_config()) == {"MODEL_BASE_URL", "MODEL_API_KEY", "MODEL_NAME"}
