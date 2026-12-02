from pydantic import BaseModel, ConfigDict, Field

class SupportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str = Field(min_length=5, max_length=5000)
    order_id: str | None = Field(default=None, min_length=1, max_length=100)

class SupportResponse(BaseModel):
    customer_id: int
    status: str
    message: str
    thread_id: str | None = None


class RefundApprovalRequest(BaseModel):
    approved: bool