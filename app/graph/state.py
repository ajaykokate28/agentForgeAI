from typing import NotRequired, TypedDict

class SupportedState(TypedDict):
    customer_id: int
    message: str
    intent: str
    order_id: str | None
    tool_result: dict
    final_response: str
    refund_eligible: NotRequired[bool]
    refund_amount: NotRequired[float]
    refund_status: NotRequired[str]