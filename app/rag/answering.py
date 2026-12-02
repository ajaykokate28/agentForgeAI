from collections.abc import Sequence

from app.agents.llm_service import get_openai_client
from app.config import Settings
from app.observability import (
    configure_observability,
    evaluate_answer_quality,
    record_answer_quality,
    record_provider_call,
    record_provider_usage,
)
from time import perf_counter

tracer = configure_observability()


async def generate_policy_answer(
    question: str,
    passages: Sequence[dict],
) -> str:
    if not passages:
        raise ValueError("Policy answers require at least one retrieved passage.")

    context = "\n\n".join(
        f"[{passage['source']}]\n{passage['content']}"
        for passage in passages
    )
    started_at = perf_counter()
    with tracer.start_as_current_span("openai.policy_answer") as span:
        span.set_attribute("openai.model", Settings.OPENAI_MODEL)
        span.set_attribute("rag.passage_count", len(passages))
        try:
            response = await get_openai_client().responses.create(
                model=Settings.OPENAI_MODEL,
                instructions=(
                    "Answer the customer's question using only the supplied policy excerpts. "
                    "Do not infer rules that are not stated. If the excerpts do not answer the "
                    "question, say so plainly. Cite supporting excerpts inline using their "
                    "source name in square brackets."
                ),
                input=f"Question: {question}\n\nPolicy excerpts:\n{context}",
            )
        except Exception as error:
            record_provider_call(
                "policy_answer",
                "error",
                round((perf_counter() - started_at) * 1000, 2),
            )
            span.record_exception(error)
            raise
    answer = response.output_text.strip()
    if not answer:
        raise ValueError("The policy answer model returned an empty response.")
    sources = sorted({str(passage["source"]) for passage in passages})
    record_provider_call(
        "policy_answer",
        "success",
        round((perf_counter() - started_at) * 1000, 2),
    )
    usage = getattr(response, "usage", None)
    if usage is not None:
        record_provider_usage(
            "policy_answer",
            int(getattr(usage, "input_tokens", 0) or 0),
            int(getattr(usage, "output_tokens", 0) or 0),
            (
                int(getattr(usage, "input_tokens", 0) or 0)
                * Settings.OPENAI_INPUT_COST_USD_PER_M
                + int(getattr(usage, "output_tokens", 0) or 0)
                * Settings.OPENAI_OUTPUT_COST_USD_PER_M
            ) / 1_000_000,
        )
    record_answer_quality(evaluate_answer_quality(answer, sources), "policy_query", len(sources))
    return answer
