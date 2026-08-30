from __future__ import annotations

import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from rag_pipeline import (
    EmbeddedChunk,
    FALLBACK_MESSAGE,
    SearchResult,
    SQLiteVectorStore,
    build_grounded_messages,
    chunk_text,
    cosine_similarity,
    get_top_chunks,
    has_relevant_context,
    ingest_directory,
)
from rag_evaluation import EvaluationCase, evaluate_cases, summarize_results
from main import build_parser, command_chat


class FakeEmbeddingClient:
    """Small deterministic embedding client used without loading Foundry Local."""

    vocabulary = ("alpha", "beta", "safety", "valve")

    def generate_embeddings(self, inputs: list[str]):
        data = []
        for index, text in enumerate(inputs):
            words = text.lower().split()
            vector = [float(words.count(term)) for term in self.vocabulary]
            data.append(SimpleNamespace(index=index, embedding=vector))
        return SimpleNamespace(data=data)


class FakeChatClient:
    def __init__(self):
        self.settings = SimpleNamespace()

    def complete_streaming_chat(self, messages):
        query = messages[-1]["content"]
        yield SimpleNamespace(
            choices=[SimpleNamespace(delta=SimpleNamespace(content=f"Alpha answer: {query}"))]
        )
        # Foundry Local can send a final event without a choice.
        yield SimpleNamespace(choices=[])


class CodeEmbeddingClient:
    def generate_embeddings(self, inputs: list[str]):
        return SimpleNamespace(
            data=[SimpleNamespace(index=index, embedding=[1.0, 0.0]) for index, _ in enumerate(inputs)]
        )


class ChunkingTests(unittest.TestCase):
    def test_chunk_text_is_paragraph_aware_and_removes_front_matter(self):
        text = """---
title: Demo
---
Alpha first paragraph.

Beta second paragraph.

Safety third paragraph.

Valve fourth paragraph.
"""
        chunks = chunk_text(
            text,
            max_words=20,
            max_paragraphs=2,
            overlap_paragraphs=1,
        )

        self.assertEqual(3, len(chunks))
        self.assertNotIn("title: Demo", " ".join(chunks))
        self.assertIn("Beta second paragraph.", chunks[0])
        self.assertIn("Beta second paragraph.", chunks[1])

    def test_cosine_similarity(self):
        self.assertAlmostEqual(1.0, cosine_similarity([1, 2], [1, 2]))
        self.assertEqual(0.0, cosine_similarity([1, 0], [0, 1]))


