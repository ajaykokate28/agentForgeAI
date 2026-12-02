import asyncio

import pytest

from app.rag.documents import (
    DocumentChunk,
    PolicyDocument,
    chunk_document,
    load_policy_documents,
)
from app.rag.vector_store import replace_policy_chunks, search_policy_chunks
from app.rag.constants import EMBEDDING_DIMENSIONS
from app.graph.nodes import research_policy
from app.rag.retrieval import retrieve_policy_passages


def test_chunk_document_respects_size_and_overlap():
    document = PolicyDocument(
        source="sample.md",
        content="alpha beta gamma delta epsilon zeta eta theta iota kappa lambda",
    )

    chunks = chunk_document(document, chunk_size=24, overlap=6)

    assert len(chunks) > 1
    assert all(len(chunk.content) <= 24 for chunk in chunks)
    assert [chunk.chunk_index for chunk in chunks] == list(range(len(chunks)))
    assert all(chunk.source == "sample.md" for chunk in chunks)
    assert chunks[0].content[-6:].strip() in chunks[1].content


def test_chunk_document_rejects_invalid_overlap():
    with pytest.raises(ValueError, match="overlap"):
        chunk_document(
            PolicyDocument(source="sample.md", content="policy"),
            chunk_size=10,
            overlap=10,
        )


def test_load_policy_documents_reads_markdown_sources(tmp_path):
    (tmp_path / "returns.md").write_text("Return policy text.", encoding="utf-8")
    (tmp_path / "ignore.txt").write_text("Not a policy document.", encoding="utf-8")

    documents = load_policy_documents(tmp_path)

    assert [(document.source, document.content) for document in documents] == [
        ("returns.md", "Return policy text.")
    ]


def test_search_policy_chunks_ranks_and_filters_irrelevant_results():
    aligned = [1.0] + [0.0] * (EMBEDDING_DIMENSIONS - 1)
    unrelated = [0.0, 1.0] + [0.0] * (EMBEDDING_DIMENSIONS - 2)
    replace_policy_chunks(
        [
            DocumentChunk("refunds.md", 0, "Refunds are available within 30 days."),
            DocumentChunk("orders.md", 0, "Orders are prepared before shipping."),
        ],
        [aligned, unrelated],
    )

    results = search_policy_chunks(aligned, top_k=2)

    assert len(results) == 1
    assert results[0]["source"] == "refunds.md"
    assert results[0]["similarity"] == pytest.approx(1.0)


def test_retrieve_policy_passages_embeds_question(monkeypatch):
    query_vector = [1.0] + [0.0] * (EMBEDDING_DIMENSIONS - 1)

    async def fake_embed_texts(texts: list[str]) -> list[list[float]]:
        assert texts == ["What is the refund policy?"]
        return [query_vector]

    def fake_search_policy_chunks(embedding: list[float], top_k: int) -> list[dict]:
        assert embedding == query_vector
        assert top_k == 4
        return []

    monkeypatch.setattr("app.rag.retrieval.embed_texts", fake_embed_texts)
    monkeypatch.setattr(
        "app.rag.retrieval.search_policy_chunks",
        fake_search_policy_chunks,
    )

    results = asyncio.run(retrieve_policy_passages("What is the refund policy?"))

    assert results == []


def test_replace_policy_chunks_rejects_wrong_embedding_dimensions():
    with pytest.raises(ValueError, match="dimensions"):
        replace_policy_chunks(
            [DocumentChunk("refunds.md", 0, "Refund policy.")],
            [[0.1, 0.2]],
        )


def test_policy_research_does_not_answer_without_relevant_passages(monkeypatch):
    async def no_passages(question: str) -> list[dict]:
        return []

    async def unexpected_answer(question: str, passages: list[dict]) -> str:
        raise AssertionError("The answer model must not run without evidence.")

    monkeypatch.setattr(
        "app.graph.nodes.retrieve_policy_passages",
        no_passages,
    )
    monkeypatch.setattr(
        "app.graph.nodes.generate_policy_answer",
        unexpected_answer,
    )

    result = asyncio.run(
        research_policy(
            {
                "customer_id": 101,
                "message": "What does the policy say?",
                "intent": "policy_query",
                "order_id": None,
                "tool_result": {},
                "final_response": "",
            }
        )
    )

    assert result["tool_result"]["sources"] == []
    assert "couldn't find relevant information" in result["final_response"].lower()
