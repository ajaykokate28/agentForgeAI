from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException

from openai import APIError, APITimeoutError, RateLimitError
from psycopg import Error as PsycopgError
from psycopg_pool import PoolTimeout
from sqlalchemy.exc import SQLAlchemyError

from app.api.auth import require_customer, require_refund_approver
from app.graph.service import (
    CheckpointConfigurationError,
    WorkflowNotAwaitingApprovalError,
    WorkflowNotFoundError,
    resume_refund_approval,
    run_support_workflow,
)
from app.graph.state import SupportedState
from app.schemas.support import (
    RefundApprovalRequest,
    SupportRequest,
    SupportResponse,
)

router = APIRouter()


@router.post(
    "/messages",
    response_model=SupportResponse,
    response_model_exclude_none=True,
)
async def receive_customer_message(
    request: SupportRequest,
    customer_id: int = Depends(require_customer),
):
    try:
        thread_id = str(uuid4())
        initial_state: SupportedState = {
            "customer_id": customer_id,
            "message": request.message,
            "intent": "",
            "order_id": request.order_id,
            "tool_result": {},
            "final_response": "",
        }
        result = await run_support_workflow(initial_state, thread_id)
        approval_required = bool(result.get("__interrupt__"))
        return SupportResponse(
            customer_id=result["customer_id"],
            message=result["final_response"],
            status="approval_required" if approval_required else "success",
            thread_id=thread_id if approval_required else None,
        )
    except RateLimitError:
        raise HTTPException(status_code=429, detail="Rate limit exceeded. Please try again later.")
    except APITimeoutError:
        raise HTTPException(status_code=504, detail="Support request timed out.")
    except APIError:
        raise HTTPException(status_code=502, detail="Failed to process support request")
    except (CheckpointConfigurationError, SQLAlchemyError, PsycopgError, PoolTimeout):
        raise HTTPException(status_code=503, detail="Business data store is unavailable.")


@router.post(
    "/refunds/{thread_id}/approval",
    response_model=SupportResponse,
    response_model_exclude_none=True,
)
async def decide_refund_request(
    thread_id: UUID,
    request: RefundApprovalRequest,
    _: None = Depends(require_refund_approver),
):
    try:
        result = await resume_refund_approval(str(thread_id), request.approved)
        return SupportResponse(
            customer_id=result["customer_id"],
            message=result["final_response"],
            status=result["refund_status"],
            thread_id=str(thread_id),
        )
    except WorkflowNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except WorkflowNotAwaitingApprovalError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except (CheckpointConfigurationError, SQLAlchemyError, PsycopgError, PoolTimeout):
        raise HTTPException(status_code=503, detail="Business data store is unavailable.")