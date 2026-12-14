# Does a second attempt improve a coding model's patch?

[Explore the recorded repairs](https://stelioszach.com/demos/forgerl/#transfer) · [Protocol](PROTOCOL.md) · [Full results](metrics.json) · [Reproduce the analysis](ANALYSIS.md)

On 24 newly authored tasks, the 14B model solved 18 on its first attempt. Six retries after failed public checks added one solution. The two smaller models gained none from conditional retries. Always accepting the second answer broke two previously correct patches across the three model sizes.

We tested **Qwen2.5-Coder Instruct** at [1.5B](https://huggingface.co/Qwen/Qwen2.5-Coder-1.5B-Instruct), [7B](https://huggingface.co/Qwen/Qwen2.5-Coder-7B-Instruct) and [14B](https://huggingface.co/Qwen/Qwen2.5-Coder-14B-Instruct). Each model saw the same contract, two files and two public examples. Only the service function could be replaced. The self-review prompt included the first answer, the number of public passes and the first failure category if any. The six withheld examples and reference implementation were absent from both prompts.

## Primary comparison

| Model | One call per task | Retry only on a failed check | Calls for retry policy | Always use revision | Calls for all revisions |
|---|---:|---:|---:|---:|---:|
| 1.5B | 4/24 | 4/24 | 44 | 3/24 | 48 |
| 7B | 14/24 | 14/24 | 34 | 13/24 | 48 |
| 14B | 18/24 | **19/24** | 30 | 19/24 | 48 |

- **A fix.** On [Raster Collapse](https://stelioszach.com/demos/forgerl/?cohort=primary&model=14B&strategy=retry&repair=raster-collapse#transfer-case), the revision removes cells whose accumulated reading is zero. It moved from 1/2 public and 5/6 hidden checks to 2/2 and 6/6.
- **A regression.** On [Counters Reset](https://stelioszach.com/demos/forgerl/?cohort=primary&model=7B&strategy=review&repair=counters-reset#transfer-case), the 7B model replaced a correct answer with one that failed a public check and two hidden checks. The 1.5B revision on Quoted Offsets introduced an import and was rejected.
- **A limitation.** Every public pass among the 144 primary answers was also a hidden pass. The initial six hidden checks per task did not change any primary binary classification. This set cannot establish the reliability of public checks. A retry that only replaces public failures cannot lose a complete solve by design.

There were 36 conditional retries across sizes. Ten changed the source, one fixed the task. For 14B the observed gain was 4.17 percentage points. The central 95% range over 10,000 paired resamples of the eight families was 0 to 12.5 points. There is one deterministic generation per condition, few related tasks and no independent population sample. Treat this range as sensitivity to task mix.

## Which model should take the second call?

A fitted selector uses only first-attempt public results and length features. Each fold trains on seven families and makes its decisions on the excluded eighth. Each alternative has a recorded answer, so this comparison can reuse actual outcomes. The study fits a one-step value estimate and leaves the language-model parameters frozen.

| Rule | Solved | Calls | Generated tokens |
|---|---:|---:|---:|
| Small first, then 14B on failure | 19/24 | 44 | 3,246 |
| Learned selector | 17/24 | 45 | 3,317 |
| Direct 14B with retry on failure | 19/24 | 30 | 2,258 |

Fixed escalation outperformed the learned selector on Paths Presence and Runs Pack. The selector replaced a correct answer in one case and retained a rejected answer in the other. It won no additional tasks relative to escalation. These numbers describe a replay and do not establish an inference-cost advantage. Computation per token depends on model size and batch size.

The [interactive policy replay](https://stelioszach.com/demos/forgerl/#routing) lets a reader change those two decisions using public signals. Keeping passing answers and escalating failed keeps to 14B gives 19/24 in 44 calls with 3,264 generated tokens. Both interventions were defined **after** observing the results. They were not part of the frozen protocol.

## Public algorithm diagnostic

Eight [adapted QuixBugs exercises](external/README.md) are reported separately. These public examples may have appeared in pretraining. First versus revised results were 4 → 3 at 1.5B, 6 → 7 at 7B and 7 → 7 at 14B. At 7B the same longest increasing subsequence patch passed public tests but failed a withheld test in both rounds. This is the only unique public pass that failed the original hidden suite across the two cohorts. No aggregate across cohorts is used for model selection.

## Audit trail

[Primary freeze](https://github.com/stelioszach03/forgerl/commit/ca8bcbb14462c2be1ca458f4361eaeb00a6cefe4) · [Diagnostic freeze](https://github.com/stelioszach03/forgerl/commit/085fdaff482394365dc510300923571ae0f73e8f) · [Model revisions](models.json) · [File digests](weights.json) · [Runtime](environment.json)

On December 14, 2026, all 32 reference submissions passed both splits and every starting implementation failed at least one example in each split. [Fixture checks](reference-checks.jsonl) record the source digests and outcomes. The 96 first answers were graded on public inputs only before creating the review prompts. We froze all 192 outputs before final grading. All 96 public feedback records match the public portions of the final grades. The files with withheld examples are now public for inspection. A future study must use other examples to make a new transfer claim.

The [generation program](generate.py) ran BF16 greedy decoding on one NVIDIA A100. Batches of up to six were formed within each cohort. We logged 36 batches, 79,903 input tokens and 15,249 generated tokens, with no 384-token cap hits. Summed generation time was 149.10 seconds, excluding model loading, data transfer and grading. The elapsed rental period was about eight minutes, with an estimated compute cost of $0.28 at $2.19 per hour. Billing can include other charges. The temporary instance was terminated.

Six candidate submissions were rejected for imports. The generic rejection is attached to the first example index by the grader. This is a source-level restriction, not a wrong answer for that input. Responses were extracted using the first fenced block, without edits. The [registrations](LOCK.sha256) and [external lock](EXTERNAL.sha256) pin the input hashes. The external batches restart at offset zero, as recorded.

## Verify without a model or network

Use Python 3.11+ with NumPy installed. From this directory run

~~~sh
python verify.py
python -m pytest -q test_analysis.py cases/test_fixtures.py
~~~

The verification program checks the input locks, reconstructs the exact model prompts, matches each [raw answer](candidates.jsonl) and extracted source to its [grade](grades.jsonl), refits the controller, repeats the resampling and rebuilds the browser artifact in memory. This offline check does not execute generated code.

Each candidate was graded separately on public and withheld checks by the [isolated grader](../../../scripts/grade_transfer.py). The grader requires an approved isolated execution environment. Treat candidate strings as untrusted source. The [viewer](../../../static/transfer.js) renders them as text, never as HTML or executable scripts.

## Supplemental stress pass

After the original assessment, a separate test author received only the public projection of the 24 new tasks. The author had no access to candidate code, grades, reference answers or the original hidden cases. The author produced nine more examples per task (216 total). All were distinct from the original eight inputs for their task. The trusted implementations passed all new cases in the isolated grader.

Of 144 primary answers, all 71 that solved their original tasks also passed all nine added examples for their task. This counts submissions, including unchanged revisions. The exercise adds tests to the same contracts. It is not an evaluation on 216 new tasks. The original metrics remain unchanged.

[New cases](stress/blind.json) · [Test authoring](stress/author.py) · [Supplemental grades](stress/stress-grades.jsonl) · [Check the counts](stress/audit.py)
