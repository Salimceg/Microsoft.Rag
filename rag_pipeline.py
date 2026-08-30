"""Document ingestion and SQLite retrieval utilities for the local RAG app.

The module deliberately has no dependency on Foundry Local. It accepts any object
that exposes ``generate_embeddings(list[str])`` so the data pipeline can be tested
without loading a model.
"""

from __future__ import annotations

import json
import math
import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Sequence


SUPPORTED_DOCUMENT_EXTENSIONS = {".md", ".txt"}
DEFAULT_MIN_SIMILARITY = 0.50
FALLBACK_MESSAGE = "I don't have that information in the local knowledge base."


@dataclass(frozen=True)
class DocumentChunk:
    source: str
    chunk_index: int
    content: str


@dataclass(frozen=True)
class EmbeddedChunk(DocumentChunk):
    embedding: tuple[float, ...]


@dataclass(frozen=True)
class SearchResult(DocumentChunk):
    id: int
    score: float


@dataclass(frozen=True)
class IngestionSummary:
    document_count: int
    chunk_count: int
    embedding_dimensions: int


def _strip_front_matter(text: str) -> str:
    """Remove optional Markdown YAML front matter while retaining document text."""

    return re.sub(r"\A---\s*\n.*?\n---\s*(?:\n|\Z)", "", text, count=1, flags=re.DOTALL)


def _split_long_paragraph(
    paragraph: str,
    max_words: int,
    overlap_words: int,
) -> list[str]:
    words = paragraph.split()
    if len(words) <= max_words:
        return [paragraph]

    pieces: list[str] = []
    step = max_words - overlap_words
    for start in range(0, len(words), step):
        piece = words[start : start + max_words]
        if not piece:
            break
        pieces.append(" ".join(piece))
        if start + max_words >= len(words):
            break
    return pieces


