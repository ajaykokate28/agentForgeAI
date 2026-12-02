import asyncio

from app.rag.documents import chunk_document, load_policy_documents
from app.rag.embeddings import embed_texts
from app.rag.vector_store import replace_policy_chunks


async def ingest_policy_documents() -> int:
    documents = load_policy_documents()
    chunks = [
        chunk
        for document in documents
        for chunk in chunk_document(document)
    ]
    embeddings = await embed_texts([chunk.content for chunk in chunks])
    replace_policy_chunks(chunks, embeddings)
    return len(chunks)


if __name__ == "__main__":
    count = asyncio.run(ingest_policy_documents())
    print(f"Indexed {count} policy chunks.")
