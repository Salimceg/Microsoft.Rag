"""Repeatable Week 5 functional and performance evaluation for the RAG app."""

from __future__ import annotations

import json
import math
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence

from rag_pipeline import (
    DEFAULT_MIN_SIMILARITY,
    FALLBACK_MESSAGE,
    SQLiteVectorStore,
    build_grounded_messages,
    get_top_chunks,
    has_relevant_context,
)


VALID_CATEGORIES = {"answerable", "unanswerable", "edge_empty", "edge_general"}


@dataclass(frozen=True)
class EvaluationCase:
    id: str
    category: str
    query: str
    expected_sources: tuple[str, ...]
    expected_terms: tuple[str, ...]


@dataclass
class EvaluationResult:
    id: str
    category: str
    query: str
    passed: bool
    retrieval_hit: bool | None
    answer_term_hit: bool | None
    fallback_used: bool
    top_score: float | None
    retrieved_sources: list[str]
    retrieved_scores: list[float]
    retrieval_ms: float
    generation_ms: float
    total_ms: float
    answer: str
    error: str | None


def load_cases(path: str | Path) -> list[EvaluationCase]:
    raw_cases = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw_cases, list) or not raw_cases:
        raise ValueError("Evaluation case file must contain a non-empty JSON list")

    cases: list[EvaluationCase] = []
    seen_ids: set[str] = set()
    for raw in raw_cases:
        case_id = str(raw.get("id", "")).strip()
        category = str(raw.get("category", "")).strip()
        if not case_id or case_id in seen_ids:
            raise ValueError(f"Evaluation case ID is missing or duplicated: {case_id!r}")
        if category not in VALID_CATEGORIES:
            raise ValueError(f"Unknown evaluation category for {case_id}: {category}")
        seen_ids.add(case_id)
        cases.append(
            EvaluationCase(
                id=case_id,
                category=category,
                query=str(raw.get("query", "")),
                expected_sources=tuple(str(item) for item in raw.get("expected_sources", [])),
                expected_terms=tuple(str(item) for item in raw.get("expected_terms", [])),
            )
        )
    return cases


def _stream_answer(chat_client: object, messages: list[dict[str, str]]) -> str:
    parts: list[str] = []
    for chunk in chat_client.complete_streaming_chat(messages):  # type: ignore[attr-defined]
        choices = getattr(chunk, "choices", None)
        if not choices:
            continue
        content = choices[0].delta.content
        if content:
            parts.append(content)
    return "".join(parts).strip()


def _contains_expected_terms(answer: str, terms: Sequence[str]) -> bool:
    if not terms:
        return True
    normalized_answer = answer.casefold()
    return all(term.casefold() in normalized_answer for term in terms)


def _is_fallback(answer: str) -> bool:
    return FALLBACK_MESSAGE.casefold() in answer.casefold()


