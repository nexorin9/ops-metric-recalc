"""模型调用错误语义分级：不同错误走不同处置，任何失败都不静默改数据。

- 401/403：不重试、立即停批次、报凭据变量名 → extraction_failed
- 429/5xx/超时：退避重试 2 次（0.8s / 2.4s），429 读 Retry-After
- schema 校验失败：附校验错误重试 1 次，仍失败则批次失败、不写回
- 单条目字段越界：只丢该条目并计入失败计数，其余条目照常产出

本模块是**策略层**：输入异常分类，输出处置决定；实际重试由网关执行。
这样测试可断言「重试次数 / 是否发第二次调用 / 批次状态」而不依赖网络。
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class ErrorClass(str, Enum):
    AUTH = "鉴权失败"
    RATE_LIMIT = "限流"
    SERVER = "服务端错误"
    TIMEOUT = "超时"
    CONNECTION = "连接失败"
    SCHEMA = "结构校验失败"
    ITEM_BOUNDARY = "单条目越界"


class Disposition(str, Enum):
    STOP_NO_RETRY = "停批次-不重试"
    RETRY_BACKOFF = "退避重试"
    RETRY_ONCE = "重试一次"
    DROP_ITEM = "只丢条目"
    FAIL_BATCH = "批次失败"


@dataclass(frozen=True)
class ErrorDecision:
    error_class: ErrorClass
    disposition: Disposition
    retries: int
    batch_status: str
    credential_hint: str = ""
    note: str = ""


# 策略表：错误类别 → 处置决策（唯一事实来源）
POLICY: dict[ErrorClass, ErrorDecision] = {
    ErrorClass.AUTH: ErrorDecision(
        ErrorClass.AUTH, Disposition.STOP_NO_RETRY, 0, "extraction_failed",
        credential_hint="MODEL_BASE_URL / MODEL_API_KEY", note="401/403 不重试",
    ),
    ErrorClass.RATE_LIMIT: ErrorDecision(
        ErrorClass.RATE_LIMIT, Disposition.RETRY_BACKOFF, 2, "extraction_failed",
        note="429 读 Retry-After 后退避",
    ),
    ErrorClass.SERVER: ErrorDecision(
        ErrorClass.SERVER, Disposition.RETRY_BACKOFF, 2, "extraction_failed",
        note="5xx 退避 0.8s / 2.4s",
    ),
    ErrorClass.TIMEOUT: ErrorDecision(
        ErrorClass.TIMEOUT, Disposition.RETRY_BACKOFF, 2, "extraction_failed",
        note="读超时退避重试",
    ),
    ErrorClass.CONNECTION: ErrorDecision(
        ErrorClass.CONNECTION, Disposition.RETRY_BACKOFF, 2, "extraction_failed",
        note="连接失败退避重试",
    ),
    ErrorClass.SCHEMA: ErrorDecision(
        ErrorClass.SCHEMA, Disposition.RETRY_ONCE, 1, "extraction_failed",
        note="附校验错误重试 1 次",
    ),
    ErrorClass.ITEM_BOUNDARY: ErrorDecision(
        ErrorClass.ITEM_BOUNDARY, Disposition.DROP_ITEM, 0, "ok",
        note="只丢该条目，计入失败计数，不中断批次",
    ),
}


def classify(status_code: int | None = None, kind: str = "") -> ErrorClass:
    """按 HTTP 状态码或语义关键词分类错误。"""
    if kind == "schema":
        return ErrorClass.SCHEMA
    if kind == "item_boundary":
        return ErrorClass.ITEM_BOUNDARY
    if kind == "timeout":
        return ErrorClass.TIMEOUT
    if kind == "connection":
        return ErrorClass.CONNECTION
    if status_code in (401, 403):
        return ErrorClass.AUTH
    if status_code == 429:
        return ErrorClass.RATE_LIMIT
    if status_code is not None and status_code >= 500:
        return ErrorClass.SERVER
    return ErrorClass.CONNECTION


def decide(error_class: ErrorClass) -> ErrorDecision:
    """取错误处置决定（查表，不猜）。"""
    return POLICY[error_class]


BACKOFF_SECONDS = (0.8, 2.4)
