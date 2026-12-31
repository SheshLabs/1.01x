// Offline replay of the published adaptive-budget-v1 decisions, using saved gaps.
// Does not run the embedding model. See README.md for the full ranking pipeline.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const csv = readFileSync(new URL("./per-query.csv", import.meta.url), "utf8").trim();
// This particular release has unquoted numeric fields and simple identifiers.
assert.ok(!csv.includes('"'), "Expected the original unquoted per-query.csv");
const [header, ...lines] = csv.split(/\r?\n/);
const columns = header.split(",");
const rows = lines.map(line => {
  const values = line.split(",");
  assert.equal(values.length, columns.length);
  return Object.fromEntries(columns.map((name, i) => [
    name, ["lang", "qid", "source"].includes(name) ? values[i] : Number(values[i]),
  ]));
});
const train = rows.filter(r => r.pool === 200);
assert.equal(rows.length, 850);
assert.equal(train.length, 800);
assert.equal(new Set(train.map(r => r.source)).size, 800);

// Python reference: adaptive_budget.py in adaptive-budget-v1.zip.
// Fit on the other four folds. Fold 0 transfers the all-IndicQA rule to UDHR.
const thresholds = new Map();
for (const fold of [1, 2, 3, 4, 5, 0]) {
  const calibration = train.filter(r => r.fold !== fold);
  assert.equal(calibration.length, fold === 0 ? 800 : 640);
  const atRisk = calibration.filter(r => r.rank === 2 || r.rank === 3)
    .map(r => r.gap).sort((a, b) => b - a);
  thresholds.set(fold, atRisk[Math.floor(calibration.length / 100)] ?? 0);
}
for (const r of rows) {
  const threshold = thresholds.get(r.fold);
  assert.equal(threshold, r.threshold);
  const k = r.gap > threshold ? 1 : 3;
  assert.equal(k, r.k);
  assert.equal(Number(r.rank === 1), r.top1);
  assert.equal(Number(r.rank <= 3), r.kept_three);
  assert.equal(Number(r.rank <= k), r.kept_adaptive);
  assert.equal(k === 1 ? r.bytes_one : r.bytes_three, r.bytes_adaptive);
  assert.equal(k === 1 ? r.answer_one : r.answer_three, r.answer_adaptive);
}

const summaries = [];
for (const [pool, name, expected] of [
  [200, "IndicQA", [800, 422, 617, 708, 718, 831328, 1614614, 2480015]],
  [8, "UDHR-8", [25, 16, 21, 23, 25, 8252, 16294, 27296]],
  [30, "UDHR-30", [25, 4, 12, 18, 18, 15580, 43580, 50564]],
]) {
  const group = rows.filter(r => r.pool === pool);
  const sum = key => group.reduce((n, r) => n + r[key], 0);
  const one = group.filter(r => r.k === 1).length;
  assert.deepEqual([group.length, one, sum("top1"), sum("kept_adaptive"), sum("kept_three"),
    sum("bytes_one"), sum("bytes_adaptive"), sum("bytes_three")], expected);
  for (const policy of ["one", "adaptive", "three"]) {
    summaries.push({
      dataset: name, policy, questions: group.length,
      retained: sum(policy === "one" ? "top1" : "kept_" + policy),
      evidenceBytes: sum("bytes_" + policy),
    });
  }
}
console.table(summaries);
const [, adaptive, three] = summaries;
const saved = 100 * (1 - adaptive.evidenceBytes / three.evidenceBytes);
const misses = three.retained - adaptive.retained;
console.log(`IndicQA vs always three: ${saved.toFixed(1)}% fewer evidence bytes, ${misses} additional source misses.`);
