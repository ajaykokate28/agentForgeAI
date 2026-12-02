from app.graph.nodes import classify_intent, route_request

def test_classify_intent():
    state = {
        "customer_id": 1,
        "message": "I would like to request a refund for my order.",
        "intent": "",
        "order_id": "12345",
        "tool_result": {},
        "final_response": ""
    }
    assert classify_intent(state) == "refund_eligibility"

    state["message"] = "Can you provide the status of my order?"
    assert classify_intent(state) == "order_details"

    state["message"] = "What was I charged for?"
    assert classify_intent(state) == "payment_status"

    state["message"] = "Show me my customer profile."
    assert classify_intent(state) == "customer_details"

    state["message"] = "What is the refund policy?"
    assert classify_intent(state) == "policy_query"

    state["message"] = "I have a question about your services."
    assert classify_intent(state) == "general_query"
 
def test_route_order_request():
    state = {
        "intent": "order_details"
    }

    result = route_request(state)
    assert result == "order"