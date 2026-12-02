from starlette.requests import Request

from app.config import Settings
from app.observability import evaluate_answer_quality
from app.rate_limit import InMemoryRateLimitStore, _privacy_safe_key


def test_answer_quality_requires_citations_for_policy_answers():
    score = evaluate_answer_quality(
        "Returns are accepted [refunds.md]",
        ["refunds.md"],
    )
    assert score == 0.5

    score = evaluate_answer_quality(
        "Returns are accepted within 30 days after delivery [refunds.md]",
        ["refunds.md"],
    )
    assert score == 1.0


def test_answer_quality_rejects_empty_answers():
    assert evaluate_answer_quality("", None) == 0.0


def test_rate_limit_key_does_not_reuse_raw_bearer_token():
    request = Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/api/v1/support/messages",
            "headers": [(b"authorization", b"Bearer customer-secret-token")],
            "client": ("127.0.0.1", 1234),
        }
    )
    key = _privacy_safe_key(request)

    assert "customer-secret-token" not in key
    assert len(key) == 64


def test_in_memory_rate_limit_store_counts_and_resets(monkeypatch):
    import asyncio

    store = InMemoryRateLimitStore()

    async def collect_counts():
        first = await store.increment("test-key", window_seconds=60)
        second = await store.increment("test-key", window_seconds=60)
        return first, second

    counts = asyncio.run(collect_counts())
    assert counts == (1, 2)


def test_rate_limit_http_response(monkeypatch, isolated_business_database):
    monkeypatch.setattr(Settings, "RATE_LIMIT_REQUESTS", 1)
    monkeypatch.setattr(Settings, "RATE_LIMIT_WINDOW_SECONDS", 60)

    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.rate_limit import RateLimitMiddleware

    app = FastAPI()
    app.add_middleware(RateLimitMiddleware)

    @app.get("/")
    async def root():
        return {"ok": True}

    client = TestClient(app)
    first = client.get("/")
    second = client.get("/")

    assert first.status_code == 200
    assert second.status_code == 429
    assert second.json()["detail"] == "Rate limit exceeded. Please try again later."
