import math
from collections.abc import Sequence
from typing import TypedDict

from sqlalchemy import delete, select

from app.database.models import PolicyChunk
from app.database.session import get_session_factory
from app.rag.constants import (
    DEFAULT_TOP_K,
    EMBEDDING_DIMENSIONS,
    MINIMUM_SIMILARITY,
)
from app.rag.documents import DocumentChunk


class RetrievedPassage(TypedDict):
    source: str
    chunk_index: int
    content: str
    similarity: float


def replace_policy_chunks(
    chunks: Sequence[DocumentChunk],
    embeddings: Sequence[Sequence[float]],
) -> None:
    if not chunks:
        raise ValueError("Cannot index an empty set of policy chunks.")
    if len(chunks) != len(embeddings):
        raise ValueError("Each policy chunk must have exactly one embedding.")
    if any(len(embedding) != EMBEDDING_DIMENSIONS for embedding in embeddings):
        raise ValueError(
            f"Policy embeddings must have {EMBEDDING_DIMENSIONS} dimensions."
        )

    with get_session_factory().begin() as session:
        session.execute(delete(PolicyChunk))
        session.add_all(
            [
                PolicyChunk(
                    source=chunk.source,
                    chunk_index=chunk.chunk_index,
                    content=chunk.content,
                    embedding=list(embedding),
                )
                for chunk, embedding in zip(chunks, embeddings, strict=True)
            ]
        )


def _cosine_similarity(left: Sequence[float], right: Sequence[float]) -> float:
    dot_product = sum(a * b for a, b in zip(left, right, strict=True))
    left_norm = math.sqrt(sum(value * value for value in left))
    right_norm = math.sqrt(sum(value * value for value in right))
    if left_norm == 0 or right_norm == 0:
        return 0.0
    return dot_product / (left_norm * right_norm)


def search_policy_chunks(
    embedding: Sequence[float],
    top_k: int = DEFAULT_TOP_K,
    minimum_similarity: float = MINIMUM_SIMILARITY,
) -> list[RetrievedPassage]:
    if len(embedding) != EMBEDDING_DIMENSIONS:
        raise ValueError(
            f"Query embedding must have {EMBEDDING_DIMENSIONS} dimensions."
        )
    if top_k <= 0:
        raise ValueError("top_k must be greater than zero.")
    if not -1 <= minimum_similarity <= 1:
        raise ValueError("minimum_similarity must be between -1 and 1.")

    with get_session_factory()() as session:
        if session.get_bind().dialect.name == "postgresql":
            distance = PolicyChunk.embedding.op("<=>")(list(embedding))
            rows = session.execute(
                select(PolicyChunk, distance.label("distance"))
                .order_by(distance)
                .limit(top_k)
            ).all()
            results = [
                (chunk, 1.0 - float(distance_value))
                for chunk, distance_value in rows
            ]
        else:
            chunks = session.scalars(select(PolicyChunk)).all()
            results = [
                (chunk, _cosine_similarity(chunk.embedding, embedding))
                for chunk in chunks
            ]
            results.sort(key=lambda result: result[1], reverse=True)
            results = results[:top_k]

    return [
        RetrievedPassage(
            source=chunk.source,
            chunk_index=chunk.chunk_index,
            content=chunk.content,
            similarity=similarity,
        )
        for chunk, similarity in results
        if similarity >= minimum_similarity
    ]