def evaluate_cases(
    cases: Sequence[EvaluationCase],
    store: SQLiteVectorStore,
    embedding_client: object,
    *,
    chat_client: object | None = None,
    top_k: int = 3,
    min_similarity: float = DEFAULT_MIN_SIMILARITY,
) -> list[EvaluationResult]:
    """Run retrieval-only or full RAG evaluation depending on ``chat_client``."""

    results: list[EvaluationResult] = []
    full_evaluation = chat_client is not None

    for case in cases:
        started = time.perf_counter()
        retrieval_started = time.perf_counter()
        try:
            chunks = get_top_chunks(
                case.query,
                store,
                embedding_client,
                top_k=top_k,
            )
            retrieval_ms = (time.perf_counter() - retrieval_started) * 1000
        except ValueError as error:
            total_ms = (time.perf_counter() - started) * 1000
            expected_empty_error = case.category == "edge_empty"
            results.append(
                EvaluationResult(
                    id=case.id,
                    category=case.category,
                    query=case.query,
                    passed=expected_empty_error,
                    retrieval_hit=None,
                    answer_term_hit=None,
                    fallback_used=False,
                    top_score=None,
                    retrieved_sources=[],
                    retrieved_scores=[],
                    retrieval_ms=total_ms,
                    generation_ms=0.0,
                    total_ms=total_ms,
                    answer="",
                    error=str(error),
                )
            )
            continue

        top_score = chunks[0].score if chunks else None
        relevant = has_relevant_context(chunks, min_similarity=min_similarity)
        retrieved_sources = [chunk.source for chunk in chunks]
        retrieval_hit = (
            any(source in retrieved_sources for source in case.expected_sources)
            if case.expected_sources
            else None
        )

        answer = ""
        generation_ms = 0.0
        if not relevant:
            answer = FALLBACK_MESSAGE
        elif full_evaluation:
            generation_started = time.perf_counter()
            answer = _stream_answer(
                chat_client,
                build_grounded_messages(case.query, chunks),
            )
            generation_ms = (time.perf_counter() - generation_started) * 1000

        fallback_used = _is_fallback(answer)
        answer_term_hit = (
            _contains_expected_terms(answer, case.expected_terms)
            if full_evaluation and case.expected_terms
            else None
        )

        if case.category == "answerable":
            passed = bool(relevant and retrieval_hit)
            if full_evaluation:
                passed = bool(passed and answer and not fallback_used and answer_term_hit)
        elif case.category == "unanswerable":
            passed = fallback_used
        elif case.category == "edge_general":
            passed = relevant and (not full_evaluation or bool(answer and not fallback_used))
        else:
            passed = False

        total_ms = (time.perf_counter() - started) * 1000
        results.append(
            EvaluationResult(
                id=case.id,
                category=case.category,
                query=case.query,
                passed=passed,
                retrieval_hit=retrieval_hit,
                answer_term_hit=answer_term_hit,
                fallback_used=fallback_used,
                top_score=top_score,
                retrieved_sources=retrieved_sources,
                retrieved_scores=[chunk.score for chunk in chunks],
                retrieval_ms=retrieval_ms,
                generation_ms=generation_ms,
                total_ms=total_ms,
                answer=answer,
                error=None,
            )
        )
    return results


