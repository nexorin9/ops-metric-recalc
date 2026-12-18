"""T18 · 错误语义分级。"""

from ops_metric_recalc.nlp.error_policy import (
    BACKOFF_SECONDS, Disposition, ErrorClass, classify, decide,
)


def test_auth_no_retry() -> None:
    d = decide(classify(401))
    assert d.error_class is ErrorClass.AUTH
    assert d.disposition is Disposition.STOP_NO_RETRY
    assert d.retries == 0
    assert "MODEL_API_KEY" in d.credential_hint


def test_429_5xx_timeout_backoff_twice() -> None:
    for code in (429, 500, 503):
        d = decide(classify(code))
        assert d.disposition is Disposition.RETRY_BACKOFF and d.retries == 2
    d = decide(classify(kind="timeout"))
    assert d.retries == 2


def test_schema_retry_once() -> None:
    d = decide(classify(kind="schema"))
    assert d.disposition is Disposition.RETRY_ONCE and d.retries == 1


def test_item_boundary_only_drops_item() -> None:
    d = decide(classify(kind="item_boundary"))
    assert d.disposition is Disposition.DROP_ITEM
    assert d.retries == 0 and d.batch_status == "ok"


def test_backoff_values_fixed() -> None:
    assert BACKOFF_SECONDS == (0.8, 2.4)
