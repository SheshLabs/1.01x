# Evidence selection

A coding agent runs a test, changes a file and runs the test again. Which outputs should its next model call include? [`select.mjs`](./select.mjs) packages the selection logic from the [Context & Evidence Lab](https://www.sheshlabs.com/1-01x#demo) as a standalone JavaScript module. It works on completed calls. Leaving an old result out of context saves no tool calls.

## Try it offline

With Node.js 22 or newer, run these from the repository root. No packages, credentials or models are required.

```sh
node --test evidence/select.test.mjs
node evidence/benchmark.mjs
```

Save this as `example.mjs` at the repository root and run `node example.mjs`.

```js
import { selectEvidence } from "./evidence/select.mjs";

const result = selectEvidence({
  mode: "logs",
  context: "$ npm test\nFAIL\n\n$ git status\nclean\n\n$ npm test\nPASS",
  instruction: "What is the latest test result?",
  cap: 128,
});

console.log(result.kept.map(block => block.i)); // [1, 2]
if (result.canCopy) console.log(result.output);
else console.warn(result.notice);
```

- `logs` keeps the latest output per command. Set `pins: [0]` to retain the first failure as well. Indices start at zero.
- `custom` splits notes at blank lines and uses word overlap. Heuristics protect likely corrections, constraints and changed fields. Check the result before relying on it.
- `retrieved` uses a recorded `sample` with a `question`, `threshold` and pre-scored `chunks`. [The tests](./select.test.mjs) include an example.

The cap counts UTF-8 bytes of evidence and separators. The fixed prefix and final question sit outside the budget. Protected blocks can exceed the cap. In that case the preview still shows them and `canCopy` is false.

## Replay the retrieval study

[`benchmark.mjs`](./benchmark.mjs) refits five held-out thresholds from [saved score gaps](./per-query.csv), checks each routing decision and recomputes source retention and byte totals. The custom IndicQA task used 200 questions per language in Hindi, Kannada, Tamil and Telugu.

| Rule | Paired source retained | Evidence bytes |
| --- | ---: | ---: |
| One passage | 617 / 800 | 831,328 |
| Adaptive | 708 / 800 | 1,614,614 |
| Three passages | 718 / 800 | 2,480,015 |

Adaptive selection sent **34.9% fewer bytes** than always sending three passages. It missed ten more paired sources. The 1.25 percentage point loss exceeded the one-point target. The study measured source retention and evidence size. It did not test generated answers or inference cost.

The study kept one passage when the leading score gap exceeded the fitted threshold. The current browser preview uses twice that threshold as a margin and applies a separate byte cap. The replay follows the study. It also checks the same 25 translated questions against pools of 8 and 30 human rights articles.

[Study and methods](https://www.sheshlabs.com/adaptive-budget) · [Full Python pipeline and saved rankings (ZIP)](https://www.sheshlabs.com/adaptive-budget-v1.zip) · [Browser source](https://www.sheshlabs.com/budget.js)

## Data credits

`per-query.csv` is the unmodified results table from Shesh Labs’ adaptive evidence budget v1 archive. The benchmark derives retrieval scores and source IDs from [AI4Bharat IndicQA](https://huggingface.co/datasets/ai4bharat/IndicQA/tree/d7e91454f5c8a85b82e2549453521a2b7a185c44/data) ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)) and uses the [UDHR translation collection](https://github.com/eric-muller/udhr/tree/main/data/udhr) for a separate transfer test. Scores came from [multilingual E5-small](https://huggingface.co/Xenova/multilingual-e5-small/tree/761b726dd34fb83930e26aab4e9ac3899aa1fa78).
