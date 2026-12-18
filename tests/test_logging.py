"""T51 验收：事件字段齐全、错误码可枚举、摘要数字与实际条数一致、脱敏生效。"""

from __future__ import annotations

import os

import pytest

from ops_metric_recalc.obs import (
    ERROR_CODES,
    LEVELS,
    STAGES,
    RunLogger,
    RunSummary,
    redact,
)


def test_levels_and_codes_enumerable() -> None:
    assert "INFO" in LEVELS and "ERROR" in LEVELS
    assert "AUTH_FAILED" in ERROR_CODES and "MODEL_DEGRADED" in ERROR_CODES
    assert set(STAGES) == {"转写中", "抽取中", "复算中", "写回中"}


def test_event_fields_complete(tmp_path) -> None:
    logger = RunLogger(tmp_path / "logs")
    event = logger.emit("ERROR", "抽取中", "AUTH_FAILED",
                        endpoint="https://ops/health", meeting_id="TEST-M",
                        item_id="TEST-I", duration_ms=42, message="401")
    line = event.to_line()
    for field in ("ts", "level", "stage", "code", "endpoint", "meeting_id",
                  "item_id", "duration_ms"):
        assert field in line
    assert (tmp_path / "logs" / "run.jsonl").is_file()


def test_unknown_code_rejected(tmp_path) -> None:
    logger = RunLogger(tmp_path / "logs")
    with pytest.raises(ValueError):
        logger.emit("INFO", "抽取中", "NOT_A_CODE")


def test_redact_credential_literal(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("OPS_API_TOKEN", "supersecret-token-xyz")
    assert "supersecret-token-xyz" not in redact("Bearer supersecret-token-xyz 调用失败")
    assert "<redacted>" in redact("Bearer supersecret-token-xyz")


def test_redact_patient_identifier() -> None:
    assert "住院号123456" not in redact("/data/住院号123456/recording.wav")
    assert "<patient-id-redacted>" in redact("/data/住院号123456/recording.wav")


def test_log_does_not_leak_credential(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("MODEL_API_KEY", "leakme-key")
    logger = RunLogger(tmp_path / "logs")
    logger.emit("ERROR", "抽取中", "AUTH_FAILED", message="key=leakme-key 失败")
    text = (tmp_path / "logs" / "run.jsonl").read_text(encoding="utf-8")
    assert "leakme-key" not in text


def test_summary_numbers_match() -> None:
    summary = RunSummary(
        meeting_id="TEST-M",
        stage_duration_ms={"转写中": 100, "抽取中": 200, "复算中": 50, "写回中": 30},
        success_count=3, rejected_count=1, fetch_failed_count=0,
        unanchored_count=1, writeback_count=3,
    )
    payload = summary.as_event()
    assert payload["code"] == "RUN_SUMMARY"
    assert summary.total_ms == 380
    assert payload["success_count"] == 3 and payload["writeback_count"] == 3
