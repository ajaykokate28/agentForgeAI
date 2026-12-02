from dataclasses import dataclass
from pathlib import Path

from app.rag.constants import DEFAULT_CHUNK_OVERLAP, DEFAULT_CHUNK_SIZE


POLICY_DOCUMENTS_DIRECTORY = (
    Path(__file__).resolve().parents[2] / "documents" / "policies"
)


@dataclass(frozen=True)
class PolicyDocument:
    source: str
    content: str


@dataclass(frozen=True)
class DocumentChunk:
    source: str
    chunk_index: int
    content: str


def load_policy_documents(
    directory: Path = POLICY_DOCUMENTS_DIRECTORY,
) -> list[PolicyDocument]:
    if not directory.is_dir():
        raise FileNotFoundError(f"Policy documents directory not found: {directory}")

    documents = [
        PolicyDocument(source=path.name, content=path.read_text(encoding="utf-8"))
        for path in sorted(directory.glob("*.md"))
        if path.is_file()
    ]
    documents = [document for document in documents if document.content.strip()]
    if not documents:
        raise ValueError(f"No non-empty Markdown policy documents found in {directory}")
    return documents


def chunk_document(
    document: PolicyDocument,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    overlap: int = DEFAULT_CHUNK_OVERLAP,
) -> list[DocumentChunk]:
    if chunk_size <= 0:
        raise ValueError("chunk_size must be greater than zero.")
    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("overlap must be non-negative and smaller than chunk_size.")

    text = " ".join(document.content.split())
    if not text:
        return []

    chunks: list[DocumentChunk] = []
    start = 0
    while start < len(text):
        end = min(start + chunk_size, len(text))
        if end < len(text):
            boundary = text.rfind(" ", start, end + 1)
            if boundary > start:
                end = boundary

        content = text[start:end].strip()
        if content:
            chunks.append(
                DocumentChunk(
                    source=document.source,
                    chunk_index=len(chunks),
                    content=content,
                )
            )

        if end >= len(text):
            break
        start = max(start + 1, end - overlap)
        while start < len(text) and text[start].isspace():
            start += 1

    return chunks
