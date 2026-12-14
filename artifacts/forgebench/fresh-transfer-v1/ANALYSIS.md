# Offline analysis of the fresh repair study

[Protocol](PROTOCOL.md) · [Analysis code](analyze.py) · [Regression tests](test_analysis.py)

The primary question is whether retrying a repair after a failed public check increases the number of complete solutions. Every strategy is scored on the same 24 tasks. Review answers exist for every task, even when a strategy would have stopped. Choosing among those recorded alternatives is an offline simulation.

## Recalculate

Use Python 3.11 or newer and NumPy. The tests use pytest. The analysis reads JSON only. It neither executes model answers nor requires a model, network service, sandbox or GPU. Run these commands from the directory containing this file. Substitute the paths to the recorded generation and grading files.

```sh
python -m pytest -q test_analysis.py
python verify.py
```

- `--tasks` accepts the 24 locked primary tasks in order, or the same tasks followed by the eight external diagnostics. It also accepts the public projection from [project_public.py](project_public.py). Both task lists must match the checksummed versions. Group labels and lengths come from the locked task metadata.
- `--candidates` accepts a single concatenated JSONL file or the directory containing all six `{model}-{phase}.jsonl` files from [generate.py](generate.py). The file names use 1.5B, 7B and 14B and the phases first and review.
- `--grades` is the concatenated JSONL output of [grade_transfer.py](../../../scripts/grade_transfer.py) with `--split both`. All tasks and candidates must match exactly. A visible-only feedback file is insufficient.
- `--out` must be a new path. The report contains aggregate metrics, per-family counts and compact primary task decisions. It omits model text, examples, hidden expected values and individual hidden failure details.

The two cohorts ran in separate batches and each cohort starts at batch index zero. For the published logs containing all 32 tasks, concatenate the two locked task lists in this order, then pass the resulting file as `--tasks`.

```sh
python - <<'PY'
import json
from pathlib import Path
data = json.loads(Path("cases/tasks.json").read_bytes())
data += json.loads(Path("external/tasks.json").read_bytes())
with Path("combined-tasks.json").open("x") as out:
    json.dump(data, out, ensure_ascii=False)
PY
python analyze.py --tasks combined-tasks.json --candidates candidates.jsonl --grades grades.jsonl --out replay-metrics.json
cmp replay-metrics.json metrics.json
```

The script checks the protocol, task and revision metadata, candidate IDs, extraction of the source from the recorded answer, the SHA-256 of the graded source, batch membership and counts. These checks can expose missing records or a source mismatch. They cannot independently reproduce inference, authenticate the prompts from a tokenizer hash or validate a submitted grade by re-executing its code.

## Outcome and cost definitions

A solution must pass both visible and all six hidden cases. The grader counts input mutation, execution errors, time limits and rejected code as failures. A rejected or limited candidate remains in the denominator. An infrastructure failure aborts grading. For each model, `first`, `retry` and `review` represent these policies.

| Policy | Decision | Calls charged |
| --- | --- | --- |
| First | Use the original answer | One per task |
| Retry | Use the review only when the first answer failed a visible check | First plus each requested review |
| Review | Always replace the first answer with the review | Two per task, including unchanged reviews |
| Escalation | Start at 1.5B. On visible failure choose the direct 14B answer | One or two per task |
| Controller | Start at 1.5B. Choose one of four actions out of family | One or two per task |

- `solved` and `total` count tasks. `rate` is a fraction. `gained` and `lost` count paired changes from the same model's first answer. For escalation and controller the comparison is against the 1.5B first answer. `delta_pp` is 100 times net gains divided by the task count.
- A visible failure already prevents a complete solution. Retry and fixed escalation therefore **cannot lose a previously solved task by construction**. A review can break a prior solve if used unconditionally. `review_changes` counts corrections, regressions and unchanged solve status. Its `changed` field compares extracted source hashes, so whitespace differences can also count.
- `public_pass` counts selected answers passing both visible examples. `false_pass` counts those failing at least one hidden case. This is a count of tasks, with `public_pass` as the conditional denominator. A visible-only retry leaves every initial false pass untouched.
- `calls`, `input_tokens` and `output_tokens` sum the logged calls required by each strategy. A review's input includes the original response and public feedback. The independent 7B and 14B alternatives use direct answers. `limit_reached` counts charged calls reaching 384 output tokens. A stop token can coincide with the cap. `statuses` describes the final selected submissions.
- `research` counts every actual generation, including unused alternatives. It deduplicates the repeated duration within each model, phase and batch. This duration measures generation only. It excludes model loading, grading and data transfer. Call counts across different model sizes cannot determine compute cost or speed by themselves.

## Controller and separation of evidence

There are eight leave-one-family-out fits. Each uses 21 training tasks from seven families and selects actions for the three tasks of the eighth family. No external task participates in any fit. For the 1.5B first answer the five features are the public pass fraction, the indicator for both visible cases passing, logged output tokens, combined Unicode length of the two original Python files and Unicode length of the task contract. The last feature excludes system messages, code and examples.

For each fit, use the training means and population standard deviations only. A constant column uses scale one. For each action the training response is its binary complete-solution indicator minus 0.05 if a second call is needed. Let `X` be standardized training features, `Y` the four response columns and `m` their column means. The coefficient matrix solves `(XᵀX + I) B = Xᵀ(Y − m)`. The prediction on a held-out public feature vector is `m + x B`. This corresponds to a sum-of-squares ridge penalty of one and an unpenalized intercept.

Pick the largest predicted reward, taking the first action within 1e-12 of the maximum to accommodate numeric ties. The order is keep, small self-review, direct 7B and direct 14B. Held-out hidden labels are used only for subsequent scoring of that family. The script uses neither the alternative models' public scores nor their answer lengths as test-time features. The tests perturb held-out outcomes, check independence from other test rows, compare the ridge fit with an independent augmented least-squares calculation and verify that adding the external cohort leaves all primary outputs unchanged.

## Paired sensitivity and reporting scope

For each primary comparison, form a per-task difference of binary outcomes. Sort the eight family names lexically and use NumPy's `default_rng(73)` to sample eight complete families with replacement for each of 10,000 draws. Use one shared draw matrix across policies. Each sampled family contributes its three paired outcomes together. Sort the differences in percentage points and use ranks 250 and 9,750 (one-based) for `sensitivity_pp`.

This calculation holds predictions, fitted actions and training seeds fixed. It describes variation across the available families. With eight clusters, overlapping training folds and a single task suite, these ranges cannot establish general superiority or characterize uncertainty from refitting. The primary comparisons are the three visible-triggered retries. The other policies provide context. The optional `external` section contains only separate direct and unconditional review summaries for the adapted QuixBugs tasks, which may have appeared in pretraining. No combined ranking is computed.
