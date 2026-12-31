import test from "node:test";
import assert from "node:assert/strict";
import { selectEvidence } from "./select.mjs";

const log = "$ npm test\nFAIL\n\n$ git status\nclean\n\n$ npm test\nPASS";
test("latest run per command, preserving the order of retained blocks", () => {
  const result = selectEvidence({ mode: "logs", context: log });
  assert.equal(result.items.length, 3);
  assert.equal(result.items[0].reason, "Older run");
  assert.equal(result.output, "$ git status\nclean\n\n$ npm test\nPASS");
  assert.equal(result.canCopy, true);
});

test("pinning the first failure preserves it alongside the later pass", () => {
  const result = selectEvidence({ mode: "logs", context: log, pins: [0] });
  assert.equal(result.output, log);
  assert.equal(result.items[0].reason, "Pinned");
});

test("a fitting draft preserves spacing, with the prefix and question outside the cap", () => {
  const context = " Unnao\n\n\n  Lucknow ";
  const prefix = "Use the notes. ".repeat(30);
  const instruction = "Which cities?";
  const result = selectEvidence({ context, prefix, instruction, cap: Buffer.byteLength(context) });
  assert.equal(result.output, [prefix, context, instruction].join("\n\n"));
  assert.equal(result.used, Buffer.byteLength(context));
  assert.equal(result.canCopy, true);
});

test("an update and its context stay together even if this blocks copying", () => {
  const context = "The project deadline is May 5.\n\nCorrection: It moved to June 6.";
  const result = selectEvidence({ context, cap: 62 });
  assert.equal(result.requiredBytes, 63);
  assert.equal(result.canCopy, false);
  assert.match(result.notice, /exceeds the limit/);
  assert.equal(selectEvidence({ context, cap: 63 }).output, context);
});

test("repeated decisions are preserved in chronological order", () => {
  const context = "Blue cover.\n\nRed cover.\n\nBlue cover.";
  const result = selectEvidence({ context, limit: 1, safe: false });
  assert.equal(result.output, context);
  assert.equal(result.items[2].guard, "Latest repeat");
});

test("pins count UTF-8 bytes and the two LF separators", () => {
  const context = "हिंदी\n\nதமிழ்";
  const size = Buffer.byteLength(context);
  assert.ok(size > context.length);
  const request = { context, limit: 1, pins: [0, 1] };
  assert.equal(selectEvidence({ ...request, cap: size - 1 }).canCopy, false);
  assert.equal(selectEvidence({ ...request, cap: size }).used, size);
});

const sample = {
  question: "Which article?", threshold: 0.03125,
  chunks: [0.75, 0.8125, 0.6].map((score, id) => ({
    id, label: "Article " + id, body: "Text " + id, score,
  })),
};
test("the preview keeps three at exactly twice the fitted threshold", () => {
  const result = selectEvidence({ mode: "retrieved", sample });
  assert.equal(result.target, 3);
  assert.equal(result.kept.length, 3);
});

test("a clear lead keeps one, independent of the expected source", () => {
  const request = { ...sample, threshold: 0.02 };
  for (const expected of [0, 1, 2]) {
    const result = selectEvidence({ mode: "retrieved", sample: { ...request, expected } });
    assert.equal(result.output, "Article 1\nText 1\n\nWhich article?");
  }
});

test("editing a recorded question discards its recorded ranking", () => {
  const result = selectEvidence({ mode: "retrieved", sample, instruction: "A different question" });
  assert.equal(result.sample, null);
  assert.equal(result.local, true);
});

test("empty selection under an impossible log budget cannot be copied", () => {
  const result = selectEvidence({ mode: "logs", context: log, instruction: "Status?", cap: 1 });
  assert.equal(result.canCopy, false);
  assert.equal(result.kept.length, 0);
});
