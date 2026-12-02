import logging

from opentelemetry import metrics, trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

from app.config import Settings


logger = logging.getLogger("agentforge.observability")
_configured = False


def configure_observability() -> trace.Tracer:
    global _configured
    resource = Resource.create({"service.name": "agentforge-ai"})

    provider = trace.get_tracer_provider()
    if not isinstance(provider, TracerProvider):
        provider = TracerProvider(resource=resource)
        trace.set_tracer_provider(provider)
    elif not _configured:
        provider = TracerProvider(resource=resource)
        trace.set_tracer_provider(provider)

    if Settings.OTLP_ENDPOINT and not _configured:
        provider.add_span_processor(
            BatchSpanProcessor(
                OTLPSpanExporter(endpoint=f"{Settings.OTLP_ENDPOINT.rstrip('/')}/v1/traces")
            )
        )
    _configured = True

    meter = metrics.get_meter("agentforge-ai")
    meter.create_counter(
        "agentforge.workflow.requests",
        description="Support workflow outcomes",
    ).add(0)
    meter.create_histogram(
        "agentforge.workflow.duration_ms",
        unit="ms",
        description="Support workflow duration",
    ).record(0)
    meter.create_counter(
        "agentforge.provider.calls",
        description="OpenAI provider calls",
    ).add(0)
    meter.create_histogram(
        "agentforge.answer.quality",
        description="Deterministic answer-quality score from zero to one",
    ).record(0)
    return trace.get_tracer("agentforge-ai")


def record_workflow_outcome(intent: str, outcome: str, duration_ms: float) -> None:
    meter = metrics.get_meter("agentforge-ai")
    meter.create_counter("agentforge.workflow.requests").add(
        1,
        {"intent": intent, "outcome": outcome},
    )
    meter.create_histogram("agentforge.workflow.duration_ms").record(
        duration_ms,
        {"intent": intent, "outcome": outcome},
    )


def record_provider_call(operation: str, outcome: str, duration_ms: float) -> None:
    meter = metrics.get_meter("agentforge-ai")
    meter.create_counter("agentforge.provider.calls").add(
        1,
        {"operation": operation, "outcome": outcome},
    )
    meter.create_histogram("agentforge.provider.duration_ms").record(
        duration_ms,
        {"operation": operation, "outcome": outcome},
    )


def record_provider_usage(
    operation: str,
    input_tokens: int,
    output_tokens: int,
    cost_estimate_usd: float,
) -> None:
    meter = metrics.get_meter("agentforge-ai")
    meter.create_counter("agentforge.provider.input_tokens").add(
        input_tokens,
        {"operation": operation},
    )
    meter.create_counter("agentforge.provider.output_tokens").add(
        output_tokens,
        {"operation": operation},
    )
    meter.create_histogram("agentforge.provider.cost_usd").record(
        cost_estimate_usd,
        {"operation": operation},
    )


def record_answer_quality(score: float, intent: str, source_count: int) -> None:
    meter = metrics.get_meter("agentforge-ai")
    meter.create_histogram("agentforge.answer.quality").record(
        max(0.0, min(1.0, score)),
        {"intent": intent, "source_count": str(source_count)},
    )


def evaluate_answer_quality(answer: str, sources: list[str] | None = None) -> float:
    if not answer or not answer.strip():
        return 0.0
    if sources is not None:
        cited = any(f"[{source}]" in answer for source in sources)
        return 1.0 if cited and len(answer.strip()) >= 40 else 0.5
    return 1.0 if len(answer.strip()) >= 40 else 0.5
