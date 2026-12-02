from app.rag.embeddings import embed_texts
from app.rag.constants import DEFAULT_TOP_K
from app.rag.vector_store import RetrievedPassage, search_policy_chunks


async def retrieve_policy_passages(
    question: str,
    top_k: int = DEFAULT_TOP_K,
) -> list[RetrievedPassage]:
    if not question.strip():
        raise ValueError("A non-empty question is required for policy retrieval.")

    query_embedding = (await embed_texts([question]))[0]
    return search_policy_chunks(query_embedding, top_k=top_k)