def _average(values: Sequence[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def _percentile_95(values: Sequence[float]) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    return ordered[max(0, math.ceil(len(ordered) * 0.95) - 1)]


def summarize_results(results: Sequence[EvaluationResult]) -> dict[str, float | int]:
    answerable = [result for result in results if result.category == "answerable"]
    unanswerable = [result for result in results if result.category == "unanswerable"]
    generated = [result.generation_ms for result in results if result.generation_ms > 0]
    retrieval_times = [result.retrieval_ms for result in results]
    total_times = [result.total_ms for result in results]

    return {
        "total_cases": len(results),
        "passed_cases": sum(result.passed for result in results),
        "pass_rate_percent": round(
            100 * sum(result.passed for result in results) / len(results), 2
        )
        if results
        else 0.0,
        "answerable_source_hit_rate_percent": round(
            100 * sum(result.retrieval_hit is True for result in answerable) / len(answerable),
            2,
        )
        if answerable
        else 0.0,
        "unanswerable_fallback_rate_percent": round(
            100 * sum(result.fallback_used for result in unanswerable) / len(unanswerable),
            2,
        )
        if unanswerable
        else 0.0,
        "average_retrieval_ms": round(_average(retrieval_times), 2),
        "p95_retrieval_ms": round(_percentile_95(retrieval_times), 2),
        "average_generation_ms": round(_average(generated), 2),
        "p95_generation_ms": round(_percentile_95(generated), 2),
        "average_total_ms": round(_average(total_times), 2),
        "responses_over_3_seconds": sum(value > 3000 for value in total_times),
    }


def _escape_table(value: object) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def write_reports(
    results: Sequence[EvaluationResult],
    output_dir: str | Path,
    *,
    mode: str,
    top_k: int,
    min_similarity: float,
    embedding_model: str,
    chat_model: str | None,
) -> tuple[Path, Path]:
    output_path = Path(output_dir).expanduser().resolve()
    output_path.mkdir(parents=True, exist_ok=True)
    generated_utc = datetime.now(timezone.utc).isoformat()
    summary = summarize_results(results)
    payload = {
        "generated_utc": generated_utc,
        "mode": mode,
        "configuration": {
            "top_k": top_k,
            "min_similarity": min_similarity,
            "embedding_model": embedding_model,
            "chat_model": chat_model,
        },
        "summary": summary,
        "results": [asdict(result) for result in results],
    }

    json_path = output_path / "results.json"
    json_path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    lines = [
        "# Week 5 — System Testing & Evaluation Report",
        "",
        f"Generated (UTC): `{generated_utc}`  ",
        f"Mode: `{mode}`  ",
        f"Configuration: `top_k={top_k}`, `min_similarity={min_similarity:.2f}`, "
        f"embedding=`{embedding_model}`, chat=`{chat_model or 'not loaded'}`",
        "",
        "## Summary",
        "",
        "| Metric | Result |",
        "|---|---:|",
        f"| Passed cases | {summary['passed_cases']} / {summary['total_cases']} |",
        f"| Overall pass rate | {summary['pass_rate_percent']}% |",
        f"| Answerable source hit rate | {summary['answerable_source_hit_rate_percent']}% |",
        f"| Unanswerable fallback rate | {summary['unanswerable_fallback_rate_percent']}% |",
        f"| Average retrieval | {summary['average_retrieval_ms']} ms |",
        f"| P95 retrieval | {summary['p95_retrieval_ms']} ms |",
        f"| Average generation | {summary['average_generation_ms']} ms |",
        f"| P95 generation | {summary['p95_generation_ms']} ms |",
        f"| Responses over 3 seconds | {summary['responses_over_3_seconds']} |",
        "",
        "## Test Matrix",
        "",
        "| ID | Category | Pass | Top score | Top source | Retrieval | Generation |",
        "|---|---|:---:|---:|---|---:|---:|",
    ]
    for result in results:
        top_score = f"{result.top_score:.4f}" if result.top_score is not None else "—"
        top_source = result.retrieved_sources[0] if result.retrieved_sources else "—"
        lines.append(
            f"| {result.id} | {result.category} | {'PASS' if result.passed else 'FAIL'} | "
            f"{top_score} | {_escape_table(top_source)} | {result.retrieval_ms:.1f} ms | "
            f"{result.generation_ms:.1f} ms |"
        )

    lines.extend(["", "## Captured Outputs", ""])
    for result in results:
        lines.extend(
            [
                f"### {result.id} — {'PASS' if result.passed else 'FAIL'}",
                "",
                f"- Category: `{result.category}`",
                f"- Query: `{result.query or '<empty>'}`",
                f"- Retrieved: `{', '.join(result.retrieved_sources) or 'none'}`",
                f"- Error: `{result.error or 'none'}`",
                "",
                "**Answer**",
                "",
                result.answer or "_No answer generated in this evaluation mode._",
                "",
            ]
        )

    failed = [result.id for result in results if not result.passed]
    slow = [result.id for result in results if result.total_ms > 3000]
    lines.extend(
        [
            "## Findings & Final Adjustments",
            "",
            f"- Failed cases requiring review: {', '.join(failed) if failed else 'none'}.",
            f"- Responses over the 3-second target: {', '.join(slow) if slow else 'none'}.",
            "- Document embeddings remain cached in SQLite; only each query is embedded at runtime.",
            "- Out-of-scope queries are blocked by the similarity confidence gate before LLM invocation.",
            "- For larger datasets, replace brute-force scoring with a dedicated vector index.",
            "",
        ]
    )

    markdown_path = output_path / "report.md"
    markdown_path.write_text("\n".join(lines), encoding="utf-8")
    return json_path, markdown_path
