import { describe, it } from "node:test";
import assert from "node:assert/strict";
import { hasRelevantContext } from "../src/chatEngine.js";

describe("hasRelevantContext", () => {
  it("accepts a result at or above the configured confidence threshold", () => {
    assert.equal(hasRelevantContext([{ score: 0.22 }]), true);
  });

  it("rejects low-confidence and empty retrieval results", () => {
    assert.equal(hasRelevantContext([{ score: 0.19 }]), false);
    assert.equal(hasRelevantContext([]), false);
  });
});
