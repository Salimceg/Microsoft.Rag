/**
 * Low-latency presentation profile.
 * Uses a small local model with less retrieved context and a short answer limit.
 */
process.env.RAG_MODEL ||= "qwen2.5-0.5b";
process.env.RAG_TOP_K ||= "2";
process.env.RAG_MIN_SCORE ||= "0.22";
process.env.RAG_COMPACT_MAX_TOKENS ||= "128";
process.env.RAG_FULL_MAX_TOKENS ||= "192";

await import("./server.js");
