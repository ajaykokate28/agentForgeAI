from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from app.config import Settings
from app.database.models import Payment
from app.main import app
from tests.auth_support import create_test_token

client = TestClient(
    app,
    headers={"Authorization": f"Bearer {create_test_token()}"},
)
approver_headers = {
    "Authorization": f"Bearer {create_test_token(role='refund_approver', customer_id=None)}"
}
unauthenticated_client = TestClient(app)


def test_home():
    response = client.get("/")

    assert response.status_code == 200
    assert response.json() == {
        "application": "AgentForge AI",
        "message": "Welcome to the AgentForge AI API",
        "status": "running",
    }


def test_health():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "healthy"}


def test_receive_customer_message(monkeypatch):
    async def fake_classify_intent(message: str) -> str:
        assert message == "Where is my order?"
        return "order_details"

    monkeypatch.setattr(
        "app.graph.nodes.classify_intent_with_llm",
        fake_classify_intent,
    )
    response = client.post(
        "/api/v1/support/messages",
        json={
            "message": "Where is my order?",
            "order_id": "ORD-1001",
        },
    )

    assert response.status_code == 200
    assert response.json() == {
        "customer_id": 101,
        "status": "success",
        "message": "Your Laptop order is currently shipped.",
    }


def test_receive_customer_message_requests_order_id_when_missing(monkeypatch):
    async def fake_classify_intent(message: str) -> str:
        return "order_details"

    monkeypatch.setattr(
        "app.graph.nodes.classify_intent_with_llm",
        fake_classify_intent,
    )
    response = client.post(
        "/api/v1/support/messages",
        json={"message": "Where is my order?"},
    )

    assert response.status_code == 200
    assert response.json()["message"] == (
        "Please provide your order ID so I can check its status."
    )


def test_receive_customer_message_answers_policy_with_sources(monkeypatch):
    async def fake_classify_intent(message: str) -> str:
        return "policy_query"

    async def fake_retrieve_policy_passages(question: str) -> list[dict]:
        return [
            {
                "source": "refunds.md",
                "chunk_index": 0,
                "content": "Refund requests may be made within 30 days after delivery.",
                "similarity": 0.9,
            }
        ]

    async def fake_generate_policy_answer(
        question: str,
        passages: list[dict],
    ) -> str:
        return "You may request a refund within 30 days after delivery [refunds.md]."

    monkeypatch.setattr(
        "app.graph.nodes.classify_intent_with_llm",
        fake_classify_intent,
    )
    monkeypatch.setattr(
        "app.graph.nodes.retrieve_policy_passages",
        fake_retrieve_policy_passages,
    )
    monkeypatch.setattr(
        "app.graph.nodes.generate_policy_answer",
        fake_generate_policy_answer,
    )
    response = client.post(
        "/api/v1/support/messages",
        json={"message": "What is the refund policy?"},
    )

    assert response.status_code == 200
    assert "[refunds.md]" in response.json()["message"]
    assert "30 days" in response.json()["message"]


def test_refund_request_pauses_and_approved_request_resumes(monkeypatch):
    async def fake_classify_intent(message: str) -> str:
        return "refund_eligibility"

    monkeypatch.setattr(
        "app.graph.nodes.classify_intent_with_llm",
        fake_classify_intent,
    )
    started = client.post(
        "/api/v1/support/messages",
        json={
            "message": "Please check this refund request.",
            "order_id": "ORD-1003",
        },
    )

    assert started.status_code == 200
    assert started.json()["status"] == "approval_required"
    thread_id = started.json()["thread_id"]

    resumed = client.post(
        f"/api/v1/support/refunds/{thread_id}/approval",
        json={"approved": True},
        headers=approver_headers,
    )

    assert resumed.status_code == 200
    assert resumed.json()["status"] == "approved"
    assert "no payment has been issued" in resumed.json()["message"].lower()


def test_unauthorized_refund_approval_does_not_resume_workflow(monkeypatch):
    async def fake_classify_intent(message: str) -> str:
        return "refund_eligibility"

    monkeypatch.setattr(
        "app.graph.nodes.classify_intent_with_llm",
        fake_classify_intent,
    )
    started = client.post(
        "/api/v1/support/messages",
        json={
            "message": "Please check this refund request.",
            "order_id": "ORD-1003",
        },
    )
    thread_id = started.json()["thread_id"]

    unauthorized = client.post(
        f"/api/v1/support/refunds/{thread_id}/approval",
        json={"approved": True},
        headers={"Authorization": f"Bearer {create_test_token()}"},
    )
    assert unauthorized.status_code == 403

    rejected = client.post(
        f"/api/v1/support/refunds/{thread_id}/approval",
        json={"approved": False},
        headers=approver_headers,
    )

    assert rejected.status_code == 200
    assert rejected.json()["status"] == "rejected"
    assert "no refund action was taken" in rejected.json()["message"].lower()


