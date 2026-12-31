// Extracted from the Shesh Labs Context & Evidence Lab at https://www.sheshlabs.com/budget.js
// The page supplies a draft via UI controls. This module passes it as plain data.
const enc = new TextEncoder();
const bytes = (text) => enc.encode(text).length;
const fmt = (n) => n.toLocaleString("en-US");
const join = (...parts) => parts.filter(Boolean).join("\n\n");

const stop = new Set(
  "the an a to on by and is of that for this it do can you in are at what how which about i with or".split(" "),
);
function words(s) {
  return new Set(
    (
      s
        .normalize("NFC")
        .toLowerCase()
        .match(/[\p{L}\p{N}\p{M}_]+/gu) || []
    ).filter((t) => !stop.has(t)),
  );
}

// These are conservative local signals, not a classifier of truth or relevance.
// Keep corrections with their context even when a pronoun has no lexical overlap.
const update = /\b(?:correction|corrected|actually|amend(?:ed|ment)|revis(?:e[ds]?|ion)|update[ds]?|supersede[ds]?|instead|overrid(?:e[sn]?|den)|rescheduled|postponed|cancelled|canceled|moved to|changed? (?:it |that )?(?:to|from)|replace[ds]?|disregard|ignore (?:the )?(?:above|previous|earlier)|no longer|scratch that|i meant|final (?:answer|version|decision)|now)\b|सुधार|संशोधन|बदलाव|बदल गया|திருத்தம்|மாற்றம்|ತಿದ್ದುಪಡಿ|ಬದಲಾವಣೆ|సవరణ|మార్పు/iu;
const constraint = /\b(?:no|not|never|without|cannot|except|unless|avoid|exclude|only|must|required|important|mandatory|always|deadline|due date|allerg(?:y|ic)|do not)\b|n['’]t\b|नहीं|मत करो|வேண்டாம்|ಬೇಡ|వద్దు/iu;
const fact = /[\p{N}\p{Sc}@]|\b(?:mon|tues?|wed(?:nes)?|thu(?:rs)?|fri|sat(?:ur)?|sun)day\b|\b(?:https?:\/\/|[A-Za-z_][\w.-]*\s*=)/iu;
const directive = /^(?:please )?(use|choose|select|pick|send|deliver|ship|reply|respond|write|set|prefer|include|remove)\b/i;
const cost = (rows) => rows.reduce((n, row) => n + row.size, 0) + 2 * Math.max(0, rows.length - 1);

function markUpdates(items) {
  const fields = new Map(), occurrences = new Map(), subjects = new Map();
  function mark(row, label) {
    if (row && (!row.guard || label === "Correction")) row.guard = label;
  }
  for (const row of items) {
    const normalized = row.body.normalize("NFC").trim().toLowerCase().replace(/\s+/gu, " ");
    const previous = items[row.i - 1];
    const correction = update.test(normalized);
    const restriction = constraint.test(normalized);
    if (correction || restriction) {
      mark(row, correction ? "Correction" : "Constraint");
      if (correction) mark(previous, "Context");
      // Also protect the last mention of each subject if other material intervenes.
      for (const term of row.terms) {
        if (term.length >= 4) mark(subjects.get(term), "Context");
      }
    }
    if (fact.test(normalized)) mark(row, "Key fact");
    // "The colour is blue" and "The colour is red", or "Use the blue cover"
    // and "Use the red cover". Bound the keys and store only the last occurrence.
    const field = normalized.match(/^(.{1,64}?)(?:\s+(?:is|was|will be|should be)\s+|\s*[:=])/u)?.[1];
    const tokens = normalized.match(/[\p{L}\p{M}\p{N}_]+/gu) || [];
    const keys = [];
    if (field) keys.push("field:" + field);
    const action = normalized.match(directive)?.[1];
    if (action) keys.push("directive:" + action);
    if (tokens.length >= 3) {
      keys.push("ends:" + tokens[0].slice(0, 48) + "/" + tokens.at(-1).slice(0, 48));
      keys.push("prefix:" + tokens[0].slice(0, 48) + "/" + tokens[1].slice(0, 48));
    }
    for (const key of keys) {
      const prior = fields.get(key);
      if (prior && prior.text !== row.text) {
        mark(prior, "Changed field");
        mark(row, "Changed field");
      }
      fields.set(key, row);
    }
    const prior = occurrences.get(normalized);
    if (prior && prior.i + 1 < row.i) {
      // Do not turn A → B → A into A → B by deduplicating the latest decision.
      mark(prior, "Earlier wording");
      mark(previous, "Context");
      mark(row, "Latest repeat");
    }
    occurrences.set(normalized, row);
    for (const term of row.terms) subjects.set(term, row);
  }
}

function evaluate(mode, draft) {
  const { prefix, instruction, context, pins, safe, limit, cap, record } = draft;
  const sample = record && record.context === context && instruction === record.item.question ? record.item : null;
  const logs = mode === "logs";
  const local = !sample && !logs;
  const terms = words(instruction);
  const groups = context.split(logs ? /\n[ \t]*\n+|\n(?=\$ )/u : /\n[ \t]*\n+/u).filter((part) => part.trim());
  const items = groups.map((text, i) => {
    const slot = sample?.chunks[i];
    // Ignore the preset's display label when scanning edited examples for facts.
    const body = record && !sample ? text.replace(/^Article \d+\n/, "") : text;
    const tokens = words(body);
    let hits = 0;
    for (const term of tokens) if (terms.has(term)) hits++;
    const cmd = logs && text.match(/^\$ ([^\n]+)/)?.[1];
    const score = slot?.score ?? hits / Math.max(1, terms.size);
    const title = slot?.label || text.split("\n", 1)[0].slice(0, 85);
    return { text, body, i, score, cmd, title, terms: tokens, size: bytes(text), pin: pins.has(i), reason: "", slot };
  });
  if (local) markUpdates(items);
  const guarded = local && draft.protect ? items.filter((x) => x.guard) : [];
  const keepAll = local && limit === "auto" && bytes(context) <= cap;
  const originalOrder = safe || keepAll || guarded.length > 0;
  const identical = new Set(), newest = new Set();
  for (const item of items) {
    item.required = item.pin || (draft.protect && !!item.guard);
    if (item.required) identical.add(item.text);
  }
  for (const item of logs ? items.slice().reverse() : items) {
    if (item.required) item.reason = item.pin ? "Pinned" : item.guard;
    else if (!keepAll && identical.has(item.text)) item.reason = "Duplicate";
    else if (item.cmd && newest.has(item.cmd)) item.reason = "Older run";
    if (item.cmd) newest.add(item.cmd);
    identical.add(item.text);
  }
  const ranked = items.filter((x) => !x.reason || x.required);
  ranked.sort((a, b) => (logs ? b.i - a.i : b.score - a.score || a.i - b.i));
  const gap = ranked.length > 1 ? ranked[0].score - ranked[1].score : 0;
  let target = ranked.length;
  let method = logs ? "Latest run per command" : "Local word matching";
  if (sample) {
    // Allow a margin around the study cutoff. Never consult the reference to select k.
    const threshold = 2 * sample.threshold;
    target = gap > threshold ? 1 : 3;
    method = limit === "auto"
      ? "E5 gap " + gap.toFixed(4) + (gap > threshold ? " > " : " ≤ ") + threshold.toFixed(4)
      : "Recorded E5 ranking";
  } else if (local && keepAll) method = "Full context fits";
  else if (local && !ranked[0]?.score) method = "No matching terms · input order";
  if (limit !== "auto") target = limit === "all" ? ranked.length : Number(limit);
  target = Math.min(target, ranked.length);
  const kept = ranked.filter((x) => x.required);
  const requiredBytes = cost(kept);
  let used = requiredBytes;
  for (const [index, entry] of ranked.entries()) {
    if (entry.required) continue;
    if (index >= target) {
      entry.reason = logs ? "Older block" : "Lower rank";
      continue;
    }
    const add = entry.size + (kept.length ? 2 : 0);
    if (used + add > cap) {
      entry.reason = "Over budget";
      continue;
    }
    kept.push(entry);
    used += add;
    entry.reason = "Kept";
  }
  if (originalOrder) kept.sort((a, b) => a.i - b.i);
  else kept.sort((a, b) => (logs ? b.i - a.i : b.score - a.score || a.i - b.i));
  // A fitting draft is byte-for-byte unchanged, including blank lines and indentation.
  const evidence = keepAll ? context : kept.map((row) => row.text).join("\n\n");
  used = bytes(evidence);
  const original = join(prefix, context, instruction), output = join(prefix, evidence, instruction);
  const reasons = new Map();
  for (const row of items)
    if (!row.required && row.reason !== "Kept") reasons.set(row.reason, (reasons.get(row.reason) || 0) + 1);
  const missingTop = ranked[0]?.reason === "Over budget";
  const notice =
    used > cap
      ? "Protected or pinned text exceeds the limit by " + fmt(used - cap) + " bytes. Copying is paused."
      : !items.length
        ? "Add context in blocks separated by a blank line."
        : !kept.length
          ? "No selected block fits. Raise the budget before copying."
          : missingTop
            ? "The highest-priority block was left out. Check the selection before copying."
            : "";
  return { items, kept, original, output, sample, reasons, notice, method, target, used,
    ranked, guarded, local, keepAll, originalOrder, requiredBytes };
}

/**
 * Select completed command outputs, notes or pre-scored passages.
 * The byte cap applies to evidence only. Check canCopy before using output.
 * For retrieval, pass a sample with question, threshold and chunks.
 */
export function selectEvidence({
  mode = "custom", prefix = "", instruction, context, cap = 512,
  pins = [], safe = true, protect = true, limit = "auto", sample,
} = {}) {
  if (!["custom", "logs", "retrieved"].includes(mode)) throw new TypeError("Unknown selection mode");
  if (!Number.isSafeInteger(cap) || cap < 0) throw new RangeError("Use a nonnegative byte cap");
  if (!["auto", "all", "1", "3"].includes(String(limit))) throw new RangeError("Use auto, all, 1 or 3");
  let record;
  if (mode === "retrieved") {
    if (!sample || !Array.isArray(sample.chunks) || typeof sample.question !== "string" ||
        !Number.isFinite(sample.threshold) || sample.threshold < 0 ||
        sample.chunks.some(c => !Number.isFinite(c.score) || typeof c.body !== "string" ||
          typeof c.label !== "string" || !c.label || /\n/.test(c.label) || /\n[ \t]*\n/.test(c.body))) {
      throw new TypeError("Supply a sample with question, threshold and single-block scored chunks");
    }
    const passages = sample.chunks.map(c => c.label + "\n" + c.body).join("\n\n");
    record = { item: sample, context: passages };
    context ??= passages;
    instruction ??= sample.question;
  }
  const result = evaluate(mode, {
    prefix, instruction: instruction ?? "", context: context ?? "", cap, pins: new Set(pins),
    safe, protect, limit: String(limit), record,
  });
  const { output, used, items, kept } = result;
  const canCopy = !!output.trim() && used <= cap && (!items.length || kept.length > 0);
  return { ...result, canCopy };
}
