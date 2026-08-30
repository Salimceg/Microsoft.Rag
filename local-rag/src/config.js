// Application configuration – all paths relative to project root
import { fileURLToPath } from "url";
import path from "path";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, "..");

function positiveIntegerFromEnv(name, fallback) {
  const value = Number.parseInt(process.env[name] ?? "", 10);
  return Number.isInteger(value) && value > 0 ? value : fallback;
}

function scoreFromEnv(name, fallback) {
  const value = Number.parseFloat(process.env[name] ?? "");
  return Number.isFinite(value) && value >= 0 && value <= 1 ? value : fallback;
}

export const config = {
  // Model
  model: process.env.RAG_MODEL || "phi-3.5-mini",

  // RAG
  docsDir: path.join(ROOT, "docs"),
  dbPath: path.join(ROOT, "data", "rag.db"),
  chunkSize: 200,       // tokens (approx) – kept small for NPU compatibility
  chunkOverlap: 25,     // tokens overlap between chunks
  topK: positiveIntegerFromEnv("RAG_TOP_K", 3),
  minScore: scoreFromEnv("RAG_MIN_SCORE", 0.22),

  // Generation limits. Presentation mode overrides these with smaller values.
  compactMaxTokens: positiveIntegerFromEnv("RAG_COMPACT_MAX_TOKENS", 256),
  fullMaxTokens: positiveIntegerFromEnv("RAG_FULL_MAX_TOKENS", 512),

  // Server
  port: 3000,
  host: "127.0.0.1",

  // UI
  publicDir: path.join(ROOT, "public"),
};