def chunk_text(
    text: str,
    *,
    max_words: int = 220,
    max_paragraphs: int = 3,
    overlap_paragraphs: int = 1,
    long_paragraph_overlap_words: int | None = None,
) -> list[str]:
    """Split text into compact, paragraph-aware chunks.

    Normal chunks contain at most ``max_paragraphs`` blocks and approximately
    ``max_words`` words. One paragraph is carried into the next chunk when it fits,
    which helps preserve meaning across boundaries. Exceptionally long paragraphs
    are split with a small word overlap.
    """

    if max_words <= 0:
        raise ValueError("max_words must be greater than zero")
    if max_paragraphs <= 0:
        raise ValueError("max_paragraphs must be greater than zero")
    if overlap_paragraphs < 0 or overlap_paragraphs >= max_paragraphs:
        raise ValueError("overlap_paragraphs must be between 0 and max_paragraphs - 1")
    if long_paragraph_overlap_words is None:
        long_paragraph_overlap_words = min(30, max_words // 5)
    if not 0 <= long_paragraph_overlap_words < max_words:
        raise ValueError("long_paragraph_overlap_words must be smaller than max_words")

    cleaned = _strip_front_matter(text.replace("\r\n", "\n").strip())
    raw_paragraphs = re.split(r"\n\s*\n", cleaned)
    paragraphs: list[str] = []
    for raw_paragraph in raw_paragraphs:
        paragraph = re.sub(r"\s+", " ", raw_paragraph).strip()
        if paragraph:
            paragraphs.extend(
                _split_long_paragraph(
                    paragraph,
                    max_words=max_words,
                    overlap_words=long_paragraph_overlap_words,
                )
            )

    if not paragraphs:
        return []

    chunks: list[str] = []
    current: list[str] = []
    current_word_count = 0

    for paragraph in paragraphs:
        paragraph_word_count = len(paragraph.split())
        exceeds_limits = current and (
            len(current) >= max_paragraphs
            or current_word_count + paragraph_word_count > max_words
        )

        if exceeds_limits:
            chunks.append("\n\n".join(current))
            overlap = current[-overlap_paragraphs:] if overlap_paragraphs else []
            overlap_word_count = sum(len(item.split()) for item in overlap)

            # Do not let overlap force a standalone duplicate chunk.
            if (
                len(overlap) >= max_paragraphs
                or overlap_word_count + paragraph_word_count > max_words
            ):
                current = []
                current_word_count = 0
            else:
                current = list(overlap)
                current_word_count = overlap_word_count

        current.append(paragraph)
        current_word_count += paragraph_word_count

    if current:
        final_chunk = "\n\n".join(current)
        if not chunks or final_chunk != chunks[-1]:
            chunks.append(final_chunk)

    return chunks


def read_document_chunks(
    docs_dir: str | Path,
    *,
    max_words: int = 220,
    max_paragraphs: int = 3,
) -> tuple[list[DocumentChunk], int]:
    """Read all Markdown/text files under a directory in deterministic order."""

    root = Path(docs_dir).expanduser().resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Document directory not found: {root}")

    files = sorted(
        path
        for path in root.rglob("*")
        if path.is_file() and path.suffix.lower() in SUPPORTED_DOCUMENT_EXTENSIONS
    )
    if not files:
        raise ValueError(f"No .md or .txt documents found in: {root}")

    chunks: list[DocumentChunk] = []
    for path in files:
        content = path.read_text(encoding="utf-8-sig")
        source = path.relative_to(root).as_posix()
        for index, chunk in enumerate(
            chunk_text(content, max_words=max_words, max_paragraphs=max_paragraphs)
        ):
            chunks.append(DocumentChunk(source=source, chunk_index=index, content=chunk))

    if not chunks:
        raise ValueError("Documents were found, but they did not contain indexable text")
    return chunks, len(files)


def cosine_similarity(left: Sequence[float], right: Sequence[float]) -> float:
    if len(left) != len(right):
        raise ValueError("Embedding dimensions do not match")
    if not left:
        return 0.0

    dot_product = sum(a * b for a, b in zip(left, right))
    left_norm = math.sqrt(sum(value * value for value in left))
    right_norm = math.sqrt(sum(value * value for value in right))
    if left_norm == 0.0 or right_norm == 0.0:
        return 0.0
    return dot_product / (left_norm * right_norm)


def generate_embeddings(
    embedding_client: object,
    texts: Sequence[str],
    *,
    batch_size: int = 16,
) -> list[tuple[float, ...]]:
    """Generate embeddings in batches while preserving input order."""

    if batch_size <= 0:
        raise ValueError("batch_size must be greater than zero")

    vectors: list[tuple[float, ...]] = []
    for start in range(0, len(texts), batch_size):
        batch = list(texts[start : start + batch_size])
        response = embedding_client.generate_embeddings(batch)  # type: ignore[attr-defined]
        response_items = list(response.data)
        if len(response_items) != len(batch):
            raise RuntimeError("Embedding model returned an unexpected number of vectors")

        # OpenAI-compatible responses expose an index. Sorting also supports clients
        # that return batched items out of order.
        if all(hasattr(item, "index") for item in response_items):
            response_items.sort(key=lambda item: item.index)

        for item in response_items:
            vector = tuple(float(value) for value in item.embedding)
            if not vector:
                raise RuntimeError("Embedding model returned an empty vector")
            vectors.append(vector)

    if vectors and any(len(vector) != len(vectors[0]) for vector in vectors):
        raise RuntimeError("Embedding model returned vectors with inconsistent dimensions")
    return vectors


class SQLiteVectorStore:
    """A small SQLite-backed vector store using brute-force cosine similarity."""

    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path).expanduser().resolve()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        return connection

    def initialize(self) -> None:
        with self._connect() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS chunks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source TEXT NOT NULL,
                    chunk_index INTEGER NOT NULL,
                    content TEXT NOT NULL,
                    embedding TEXT NOT NULL,
                    embedding_dimensions INTEGER NOT NULL,
                    updated_utc TEXT NOT NULL,
                    UNIQUE(source, chunk_index)
                );

                CREATE INDEX IF NOT EXISTS idx_chunks_source
                    ON chunks(source);

                CREATE TABLE IF NOT EXISTS metadata (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                """
            )

    def replace_all(
        self,
        chunks: Iterable[EmbeddedChunk],
        *,
        embedding_model: str,
    ) -> int:
        rows = list(chunks)
        if not rows:
            raise ValueError("At least one embedded chunk is required")

        dimensions = len(rows[0].embedding)
        if dimensions == 0 or any(len(row.embedding) != dimensions for row in rows):
            raise ValueError("All embeddings must have the same non-zero dimensions")

        updated_utc = datetime.now(timezone.utc).isoformat()
        values = [
            (
                row.source,
                row.chunk_index,
                row.content,
                json.dumps(row.embedding, separators=(",", ":")),
                dimensions,
                updated_utc,
            )
            for row in rows
        ]

        with self._connect() as connection:
            connection.execute("DELETE FROM chunks")
            connection.executemany(
                """
                INSERT INTO chunks
                    (source, chunk_index, content, embedding,
                     embedding_dimensions, updated_utc)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                values,
            )
            connection.execute("DELETE FROM metadata")
            connection.executemany(
                "INSERT INTO metadata(key, value) VALUES (?, ?)",
                [
                    ("embedding_model", embedding_model),
                    ("embedding_dimensions", str(dimensions)),
                    ("updated_utc", updated_utc),
                ],
            )
        return len(rows)

    def count(self) -> int:
        with self._connect() as connection:
            row = connection.execute("SELECT COUNT(*) AS count FROM chunks").fetchone()
        return int(row["count"])

    def list_sources(self) -> list[tuple[str, int]]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT source, COUNT(*) AS chunk_count
                FROM chunks
                GROUP BY source
                ORDER BY source
                """
            ).fetchall()
        return [(str(row["source"]), int(row["chunk_count"])) for row in rows]

    def metadata(self) -> dict[str, str]:
        with self._connect() as connection:
            rows = connection.execute("SELECT key, value FROM metadata").fetchall()
        return {str(row["key"]): str(row["value"]) for row in rows}

    def search(self, query_embedding: Sequence[float], *, top_k: int = 3) -> list[SearchResult]:
        if top_k <= 0:
            raise ValueError("top_k must be greater than zero")

        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT id, source, chunk_index, content,
                       embedding, embedding_dimensions
                FROM chunks
                """
            ).fetchall()

        results: list[SearchResult] = []
        for row in rows:
            expected_dimensions = int(row["embedding_dimensions"])
            if len(query_embedding) != expected_dimensions:
                raise ValueError(
                    "Query embedding dimensions do not match the stored embedding model"
                )
            stored_embedding = json.loads(row["embedding"])
            results.append(
                SearchResult(
                    id=int(row["id"]),
                    source=str(row["source"]),
                    chunk_index=int(row["chunk_index"]),
                    content=str(row["content"]),
                    score=cosine_similarity(query_embedding, stored_embedding),
                )
            )

        results.sort(key=lambda item: (-item.score, item.id))
        return results[:top_k]


