"""Command-line entry point for the local Foundry Local RAG application."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from rag_pipeline import (
    DEFAULT_MIN_SIMILARITY,
    FALLBACK_MESSAGE,
    SQLiteVectorStore,
    build_grounded_messages,
    get_top_chunks,
    has_relevant_context,
    ingest_directory,
)


PROJECT_ROOT = Path(__file__).resolve().parent
DEFAULT_DOCS_DIR = PROJECT_ROOT / "local-rag" / "docs"
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "rag.db"
DEFAULT_EMBEDDING_MODEL = "qwen3-embedding-0.6b"
DEFAULT_CHAT_MODEL = "qwen2.5-0.5b"
DEFAULT_CASES_PATH = PROJECT_ROOT / "evaluation" / "test_cases.json"
DEFAULT_REPORT_DIR = PROJECT_ROOT / "evaluation" / "latest"


def create_foundry_manager():
    from foundry_local_sdk import Configuration, FoundryLocalManager

    if FoundryLocalManager.instance is None:
        config = Configuration(app_name="foundry_local_rag")
        FoundryLocalManager.initialize(config)
    return FoundryLocalManager.instance


def load_model(manager, alias: str, purpose: str):
    print(f"{purpose} modeli hazırlanıyor: {alias}")
    model = manager.catalog.get_model(alias)
    progress_was_reported = False

    def report_progress(percent: float) -> None:
        nonlocal progress_was_reported
        progress_was_reported = True
        print(f"\rİndirme: %{percent:5.1f}", end="", flush=True)

    model.download(report_progress)
    if progress_was_reported:
        print()
    model.load()
    return model


def configure_chat_client(chat_client):
    """Use repeatable, concise generation settings for document Q&A."""

    chat_client.settings.temperature = 0.0
    chat_client.settings.random_seed = 42
    chat_client.settings.max_tokens = 256
    return chat_client


def command_ingest(args: argparse.Namespace) -> int:
    store = SQLiteVectorStore(args.db)
    manager = create_foundry_manager()
    embedding_model = load_model(manager, args.embedding_model, "Embedding")
    try:
        summary = ingest_directory(
            args.docs,
            store,
            embedding_model.get_embedding_client(),
            embedding_model=args.embedding_model,
            max_words=args.chunk_words,
            max_paragraphs=args.chunk_paragraphs,
            batch_size=args.batch_size,
        )
    finally:
        embedding_model.unload()

    print(
        f"Tamamlandı: {summary.document_count} belge, "
        f"{summary.chunk_count} parça, {summary.embedding_dimensions} boyut."
    )
    print(f"SQLite: {store.db_path}")
    return 0


def print_search_results(results) -> None:
    if not results:
        print("Eşleşen parça bulunamadı.")
        return
    for rank, result in enumerate(results, start=1):
        print(
            f"\n{rank}. {result.source} / parça {result.chunk_index} "
            f"(benzerlik: {result.score:.4f})"
        )
        print(result.content)


def command_search(args: argparse.Namespace) -> int:
    store = SQLiteVectorStore(args.db)
    if store.count() == 0:
        raise RuntimeError("Veritabanı boş. Önce `python3 main.py ingest` çalıştırın.")

    manager = create_foundry_manager()
    embedding_model = load_model(manager, args.embedding_model, "Embedding")
    try:
        results = get_top_chunks(
            args.query,
            store,
            embedding_model.get_embedding_client(),
            top_k=args.top_k,
        )
    finally:
        embedding_model.unload()
    print_search_results(results)
    return 0


def command_chat(args: argparse.Namespace) -> int:
    store = SQLiteVectorStore(args.db)
    if store.count() == 0:
        raise RuntimeError("Veritabanı boş. Önce `python3 main.py ingest` çalıştırın.")

    manager = create_foundry_manager()
    embedding_model = load_model(manager, args.embedding_model, "Embedding")
    chat_model = None
    try:
        chat_model = load_model(manager, args.chat_model, "Sohbet")
        embedding_client = embedding_model.get_embedding_client()
        chat_client = configure_chat_client(chat_model.get_chat_client())

        one_shot_question = args.question
        if one_shot_question is None:
            print('\nHazır. Çıkmak için "quit" yazın.')
        while True:
            question = (
                one_shot_question.strip()
                if one_shot_question is not None
                else input("\nSoru: ").strip()
            )
            if not question:
                if one_shot_question is not None:
                    raise ValueError("--question boş olamaz.")
                continue
            if question.lower() in {"quit", "exit", "q", "çıkış"}:
                break

            results = get_top_chunks(
                question,
                store,
                embedding_client,
                top_k=args.top_k,
            )
            if not has_relevant_context(results, min_similarity=args.min_score):
                print(f"\nYanıt: {FALLBACK_MESSAGE}")
                print("Kaynak: yeterince ilgili yerel bağlam bulunamadı.")
                if one_shot_question is not None:
                    break
                continue

            messages = build_grounded_messages(question, results)
            print("\nYanıt: ", end="", flush=True)
            for chunk in chat_client.complete_streaming_chat(messages):
                # The SDK can emit a final bookkeeping event without a choice.
                if not chunk.choices:
                    continue
                content = chunk.choices[0].delta.content
                if content:
                    print(content, end="", flush=True)
            print()
            print("\nGetirilen kaynaklar:")
            for result in results:
                print(f"- {result.source} (benzerlik: {result.score:.4f})")
            if one_shot_question is not None:
                break
    finally:
        if chat_model is not None:
            chat_model.unload()
        embedding_model.unload()
    return 0


def command_evaluate(args: argparse.Namespace) -> int:
    from rag_evaluation import evaluate_cases, load_cases, summarize_results, write_reports

    store = SQLiteVectorStore(args.db)
    if store.count() == 0:
        raise RuntimeError("Veritabanı boş. Önce `python3 main.py ingest` çalıştırın.")

    cases = load_cases(args.cases)
    manager = create_foundry_manager()
    embedding_model = load_model(manager, args.embedding_model, "Embedding")
    chat_model = None
    try:
        embedding_client = embedding_model.get_embedding_client()
        chat_client = None
        if not args.retrieval_only:
            chat_model = load_model(manager, args.chat_model, "Sohbet")
            chat_client = configure_chat_client(chat_model.get_chat_client())

        results = evaluate_cases(
            cases,
            store,
            embedding_client,
            chat_client=chat_client,
            top_k=args.top_k,
            min_similarity=args.min_score,
        )
    finally:
        if chat_model is not None:
            chat_model.unload()
        embedding_model.unload()

    mode = "retrieval-only" if args.retrieval_only else "full-rag"
    json_path, markdown_path = write_reports(
        results,
        args.output,
        mode=mode,
        top_k=args.top_k,
        min_similarity=args.min_score,
        embedding_model=args.embedding_model,
        chat_model=None if args.retrieval_only else args.chat_model,
    )
    summary = summarize_results(results)
    print(
        f"\nDeğerlendirme: {summary['passed_cases']}/{summary['total_cases']} geçti "
        f"(%{summary['pass_rate_percent']})."
    )
    print(f"Kaynak bulma başarısı: %{summary['answerable_source_hit_rate_percent']}")
    print(f"Fallback başarısı: %{summary['unanswerable_fallback_rate_percent']}")
    print(f"Rapor: {markdown_path}")
    print(f"Ham sonuçlar: {json_path}")
    if args.fail_on_error and summary["passed_cases"] != summary["total_cases"]:
        return 2
    return 0


def command_stats(args: argparse.Namespace) -> int:
    store = SQLiteVectorStore(args.db)
    sources = store.list_sources()
    metadata = store.metadata()
    print(f"SQLite: {store.db_path}")
    print(f"Belge: {len(sources)}")
    print(f"Parça: {store.count()}")
    if metadata.get("embedding_model"):
        print(f"Embedding modeli: {metadata['embedding_model']}")
        print(f"Vektör boyutu: {metadata.get('embedding_dimensions', 'bilinmiyor')}")
    for source, chunk_count in sources:
        print(f"- {source}: {chunk_count} parça")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Foundry Local + SQLite kullanan çevrimdışı RAG uygulaması"
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=DEFAULT_DB_PATH,
        help=f"SQLite dosyası (varsayılan: {DEFAULT_DB_PATH})",
    )
    parser.add_argument(
        "--embedding-model",
        default=DEFAULT_EMBEDDING_MODEL,
        help=f"Embedding model aliası (varsayılan: {DEFAULT_EMBEDDING_MODEL})",
    )

    subparsers = parser.add_subparsers(dest="command")

    ingest_parser = subparsers.add_parser("ingest", help="Belgeleri parçala ve SQLite'a yaz")
    ingest_parser.add_argument("--docs", type=Path, default=DEFAULT_DOCS_DIR)
    ingest_parser.add_argument("--chunk-words", type=int, default=220)
    ingest_parser.add_argument("--chunk-paragraphs", type=int, default=3)
    ingest_parser.add_argument("--batch-size", type=int, default=16)
    ingest_parser.set_defaults(handler=command_ingest)

    search_parser = subparsers.add_parser("search", help="Top-K retrieval sonucunu göster")
    search_parser.add_argument("query", help="Aranacak soru veya metin")
    search_parser.add_argument("--top-k", type=int, default=3)
    search_parser.set_defaults(handler=command_search)

    chat_parser = subparsers.add_parser("chat", help="Yerel RAG sohbetini başlat")
    chat_parser.add_argument("--top-k", type=int, default=3)
    chat_parser.add_argument("--min-score", type=float, default=DEFAULT_MIN_SIMILARITY)
    chat_parser.add_argument("--chat-model", default=DEFAULT_CHAT_MODEL)
    chat_parser.add_argument(
        "--question",
        help="Tek bir soruyu yanıtla ve etkileşimli moda girmeden çık",
    )
    chat_parser.set_defaults(handler=command_chat)

    evaluate_parser = subparsers.add_parser(
        "evaluate", help="Week 5 işlevsel ve performans testlerini çalıştır"
    )
    evaluate_parser.add_argument("--cases", type=Path, default=DEFAULT_CASES_PATH)
    evaluate_parser.add_argument("--output", type=Path, default=DEFAULT_REPORT_DIR)
    evaluate_parser.add_argument("--top-k", type=int, default=3)
    evaluate_parser.add_argument(
        "--min-score", type=float, default=DEFAULT_MIN_SIMILARITY
    )
    evaluate_parser.add_argument("--chat-model", default=DEFAULT_CHAT_MODEL)
    evaluate_parser.add_argument(
        "--retrieval-only",
        action="store_true",
        help="LLM yanıtı üretmeden retrieval ve fallback testlerini çalıştır",
    )
    evaluate_parser.add_argument(
        "--fail-on-error",
        action="store_true",
        help="Başarısız test varsa süreç kodunu 2 yap",
    )
    evaluate_parser.set_defaults(handler=command_evaluate)

    stats_parser = subparsers.add_parser("stats", help="SQLite indeksini doğrula")
    stats_parser.set_defaults(handler=command_stats)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not hasattr(args, "handler"):
        parser.print_help()
        return 0

    try:
        return args.handler(args)
    except (FileNotFoundError, RuntimeError, ValueError) as error:
        print(f"Hata: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