def test_refund_eligibility_is_rechecked_after_approval_pause(
    monkeypatch,
    isolated_business_database,
):
    async def fake_classify_intent(message: str) -> str:
        return "refund_eligibility"

    monkeypatch.setattr(
        "app.graph.nodes.classify_intent_with_llm",
        fake_classify_intent,
    )
    started = client.post(
        "/api/v1/support/messages",
        json={
            "message": "Please check this refund request.",
            "order_id": "ORD-1003",
        },
    )
    thread_id = started.json()["thread_id"]
    with isolated_business_database.begin() as session:
        payment = session.get(Payment, "PAY-2003")
        payment.status = "Reversed"

    resumed = client.post(
        f"/api/v1/support/refunds/{thread_id}/approval",
        json={"approved": True},
        headers=approver_headers,
    )

    assert resumed.status_code == 200
    assert resumed.json()["status"] == "ineligible"
    assert "no longer eligible" in resumed.json()["message"].lower()


def test_refund_approval_requires_approver_role():
    response = client.post(
        "/api/v1/support/refunds/00000000-0000-0000-0000-000000000001/approval",
        json={"approved": True},
    )

    assert response.status_code == 403


def test_receive_customer_message_reports_database_unavailable(monkeypatch):
    async def fake_classify_intent(message: str) -> str:
        return "order_details"

    def fail_session_factory():
        raise SQLAlchemyError("database connection details")

    monkeypatch.setattr(
        "app.graph.nodes.classify_intent_with_llm",
        fake_classify_intent,
    )
    monkeypatch.setattr(
        "app.tools.customer_tools.get_session_factory",
        fail_session_factory,
    )
    response = client.post(
        "/api/v1/support/messages",
        json={
            "message": "Where is my order?",
            "order_id": "ORD-1001",
        },
    )

    assert response.status_code == 503
    assert response.json()["detail"] == "Business data store is unavailable."


def test_receive_customer_message_rejects_extra_fields(monkeypatch):
    async def fake_classify_intent(message: str) -> str:
        return "general_query"

    async def fake_generate_support_reply(message: str) -> str:
        return "How can I help?"

    monkeypatch.setattr(
        "app.graph.nodes.classify_intent_with_llm",
        fake_classify_intent,
    )
    monkeypatch.setattr(
        "app.graph.nodes.generate_support_reply",
        fake_generate_support_reply,
    )
    response = client.post(
        "/api/v1/support/messages",
        json={
            "message": "I need some help.",
            "extra_field": "not accepted",
        },
    )

    assert response.status_code == 422


def test_receive_customer_message_requires_message():
    response = client.post(
        "/api/v1/support/messages",
        json={},
    )

    assert response.status_code == 422


def test_customer_cannot_choose_another_customer_id():
    response = client.post(
        "/api/v1/support/messages",
        json={"customer_id": 102, "message": "Where is my order?"},
    )

    assert response.status_code == 422


def test_receive_customer_message_rejects_message_over_limit():
    response = client.post(
        "/api/v1/support/messages",
        json={"message": "x" * 5001},
    )

    assert response.status_code == 422


def test_receive_customer_message_rejects_invalid_json():
    response = client.post(
        "/api/v1/support/messages",
        content="Invalid JSON",
        headers={"content-type": "application/json"},
    )

    assert response.status_code == 422


def test_receive_customer_message_requires_valid_bearer_token():
    response = unauthenticated_client.post(
        "/api/v1/support/messages",
        json={"message": "Where is my order?", "order_id": "ORD-1001"},
    )

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_expired_bearer_token_is_rejected():
    from datetime import datetime, timedelta, timezone

    expired_token = create_test_token(
        expires_at=datetime.now(timezone.utc) - timedelta(minutes=1)
    )
    response = unauthenticated_client.post(
        "/api/v1/support/messages",
        json={"message": "Where is my order?", "order_id": "ORD-1001"},
        headers={"Authorization": f"Bearer {expired_token}"},
    )

    assert response.status_code == 401


def test_customer_cannot_approve_refund():
    response = client.post(
        "/api/v1/support/refunds/00000000-0000-0000-0000-000000000001/approval",
        json={"approved": True},
    )

    assert response.status_code == 403


def test_approver_cannot_read_customer_support_data():
    response = client.post(
        "/api/v1/support/messages",
        json={"message": "Where is my order?", "order_id": "ORD-1001"},
        headers=approver_headers,
    )

    assert response.status_code == 403


def test_authentication_fails_closed_when_not_configured(monkeypatch):
    monkeypatch.setattr(Settings, "AUTH_JWT_PUBLIC_KEY", "")
    response = unauthenticated_client.post(
        "/api/v1/support/messages",
        json={"message": "Where is my order?", "order_id": "ORD-1001"},
    )

    assert response.status_code == 503


def test_health_response_includes_request_id_and_structured_log(caplog):
    import logging

    with caplog.at_level(logging.INFO, logger="agentforge.http"):
        response = client.get("/health")

    assert response.status_code == 200
    assert len(response.headers["X-Request-ID"]) == 36
    assert "http_request_completed" in caplog.text


def test_liveness_and_readiness_endpoints():
    live = client.get("/health/live")
    ready = client.get("/health/ready")

    assert live.status_code == 200
    assert live.json() == {"status": "alive"}
    assert ready.status_code == 200
    assert ready.json() == {"status": "ready"}
