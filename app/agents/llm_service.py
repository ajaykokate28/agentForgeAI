from functools import lru_cache
from time import perf_counter

from openai import AsyncOpenAI
from opentelemetry.trace import Status, StatusCode

from app.config import Settings
from app.observability import (
    configure_observability,
    evaluate_answer_quality,
    record_answer_quality,
    record_provider_call,
    record_provider_usage,
)

tracer = configure_observability()

@lru_cache()
def get_openai_client() -> AsyncOpenAI:
    if not Settings.OPENAI_API_KEY:
        raise ValueError("OPENAI_API_KEY is not set in the environment variables.")

    return AsyncOpenAI(
        api_key=Settings.OPENAI_API_KEY,
        timeout=30.0,
        max_retries=2,
    )

async def generate_support_reply(customer_message: str) -> str:
    """
    Generate a support reply using the OpenAI API based on the customer's message.
    """
    client = get_openai_client()
    
    started_at = perf_counter()
    with tracer.start_as_current_span("openai.support_reply") as span:
        span.set_attribute("openai.model", Settings.OPENAI_MODEL)
        try:
            response = await client.responses.create(
                model=Settings.OPENAI_MODEL,
                instructions="""You are a professional customer support assistant.
        
        Your responsibilities:
        1. Understand the customer's message and context.
        2. Generate a clear, concise, and helpful response.
        3. Maintain a polite and professional tone.
        4. Avoid using any personal information or sensitive data in your response.
        5. Ensure the response is relevant to the customer's inquiry and provides actionable advice or solutions.
        """,
                input=customer_message
            )
        except Exception as error:
            record_provider_call("support_reply", "error", round((perf_counter() - started_at) * 1000, 2))
            span.record_exception(error)
            span.set_status(Status(StatusCode.ERROR))
            raise
    answer = response.output_text
    duration_ms = round((perf_counter() - started_at) * 1000, 2)
    record_provider_call("support_reply", "success", duration_ms)
    usage = getattr(response, "usage", None)
    if usage is not None:
        input_tokens = getattr(usage, "input_tokens", 0) or 0
        output_tokens = getattr(usage, "output_tokens", 0) or 0
        record_provider_usage(
            "support_reply",
            int(input_tokens),
            int(output_tokens),
            (
                input_tokens * Settings.OPENAI_INPUT_COST_USD_PER_M
                + output_tokens * Settings.OPENAI_OUTPUT_COST_USD_PER_M
            ) / 1_000_000,
        )
    record_answer_quality(evaluate_answer_quality(answer), "general_query", 0)
    return answer