def ingest_directory(
    docs_dir: str | Path,
    store: SQLiteVectorStore,
    embedding_client: object,
    *,
    embedding_model: str,
    max_words: int = 220,
    max_paragraphs: int = 3,
    batch_size: int = 16,
) -> IngestionSummary:
    chunks, document_count = read_document_chunks(
        docs_dir,
        max_words=max_words,
        max_paragraphs=max_paragraphs,
    )
    embeddings = generate_embeddings(
        embedding_client,
        [chunk.content for chunk in chunks],
        batch_size=batch_size,
    )
    embedded_chunks = [
        EmbeddedChunk(
            source=chunk.source,
            chunk_index=chunk.chunk_index,
            content=chunk.content,
            embedding=embedding,
        )
        for chunk, embedding in zip(chunks, embeddings)
    ]
    store.replace_all(embedded_chunks, embedding_model=embedding_model)
    return IngestionSummary(
        document_count=document_count,
        chunk_count=len(embedded_chunks),
        embedding_dimensions=len(embeddings[0]),
    )


def get_top_chunks(
    query: str,
    store: SQLiteVectorStore,
    embedding_client: object,
    *,
    top_k: int = 3,
) -> list[SearchResult]:
    """Embed a query and return the most similar SQLite chunks."""

    normalized_query = query.strip()
    if not normalized_query:
        raise ValueError("Query cannot be empty")
    query_embedding = generate_embeddings(embedding_client, [normalized_query])[0]
    # Semantic embeddings can underweight exact identifiers such as E04 or
    # DOC-IP-003. Retrieve a wider cosine candidate pool, then prefer chunks that
    # contain the exact identifier while retaining cosine order for normal text.
    candidates = store.search(query_embedding, top_k=max(24, top_k * 8))
    identifiers = _extract_identifiers(normalized_query)
    if identifiers:
        exact_candidates = [
            item
            for item in candidates
            if identifiers.intersection(_tokenize_identifiers(item.content))
        ]
        if exact_candidates:
            candidates = exact_candidates
        candidates.sort(
            key=lambda item: (
                -len(identifiers.intersection(_tokenize_identifiers(item.content))),
                -item.score,
                item.id,
            )
        )
    selected = candidates[:top_k]
    if identifiers:
        selected = [
            SearchResult(
                source=item.source,
                chunk_index=item.chunk_index,
                content=_focus_identifier_section(item.content, identifiers),
                id=item.id,
                score=item.score,
            )
            for item in selected
        ]
    return selected


