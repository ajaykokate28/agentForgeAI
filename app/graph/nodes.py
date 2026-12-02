from app.agents.llm_service import generate_support_reply, get_openai_client
from app.config import Settings
from app.graph.state import SupportedState
from app.rag.answering import generate_policy_answer
from app.rag.retrieval import retrieve_policy_passages
from app.schemas.support import RefundApprovalRequest
from app.tools.customer_tools import (
    check_payment_status,
    check_refund_eligibility,
    get_customer_details,
    get_order_details,
)
from langgraph.types import interrupt

SUPPORT_INTENTS = {
    "order_details",
    "customer_details",
    "payment_status",
    "refund_eligibility",
    "policy_query",
    "general_query",
}


async def classify_intent_with_llm(message: str) -> str:
    client = get_openai_client()
    response = await client.responses.create(
        model=Settings.OPENAI_MODEL,
        instructions=(
            "Classify the customer message into exactly one of these intents: "
            "order_details, customer_details, payment_status, "
            "refund_eligibility, policy_query, general_query. Use policy_query "
            "for questions about company policy or rules, and refund_eligibility "
            "for checking a specific order. Return only the intent."
        ),
        input=message,
    )
    intent = response.output_text.strip().lower()
    if intent not in SUPPORT_INTENTS:
        raise ValueError(f"Unsupported support intent returned by the model: {intent!r}")
    return intent

def classify_intent(state: SupportedState) -> str:
    message = state["message"].lower()

    if "policy" in message or "policies" in message or "return rules" in message:
        return "policy_query"
    if "refund" in message or "money back" in message:
        return "refund_eligibility"
    if "payment" in message or "charged" in message:
        return "payment_status"
    if "customer" in message or "profile" in message or "account" in message:
        return "customer_details"
    if "order" in message or "track" in message or "delivery" in message:
        return "order_details"
    return "general_query"

def route_request(state: SupportedState) -> str:
    """
    Routes the customer support request based on the classified intent.
    Args:
        state (SupportedState): The state containing customer support information.
    Returns:
        str: The routing result or response.
    """
    intent = state["intent"]

    # Example routing logic based on intent
    if intent == "customer_details":
        return "customer"
    elif intent == "order_details":
        return "order"
    elif intent == "payment_status":
        return "payment"
    elif intent == "refund_eligibility":
        return "refund"
    elif intent == "policy_query":
        return "policy"
    else:
        return "general"


def route_refund_request(state: SupportedState) -> str:
    if state.get("refund_status") == "pending_approval":
        return "approval"
    return "done"


async def supervisor(state: SupportedState) -> dict[str, str]:
    return {"intent": await classify_intent_with_llm(state["message"])}


def lookup_order(state: SupportedState) -> dict:
    order_id = state["order_id"]
    if not order_id:
        return {
            "tool_result": {},
            "final_response": "Please provide your order ID so I can check its status.",
        }

    result = get_order_details(order_id, state["customer_id"])
    if not result["found"]:
        return {
            "tool_result": result,
            "final_response": result["message"],
        }

    order = result["order"]
    return {
        "tool_result": {"found": True, **order},
        "final_response": (
            f"Your {order['product']} order is currently "
            f"{order['order_status'].lower()}."
        ),
    }


async def research_policy(state: SupportedState) -> dict:
    passages = await retrieve_policy_passages(state["message"])
    sources = sorted({passage["source"] for passage in passages})
    if not passages:
        return {
            "tool_result": {"sources": []},
            "final_response": (
                "I couldn't find relevant information in the available company policies."
            ),
        }

    answer = await generate_policy_answer(state["message"], passages)
    citations = ", ".join(f"[{source}]" for source in sources)
    return {
        "tool_result": {"sources": sources, "passages": passages},
        "final_response": f"{answer}\n\nSources: {citations}",
    }


def prepare_refund(state: SupportedState) -> dict:
    order_id = state["order_id"]
    if not order_id:
        return {
            "tool_result": {"eligible": False},
            "refund_eligible": False,
            "refund_status": "ineligible",
            "final_response": "Please provide your order ID to check refund eligibility.",
        }

    result = check_refund_eligibility(order_id, state["customer_id"])
    if not result["eligible"]:
        return {
            "tool_result": result,
            "refund_eligible": False,
            "refund_status": "ineligible",
            "final_response": result["message"],
        }

    amount = result["refund_amount"]
    return {
        "tool_result": result,
        "refund_eligible": True,
        "refund_amount": amount,
        "refund_status": "pending_approval",
        "final_response": (
            f"Your order is eligible for a refund of ${amount:.2f}. "
            "The request is waiting for an authorized human review."
        ),
    }


def request_refund_approval(state: SupportedState) -> dict:
    decision = interrupt(
        {
            "type": "refund_approval",
            "customer_id": state["customer_id"],
            "order_id": state["order_id"],
            "refund_amount": state["refund_amount"],
        },
        response_schema=RefundApprovalRequest,
    )
    if decision.approved:
        result = check_refund_eligibility(state["order_id"], state["customer_id"])
        if not result["eligible"]:
            return {
                "refund_status": "ineligible",
                "tool_result": result,
                "final_response": (
                    "The order is no longer eligible for a refund. "
                    f"{result['message']}"
                ),
            }
        return {
            "refund_status": "approved",
            "final_response": (
                "The refund request was approved. No payment has been issued; "
                "a payment-provider integration is not configured."
            ),
        }
    return {
        "refund_status": "rejected",
        "final_response": "The refund request was rejected. No refund action was taken.",
    }


async def handle_support_request(state: SupportedState) -> SupportedState:
    intent = state["intent"]

    if intent == "order_details":
        return {**state, **lookup_order(state)}
    elif intent == "customer_details":
        result = get_customer_details(state["customer_id"])
        if result["found"]:
            customer = result["customer"]
            state["tool_result"] = {"found": True, **customer}
            state["final_response"] = f"Your customer profile belongs to {customer['name']}."
        else:
            state["tool_result"] = result
            state["final_response"] = result["message"]
    elif intent == "payment_status":
        if not state["order_id"]:
            state["tool_result"] = {"found": False}
            state["final_response"] = "Please provide your order ID to check its payment status."
            return state
        result = check_payment_status(state["order_id"], state["customer_id"])
        if result["found"]:
            payment = result["payment"]
            state["tool_result"] = {"found": True, **payment}
            state["final_response"] = f"Your payment status is {payment['status']}."
        else:
            state["tool_result"] = result
            state["final_response"] = result["message"]
    elif intent == "refund_eligibility":
        if not state["order_id"]:
            state["tool_result"] = {"eligible": False}
            state["final_response"] = "Please provide your order ID to check refund eligibility."
            return state
        result = check_refund_eligibility(state["order_id"], state["customer_id"])
        state["tool_result"] = result
        if result["eligible"]:
            state["final_response"] = (
                f"Your order is eligible for a refund of ${result['refund_amount']:.2f}."
            )
        else:
            state["final_response"] = result["message"]
    else:
        state["tool_result"] = {}
        state["final_response"] = await generate_support_reply(state["message"])

    return state