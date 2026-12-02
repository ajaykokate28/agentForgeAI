from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.base import BaseCheckpointSaver
from app.graph.state import SupportedState
from app.graph.nodes import (
    handle_support_request,
    lookup_order,
    prepare_refund,
    research_policy,
    request_refund_approval,
    route_refund_request,
    route_request,
    supervisor,
)


def build_support_graph(
    checkpointer: BaseCheckpointSaver | None = None,
):
    builder = StateGraph(SupportedState)

    builder.add_node("supervisor", supervisor)
    builder.add_node("lookup_order", lookup_order)
    builder.add_node("research_policy", research_policy)
    builder.add_node("prepare_refund", prepare_refund)
    builder.add_node("request_refund_approval", request_refund_approval)
    builder.add_node("handle_support_request", handle_support_request)

    builder.add_edge(START, "supervisor")
    builder.add_conditional_edges(
        "supervisor",
        route_request,
        {
            "order": "lookup_order",
            "policy": "research_policy",
            "refund": "prepare_refund",
            "customer": "handle_support_request",
            "payment": "handle_support_request",
            "general": "handle_support_request",
        },
    )
    builder.add_conditional_edges(
        "prepare_refund",
        route_refund_request,
        {
            "approval": "request_refund_approval",
            "done": END,
        },
    )
    builder.add_edge("lookup_order", END)
    builder.add_edge("research_policy", END)
    builder.add_edge("request_refund_approval", END)
    builder.add_edge("handle_support_request", END)

    return builder.compile(checkpointer=checkpointer)