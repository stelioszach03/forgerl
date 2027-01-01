# ForgeRL

[**Explore ForgeRL**](https://stelioszach.com/demos/forgerl/) · [New repair study](artifacts/forgebench/fresh-transfer-v1/) · [Inspect a successful revision](https://stelioszach.com/demos/forgerl/?model=14B&repair=raster-collapse#transfer-case) · [Reproduce the counts](artifacts/forgebench/fresh-transfer-v1/ANALYSIS.md)

When should a coding agent keep its first patch, try again or ask a larger model? ForgeRL records the code, tests and decisions behind each answer.

## Interactive companion

**[Plan a repair queue](https://stelioszach.com/projects/forgerl/)** · [Run locally](https://github.com/stelioszach03/stelioszach-portfolio/tree/main/research/projects#reproduce)

Set separate limits on total calls and calls to the 14B model. Compare 36 recorded routes and inspect which stage recovered each solution.

[Explore the comparison](https://stelioszach.com/lab/forge/) · [Reproduce the analysis](https://github.com/stelioszach03/stelioszach-portfolio/tree/main/research/lab/paired)

Two call orders solved the same 19 of 24 authored tasks in offline replay. The 30-call route used four more 14B calls than the 44-call route. Compare them under different assumed prices. This analysis uses recorded replies.

**[Hold out a task family](https://stelioszach.com/lab/forge/#extension)** · [Analysis and tests](https://github.com/stelioszach03/stelioszach-portfolio/tree/101ec78153cf15212ee89d3eff28790cf9def36d/research/lab/robust/systems)

Choosing a fallback from the other seven families solved 18 of 24 tasks in 30 calls. Each fixed fallback solved 19 in 30 calls, recovering different tasks. The family breakdown shows where the selection rule failed.

## December 2026 · Does a second attempt help?

We recorded **192 answers** across three model sizes, 24 newly authored tasks and eight separate public exercises. On the 24 new tasks, 14B improved from 18 to 19 solves with six retries. Always replacing the first answer broke a correct solution for each smaller model. The learned action selector solved 17 tasks and simple escalation solved 19.

A separate test author prepared 216 additional cases without seeing the candidate answers. All 71 initially successful primary submissions passed those additional checks. No claim extends to unrestricted work in large codebases.

## ForgeBench · Routing policies and repair traces

The earlier pilot covers 162 episodes across 27 tasks. Its follow-up recorded 1,296 attempts on the same catalog. The dashboard keeps these studies separate from the new repair tasks.

[Project timeline](TIMELINE.md) · [Portfolio](https://stelioszach.com/projects/#forgerl)

[Policy dashboard](https://stelioszach.com/demos/forgerl/#studies) · [ForgeBench protocol](docs/forgebench/PROTOCOL.md) · [Task catalog](docs/forgebench/CATALOG.md) · [Operations](docs/forgebench/OPERATIONS.md) · [v0.1 pilot](docs/PILOT_FINDINGS.md)

[Compare two repairs on one task](https://stelioszach.com/demos/forgerl/?version=v0.3-pilot1&task=edit_distance-repair-2&run=bf3d0fe898ac434ebc3e988b3d88986d&compare=272a9d1f1a6240bdba5399a7a3fca08b&file=service.py#compare-runs) · [Explore the VERIFY follow-up](https://stelioszach.com/demos/forgerl/#verification-study)

Both recordings pass the original and supplemental public tests. One passes five of six hidden tests and the other passes all six. The explorer puts their final code, decisions, cost and latency side by side. Select another task or policy, then use **Copy link** to share the exact comparison. Reading recorded evidence uses no inference credits.

| Research status | Evidence |
| --- | --- |
| Policy replication | September 25, 2026 · [exposed-catalog replication / VERIFY ablation](artifacts/forgebench/exposed-replication-v1/RESULTS.md) |
| Native explorer catalogs | v0.3 transfer pilot · 27 tasks / 9 families; separately preserved v0.2 · 50 scenarios / 10 families |
| Latest pilot evaluation | Complete · 162/162 episodes, 24 new authored tasks + 3 licensed source-derived tasks, six policies |
| Latest replication | 1,296/1,296 attempted, four provider failures retained; all 27 tasks were previously exposed |
| Preserved v0.2 evaluation | Complete · 300/300 evaluation episodes and 180/180 training episodes |
| Models in the v0.2 protocol | GPT-OSS-20B and GPT-OSS-120B through a pinned OpenRouter provider |
| Stable public software | [v0.2.1](https://github.com/stelioszach03/forgerl/releases/tag/v0.2.1); new pilot evidence is published separately |

ForgeRL asks when a bounded coding agent should retry, repair, escalate to another model, roll back an edit, or stop. ForgeBench is its versioned task suite. The research pipeline collects actual model proposals and isolated test results; the public product lets readers inspect the stored evidence without spending API credits.

This is a research engineering project, not a claim of a new state-of-the-art routing algorithm or proven long-horizon autonomy. The hosted language-model weights remain unchanged. A separate tabular fitted-Q controller learns from training trajectories.

## Completed prospective transfer pilot

The [frozen v0.3 pilot protocol](docs/forgebench/V03_PILOT_PROTOCOL.md) was committed
before 162 real model episodes. Six new authored test families contribute 18
primary tasks per policy; validation and the three Boltons source-derived mutation
tasks are reported separately. Old inspected families are development material.
Every policy shares the same supplemental VERIFY rule; it is not learned.

| Primary test policy | Solved / attempted | Mean accounted API cost/task |
| --- | ---: | ---: |
| Strong only | 16/18 | $0.000263 |
| Cheap only | 15/18 | $0.000137 |
| Escalate on failure | 16/18 | $0.000100 |
| Hand-written router | 15/18 | $0.000140 |
| Fitted-Q transfer | 16/18 | $0.000194 |
| Supervised observed-return baseline | 17/18 | $0.000124 |

One seed and six small authored families do not establish general superiority.
The simpler baseline's one-task margin is preserved as observed, not advertised
as a proven advantage. Additional public checks missed 12 failing final candidates
in the primary split; their limitations remain visible. All outcomes and the
$0.030646 shared-ledger pilot delta are retained, including uncertain reserves.

[Technical report PDF](artifacts/forgebench/v0.3-pilot1/report/pilot-report.pdf) ·
[Results and figures](artifacts/forgebench/v0.3-pilot1/report/pilot-report.md) ·
[Full recorded study](artifacts/forgebench/v0.3-pilot1/study) ·
[Machine-readable analysis](artifacts/forgebench/v0.3-pilot1/analysis/analysis.json).
The native explorer opens the v0.3 pilot and keeps v0.2 available in its study
selector. **Inspect a real repair** and **See a verification miss** open actual
recorded runs; replay makes no model requests. Primary, validation and
source-derived samples stay separate. The
pilot report is a technical artifact, not a peer-reviewed paper or submitted
preprint. The broader v0.3 research backlog remains distinct from this pilot.

Reproduce its analysis without a model key or paid calls (Python 3.12):

```sh
python -m pip install -r requirements-report.txt
python scripts/analyze_pilot_forgebench.py artifacts/forgebench/v0.3-pilot1/study --output /tmp/forge-pilot-analysis-new
python scripts/report_pilot_forgebench.py artifacts/forgebench/v0.3-pilot1/study --output /tmp/forge-pilot-report-new --pdf
```

Choose fresh output directories; neither command reruns inference or changes the
recorded study. The analysis-only terminal-label clarification is disclosed in
the report and preserves every original all-action metric.

The completed v0.2 held-out test summary recorded 24/30 strong-only successes, 27/30 cheap-only, 26/30 escalate-on-failure, 27/30 hand-written-router and 25/30 adaptive-router successes. These are descriptive results from two held-out families; provider failures and related task variants remain in the denominator, and the report makes no broad superiority claim.

## Exposed-catalog replication and VERIFY ablation

The [frozen follow-up](docs/forgebench/EXPOSED_REPLICATION_PROTOCOL.md) ran all 27 previously inspected v0.3 tasks over four requested seeds, six policies and VERIFY off/on, for 1,296 attempts. The [verified report](artifacts/forgebench/exposed-replication-v1/RESULTS.md) preserves four provider failures and $0.257867 in conservative model-use accounting. On the original primary slice, strong-only solved 131/144 attempts at $0.028803 total accounted cost, versus 128/144 at $0.036398 for fitted-Q adaptive routing. VERIFY on and off each solved 372/432 primary attempts overall. These findings **do not support a cost-quality advantage for the learned router or a broad VERIFY benefit on this exposed catalog**. They do not replace the separate prospective v0.3 pilot or establish new-task generalization.

[Success-versus-cost figure](artifacts/forgebench/exposed-replication-v1/analysis/success-vs-cost.png) · [derived policy data](artifacts/forgebench/exposed-replication-v1/analysis/policy-summary.csv) · [offline analysis code](scripts/analyze_exposed_replication.py). Complete event trajectories remain private pending a separate release review; the published tables contain no prompts or patches.

### Does a learned selector justify its cost?

A [whole-family holdout study](artifacts/forgebench/policy-holdout-v1) used original source and problem features to select among six policies. At a predicted $0.000150 per episode, it solved 121/144 at $0.021233. A training-fold fixed policy solved 120/144 at $0.019612. The hand-written router alone matched the learned selector at lower cost. All tasks were previously exposed.

### Can earlier failures guide code review?

The [offline verification review](artifacts/forgebench/verification-review-v1) reconstructs 428 final public passes with known grades among 432 primary VERIFY-on attempts. Of these, 58 failed hidden tests. A rule based on earlier misses on related task variants would have flagged all 58 along with 155 passing candidates. This is a retrospective workload estimate on familiar tasks. The study did not test whether reviewers would repair those failures.

Run `python scripts/audit_verification.py` to recompute the [task table](artifacts/forgebench/verification-review-v1/tasks.csv) and [interactive report data](static/verification.json) using only public inputs and Python's standard library.

## Stable v0.2 suite

- **50 authored scenarios:** bug fixing, multi-file changes, features, behavioral refactoring, failing tests and multi-requirement stress tasks. Ten related families have fixed family-disjoint training/validation/test splits of 30/10/10.
- **Five policies:** strong-only, cheap-only, cheap-to-strong after failure, a hand-written router, and an offline learned router with explicit fallback on unsupported states.
- **Observable trajectories:** task and provider prompts, supplied files, actual harness tool calls, proposed patches, visible tests, errors, retries, model changes, rollback and final hidden grading. No private model reasoning is recorded.
- **Measured outcomes:** success, hidden-test pass rate, accounted cost, tokens, latency, tool calls, attempts, visible regressions, success after repair, escalation and a clearly labeled reference-scope edit proxy.
- **Inspectable product:** responsive leaderboard, cost/success plot, task explorer, source/diff/test views, downloadable complete runs and a separate v0.1 archive.
- **Reproducible artifacts:** frozen task/configuration/source/image hashes, per-seed controllers, original trajectories, CSV exports, scientific figures and report-generation scripts.

All 50 starter/reference fixture pairs have been checked in real rootless Docker: every starter exposes a visible failure, and each reference passes both visible and hidden checks. The [verification receipt](evidence/forgebench-catalog-verification.json) records those checks; fixture verification is **not** a model benchmark score.

## Read the evidence correctly

The current suite comprises **50 scenarios in 10 miniature repositories**, not 50 independent production repositories. Five variants share each family. A `long_horizon` tag means a small integrated task with multiple requirements; it does not demonstrate hours of autonomous work. Refactoring is checked behaviorally, without proving maintainability.

Hidden tests are withheld from model prompts and run only after routing ends. Their definitions are released with the source for reproducibility, so they are not a permanently private or contamination-resistant test set. Public test passes are never substituted for hidden-test success.

The v0.2 protocol freezes each controller before prospective evaluation. Validation does not tune its parameters; test results do not choose a favorable seed. Failed calls, uncertain charges, partial coverage and unmeasured values remain visible. Repeated seeds do not create new independent task families. With only two held-out families, the report does not assert a population-level confidence interval or broad superiority.

The archived v0.1 pilot recorded **11/18 held-out successes for its learned controller versus 18/18 for deliberate-only**, on six unique tasks across three seeds. That negative finding is preserved. V0.1 and v0.2 results are different experiments and must not be pooled.

## Research and public serving are separate

```text
Operator-run research
  frozen protocol → hosted model API → proposed edits
                       │                    │
               durable spend ledger   restricted executor broker
                                            │
                                 disposable rootless Docker
                                 no network / no host mounts
                                            │
                          actual trajectories + final grading
                                            │
                           immutable CSV / JSONL / figures
                                            │
Public VPS 24/7: Nginx → read-only FastAPI → evidence dashboard
```

The default public explorer cannot start inference, accept repository uploads or invoke a shell. An optional, disabled-by-default [curated live trial](docs/RECRUITER_DEMO.md) uses a separate private worker for one fixed task and one model request, with persistent $0.05/day and $1/month public allowances inside the original lifetime caps. It is separate from every benchmark result. The public API receives no model credential, ledger access or executor socket. There is no permanently allocated GPU. OpenRouter controlled runs pin the provider endpoint and quantization and disable fallback; the development `:floor` profile is a separate treatment. Provider checkpoint revisions remain unspecified when the service does not expose them.

Limits are enforced at the provider key, persistent ledger, study and episode levels. Default episodes allow at most six model calls, ten routing decisions, two repeat actions, three invalid candidates and a conservative 100,000-token bound. Existing charges survive restarts. Credit purchase fees are not included in per-call inference accounting. There is no automatic budget reset.

Container isolation is the execution boundary; AST screening is additional validation. A container shares the host kernel and is not a microVM. Only curated, bounded pure-Python module collections are supported. See [architecture](ARCHITECTURE.md).

## Reproduce without spending

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.lock
python -m pip install --no-deps -e .
python -m pytest -q
npm ci --ignore-scripts
npm run test:frontend
python scripts/forgebench.py --seed 17
```

The final command prints the complete plan without reading credentials or starting inference. To run real container checks:

```sh
docker build -t forgerl-sandbox:v2 sandbox
FORGERL_SANDBOX_IMAGE=forgerl-sandbox:v2 \
FORGERL_RUN_DOCKER_TESTS=1 FORGERL_DOCKER_TESTS=1 python -m pytest -q
```

Preview the read-only dashboard:

```sh
FORGERL_PUBLIC_INFERENCE=0 FORGERL_WORKER=0 \
  python -m uvicorn forgerl.app:app --host 127.0.0.1 --port 8000
```

Paid research is deliberately explicit and uses an **existing** durable ledger. Follow [the protocol](docs/forgebench/PROTOCOL.md) and [operations](docs/forgebench/OPERATIONS.md) rather than creating a fresh budget database or copying keys into a command.

```sh
python scripts/aggregate_forgebench.py \
  --study 17=artifacts/forgebench/studies/seed17 \
  --study 29=artifacts/forgebench/studies/seed29 \
  --study 43=artifacts/forgebench/studies/seed43 \
  --output artifacts/forgebench/v0.2
python scripts/report_forgebench.py --input artifacts/forgebench/v0.2 --pdf
```

Report generation requires Matplotlib and ReportLab; it makes no model calls. A generated technical report is not a peer-reviewed paper or an automatically submitted preprint.

## A living benchmark

See [the maintenance policy](docs/forgebench/MAINTENANCE.md) and [changelog](CHANGELOG.md). New families, model endpoints and ablations receive a new frozen protocol and release. Completed experiments determine the “last benchmark run” field; cosmetic commits and scheduled checks do not update it. The next target is broader task diversity and held-out families before scaling the task count toward 200+.

Code and authored benchmark fixtures are MIT licensed. The separately identified Boltons source-derived track retains its BSD-3-Clause notices. Existing SZ branding is excluded; see [NOTICE](NOTICE).

The earlier [v0.3 development draft](docs/forgebench/V03_DRAFT.md) is preserved as
design history. The completed transfer pilot above adds fresh families, a licensed
source-derived track and a simpler learned baseline under its own frozen protocol.
The broader [research backlog](docs/forgebench/V03_BACKLOG.md) still requires
prospective exploration with VERIFY support, real-issue external evaluation,
matched ablations and more seeds; this pilot does not claim those are complete.