class SQLiteVectorStoreTests(unittest.TestCase):
    def test_store_returns_highest_cosine_match(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            store = SQLiteVectorStore(Path(temp_dir) / "rag.db")
            store.replace_all(
                [
                    EmbeddedChunk("alpha.md", 0, "alpha", (1.0, 0.0)),
                    EmbeddedChunk("beta.md", 0, "beta", (0.0, 1.0)),
                ],
                embedding_model="fake-model",
            )

            results = store.search([0.9, 0.1], top_k=1)

            self.assertEqual(2, store.count())
            self.assertEqual("alpha.md", results[0].source)
            self.assertGreater(results[0].score, 0.9)

    def test_ingestion_and_get_top_chunks(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            docs_dir = root / "docs"
            docs_dir.mkdir()
            (docs_dir / "alpha.md").write_text(
                "# Alpha\n\nAlpha safety guidance.", encoding="utf-8"
            )
            (docs_dir / "valve.txt").write_text(
                "Valve maintenance steps.", encoding="utf-8"
            )
            store = SQLiteVectorStore(root / "rag.db")
            client = FakeEmbeddingClient()

            summary = ingest_directory(
                docs_dir,
                store,
                client,
                embedding_model="fake-model",
            )
            results = get_top_chunks("alpha safety", store, client, top_k=1)

            self.assertEqual(2, summary.document_count)
            self.assertGreaterEqual(summary.chunk_count, 2)
            self.assertEqual(4, summary.embedding_dimensions)
            self.assertEqual("alpha.md", results[0].source)
            self.assertEqual("fake-model", store.metadata()["embedding_model"])

    def test_grounding_gate_and_prompt(self):
        result = SearchResult(
            source="alpha.md",
            chunk_index=0,
            content="Alpha safety guidance.",
            id=1,
            score=0.75,
        )

        self.assertTrue(has_relevant_context([result], min_similarity=0.5))
        self.assertFalse(has_relevant_context([result], min_similarity=0.8))
        messages = build_grounded_messages("What is alpha?", [result])
        self.assertIn("alpha.md", messages[0]["content"])
        self.assertIn(FALLBACK_MESSAGE, messages[0]["content"])

    def test_exact_identifier_reranks_semantic_candidates(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            store = SQLiteVectorStore(Path(temp_dir) / "rag.db")
            store.replace_all(
                [
                    EmbeddedChunk("faults.md", 0, "Code E01 sensor failure", (1.0, 0.0)),
                    EmbeddedChunk(
                        "faults.md",
                        1,
                        "### Code: E03\nCharge battery.\n\n"
                        "### Code: E04\nEvacuate immediately.\n\n"
                        "### Code: E05\nRun bump test.",
                        (0.8, 0.6),
                    ),
                ],
                embedding_model="fake-model",
            )

            results = get_top_chunks(
                "What action is required for E04?",
                store,
                CodeEmbeddingClient(),
                top_k=1,
            )

            self.assertEqual(1, results[0].chunk_index)
            self.assertIn("E04", results[0].content)
            self.assertNotIn("E03", results[0].content)
            self.assertNotIn("E05", results[0].content)


class EvaluationTests(unittest.TestCase):
    def test_answerable_unanswerable_and_empty_cases(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            store = SQLiteVectorStore(Path(temp_dir) / "rag.db")
            store.replace_all(
                [EmbeddedChunk("alpha.md", 0, "alpha guidance", (1.0, 0.0, 0.0, 0.0))],
                embedding_model="fake-model",
            )
            cases = [
                EvaluationCase("A01", "answerable", "alpha", ("alpha.md",), ("alpha",)),
                EvaluationCase("U01", "unanswerable", "unknown", (), ()),
                EvaluationCase("E01", "edge_empty", "", (), ()),
            ]

            results = evaluate_cases(
                cases,
                store,
                FakeEmbeddingClient(),
                chat_client=FakeChatClient(),
                min_similarity=0.5,
            )
            summary = summarize_results(results)

            self.assertTrue(all(result.passed for result in results))
            self.assertEqual(100.0, summary["answerable_source_hit_rate_percent"])
            self.assertEqual(100.0, summary["unanswerable_fallback_rate_percent"])


class CommandLineTests(unittest.TestCase):
    def test_chat_accepts_one_shot_question(self):
        args = build_parser().parse_args(
            ["chat", "--question", "What is the required action?"]
        )

        self.assertEqual("What is the required action?", args.question)
        self.assertEqual(3, args.top_k)

    def test_one_shot_chat_answers_once_without_reading_stdin(self):
        store = SimpleNamespace(count=lambda: 1)
        embedding_model = SimpleNamespace(
            get_embedding_client=lambda: FakeEmbeddingClient(),
            unload=lambda: None,
        )
        chat_model = SimpleNamespace(
            get_chat_client=lambda: FakeChatClient(),
            unload=lambda: None,
        )
        result = SearchResult(
            source="alpha.md",
            chunk_index=0,
            content="Alpha safety guidance.",
            id=1,
            score=0.9,
        )
        args = SimpleNamespace(
            db="unused.db",
            embedding_model="fake-embedding",
            chat_model="fake-chat",
            question="What is alpha?",
            top_k=3,
            min_score=0.5,
        )

        output = StringIO()
        with (
            patch("main.SQLiteVectorStore", return_value=store),
            patch("main.create_foundry_manager", return_value=object()),
            patch("main.load_model", side_effect=[embedding_model, chat_model]),
            patch("main.get_top_chunks", return_value=[result]),
            patch("builtins.input", side_effect=AssertionError("stdin was read")),
            redirect_stdout(output),
        ):
            exit_code = command_chat(args)

        self.assertEqual(0, exit_code)
        self.assertIn("Alpha answer:", output.getvalue())
        self.assertIn("alpha.md", output.getvalue())


if __name__ == "__main__":
    unittest.main()
