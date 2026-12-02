import asyncio
import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from app.graph.workflow import build_support_graph

@pytest.fixture
def mock_intent_classifier(monkeypatch):

    async def fake_classifier(message: str) -> str:
        message = message.lower()

        if "policy" in message or "policies" in message:
            return "policy_query"

        if "refund" in message or "money back" in message:
            return "refund_eligibility"

        if "payment" in message:
            return "payment_status"

        if "order" in message or "track" in message:
            return "order_details"

        if "profile" in message or "customer" in message:
            return "customer_details"

        return "general_query"

    monkeypatch.setattr(
        "app.graph.nodes.classify_intent_with_llm",
        fake_classifier
    )

    async def fake_support_reply(message: str) -> str:
        return "How can I help you with customer support today?"

    monkeypatch.setattr(
        "app.graph.nodes.generate_support_reply",
        fake_support_reply,
    )

def create_initial_state(message: str, order_id: str | None = "ORD-1001"):
    return {
        "customer_id": 101,
        "message": message,
        "intent": "",
        "order_id": order_id,
        "tool_result": {},
        "final_response": ""
    }

def run_workflow(message: str, order_id: str | None = "ORD-1001"):
    graph = build_support_graph()

    state = create_initial_state(message, order_id)

    return asyncio.run(graph.ainvoke(state))

def test_order_workflow(mock_intent_classifier):

    result = run_workflow("Where is my order?")

    assert result["intent"] == "order_details"
    assert result["tool_result"]["found"] is True
    assert result["tool_result"]["product"] == "Laptop"
    assert "currently shipped" in result["final_response"].lower()

def test_order_workflow_returns_missing_order(mock_intent_classifier):
    result = run_workflow("Where is my order?", order_id="ORD-9999")

    assert result["tool_result"]["found"] is False
    assert result["final_response"] == "No order found with ID ORD-9999"

def test_order_workflow_requests_order_id(mock_intent_classifier):
    result = run_workflow("Where is my order?", order_id=None)

    assert result["tool_result"] == {}
    assert result["final_response"] == (
        "Please provide your order ID so I can check its status."
    )

def test_customer_workflow(mock_intent_classifier):

    result = run_workflow("Show me my customer profile")

    assert result["intent"] == "customer_details"
    assert result["tool_result"]["found"] is True
    assert result["tool_result"]["name"] == "Rahul"
    assert "Rahul" in result["final_response"]

def test_payment_workflow(mock_intent_classifier):

    result = run_workflow("What is my payment status?")

    assert result["intent"] == "payment_status"
    assert result["final_response"] != ""

def test_refund_workflow(mock_intent_classifier):

    result = run_workflow("Am I eligible for a refund?")

    assert result["intent"] == "refund_eligibility"
    assert result["final_response"] != ""
    assert result["refund_status"] == "ineligible"
    assert "__interrupt__" not in result

def test_eligible_refund_pauses_and_resumes_after_approval(mock_intent_classifier):
    graph = build_support_graph(checkpointer=InMemorySaver())
    config = {"configurable": {"thread_id": "approve-refund-test"}}
    initial_state = create_initial_state(
        "Check whether this order can be refunded.",
        order_id="ORD-1003",
    )

    paused = asyncio.run(graph.ainvoke(initial_state, config=config))

    assert paused["refund_status"] == "pending_approval"
    assert paused["__interrupt__"][0].value == {
        "type": "refund_approval",
        "customer_id": 101,
        "order_id": "ORD-1003",
        "refund_amount": 600.0,
    }

    resumed = asyncio.run(
        graph.ainvoke(
            Command(resume={"approved": True}),
            config=config,
        )
    )

    assert resumed["refund_status"] == "approved"
    assert "no payment has been issued" in resumed["final_response"].lower()

def test_rejected_refund_resumes_without_payment_action(mock_intent_classifier):
    graph = build_support_graph(checkpointer=InMemorySaver())
    config = {"configurable": {"thread_id": "reject-refund-test"}}
    initial_state = create_initial_state(
        "Check whether this order can be refunded.",
        order_id="ORD-1003",
    )

    paused = asyncio.run(graph.ainvoke(initial_state, config=config))
    assert paused["refund_status"] == "pending_approval"

    resumed = asyncio.run(
        graph.ainvoke(
            Command(resume={"approved": False}),
            config=config,
        )
    )

    assert resumed["refund_status"] == "rejected"
    assert "no refund action was taken" in resumed["final_response"].lower()

def test_general_workflow(mock_intent_classifier):

    result = run_workflow("Hello, I need some help")

    assert result["intent"] == "general_query"
    assert "customer support" in result["final_response"].lower()
