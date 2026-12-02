from collections.abc import Sequence

from app.agents.llm_service import get_openai_client
from app.config import Settings
from app.rag.constants import EMBEDDING_DIMENSIONS


async def embed_texts(texts: Sequence[str]) -> list[list[float]]:
    if not texts:
        return []
    if any(not text.strip() for text in texts):
        raise ValueError("Cannot create embeddings for empty text.")

    response = await get_openai_client().embeddings.create(
        model=Settings.OPENAI_EMBEDDING_MODEL,
        input=list(texts),
        dimensions=EMBEDDING_DIMENSIONS,
    )
    items = sorted(response.data, key=lambda item: item.index)
    embeddings = [item.embedding for item in items]
    if len(embeddings) != len(texts):
        raise ValueError("Embedding provider returned an unexpected number of vectors.")
    if any(len(embedding) != EMBEDDING_DIMENSIONS for embedding in embeddings):
        raise ValueError(
            f"Embedding provider must return vectors of size {EMBEDDING_DIMENSIONS}."
        )
    return embeddings
