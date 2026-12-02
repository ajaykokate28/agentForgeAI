from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.types import Command
from sqlalchemy.exc import ArgumentError
from sqlalchemy.engine import make_url

from app.config import Settings
from app.graph.state import SupportedState
from app.graph.workflow import build_support_graph
from app.observability import configure_observability, record_workflow_outcome
from time import perf_counter


class CheckpointConfigurationError(RuntimeError):
    pass


class WorkflowNotFoundError(LookupError):
    pass


class WorkflowNotAwaitingApprovalError(ValueError):
    pass


tracer = configure_observability()


@asynccontextmanager
async def open_checkpointer() -> AsyncIterator[AsyncPostgresSaver]:
    try:
        url = make_url(Settings.DATABASE_URL)
    except (ArgumentError, ValueError) as error:
        raise CheckpointConfigurationError("DATABASE_URL is invalid.") from error

    if url.get_backend_name() != "postgresql":
        raise CheckpointConfigurationError(
            "PostgreSQL is required for durable refund approval checkpoints."
        )

    if "connect_timeout" not in url.query:
        url = url.update_query_dict({"connect_timeout": "5"})
    connection_string = url.set(drivername="postgresql").render_as_string(
        hide_password=False
    )
    async with AsyncPostgresSaver.from_conn_string(connection_string) as checkpointer:
        await checkpointer.setup()
        yield checkpointer


def _graph_config(thread_id: str) -> dict:
    return {
        "configurable": {"thread_id": thread_id},
        "recursion_limit": 12,
    }


async def run_support_workflow(
    initial_state: SupportedState,
    thread_id: str,
) -> dict:
    started_at = perf_counter()
    with tracer.start_as_current_span("support.workflow.run") as span:
        span.set_attribute("agentforge.intent", initial_state["intent"] or "unclassified")
        async with open_checkpointer() as checkpointer:
            graph = build_support_graph(checkpointer=checkpointer)
            result = await graph.ainvoke(
                initial_state,
                config=_graph_config(thread_id),
            )
        duration_ms = round((perf_counter() - started_at) * 1000, 2)
        intent = result.get("intent", "unknown")
        outcome = "approval_required" if result.get("__interrupt__") else result.get("refund_status", "success")
        span.set_attribute("agentforge.intent", intent)
        span.set_attribute("agentforge.outcome", outcome)
        record_workflow_outcome(intent, outcome, duration_ms)
        return result


async def resume_refund_approval(
    thread_id: str,
    approved: bool,
) -> dict:
    config = _graph_config(thread_id)
    async with open_checkpointer() as checkpointer:
        graph = build_support_graph(checkpointer=checkpointer)
        snapshot = await graph.aget_state(config)
        if not snapshot.values:
            raise WorkflowNotFoundError("Refund approval request was not found.")

        pending_refund_approval = any(
            isinstance(interrupt.value, dict)
            and interrupt.value.get("type") == "refund_approval"
            for task in snapshot.tasks
            for interrupt in task.interrupts
        )
        if not pending_refund_approval:
            raise WorkflowNotAwaitingApprovalError(
                "Workflow is not waiting for refund approval."
            )

        return await graph.ainvoke(
            Command(resume={"approved": approved}),
            config=config,
        )