def _tokenize_identifiers(text: str) -> set[str]:
    tokens = re.findall(r"[A-Z0-9]+(?:-[A-Z0-9]+)*", text.upper())
    return {
        token
        for token in tokens
        if any(character.isalpha() for character in token)
        and any(character.isdigit() for character in token)
    }


def _extract_identifiers(query: str) -> set[str]:
    return _tokenize_identifiers(query)


def _focus_identifier_section(content: str, identifiers: set[str]) -> str:
    """Keep only the Markdown section containing an exact identifier when possible."""

    upper_content = content.upper()
    positions = [
        upper_content.find(identifier)
        for identifier in identifiers
        if upper_content.find(identifier) >= 0
    ]
    if not positions:
        return content

    identifier_position = min(positions)
    headings = list(re.finditer(r"(?m)^#{2,6}\s", content))
    if not headings:
        return content

    section_start = 0
    section_end = len(content)
    for index, heading in enumerate(headings):
        if heading.start() <= identifier_position:
            section_start = heading.start()
            if index + 1 < len(headings):
                section_end = headings[index + 1].start()
        elif heading.start() > identifier_position:
            break
    return content[section_start:section_end].strip()


def build_context(results: Sequence[SearchResult]) -> str:
    """Format retrieved passages with stable source labels for the LLM prompt."""

    return "\n\n".join(
        f"[Source: {result.source}, chunk {result.chunk_index}]\n{result.content}"
        for result in results
    )


def has_relevant_context(
    results: Sequence[SearchResult],
    *,
    min_similarity: float = DEFAULT_MIN_SIMILARITY,
) -> bool:
    """Apply a transparent confidence gate before invoking the chat model."""

    if not -1.0 <= min_similarity <= 1.0:
        raise ValueError("min_similarity must be between -1 and 1")
    return bool(results and results[0].score >= min_similarity)


def build_grounded_messages(
    question: str,
    results: Sequence[SearchResult],
) -> list[dict[str, str]]:
    """Build the context-grounded prompt used by chat and evaluation."""

    return [
        {
            "role": "system",
            "content": (
                "You are a strict information extractor.\n"
                "1. Answer only the exact question using the context below.\n"
                "2. Copy the exact value or required action for the named code or item.\n"
                "3. Preserve all measurements, ranges, thresholds, and durations.\n"
                "4. Do not infer, generalize, or add advice.\n"
                f"5. If absent, respond exactly: \"{FALLBACK_MESSAGE}\"\n"
                "6. Keep the answer concise and use the user's language.\n\n"
                f"Context:\n{build_context(results)}"
            ),
        },
        {"role": "user", "content": question},
    ]
