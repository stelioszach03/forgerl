# When do public tests miss a failure?

[Explore the paired outcomes](https://stelioszach.com/demos/forgerl/#verification-study) · [Download per-task results](tasks.csv) · [Inspect the aggregates](../../../static/verification.json) · [Read the analysis code](../../../scripts/audit_verification.py)

**Question.** If a candidate passes the supplied checks and supplemental VERIFY tests, how often does it still fail hidden grading? Could previous failures indicate which passing patches warrant closer review?

This exploratory analysis reuses the [recorded pilot](../v0.3-pilot1/explorer/benchmark.json) and the follow-up's [public per-attempt table](../exposed-replication-v1/analysis/cells.csv). It adds no model calls or newly sampled tasks. The [original replication](../exposed-replication-v1/RESULTS.md) had a frozen protocol. The review rules below were developed retrospectively, after results were available.

## What changed when VERIFY was enabled?

The replication ran six policies on all 27 previously seen tasks with VERIFY disabled and enabled at four requested seeds (31, 47, 73 and 101). That gives 1,296 attempts. We restricted the comparison to the 18 primary tasks. Each pair holds task, policy and requested seed fixed. Four provider errors count as failures.

| Policy | Solved with VERIFY off | Solved with VERIFY on | Only on | Only off | Same outcome |
| --- | ---: | ---: | ---: | ---: | ---: |
| Strong only | 66/72 | 65/72 | 4 | 5 | 63 |
| Cheap only | 60/72 | 63/72 | 4 | 1 | 67 |
| Escalate on failure | 58/72 | 59/72 | 3 | 2 | 67 |
| Hand-written | 61/72 | 60/72 | 3 | 4 | 65 |
| Fitted-Q | 63/72 | 65/72 | 6 | 4 | 62 |
| Supervised return | 64/72 | 60/72 | 1 | 5 | 66 |
| **All six** | **372/432** | **372/432** | **21** | **21** | **390** |

The aggregate success count stayed flat. The 42 pairs with different outcomes include stochastic calls and provider errors. Requested seeds do not guarantee identical model outputs. VERIFY also uses time and decisions within the fixed episode budget.

## Which public passes failed hidden grading?

Of 432 VERIFY-on attempts, two ended in provider errors and two lacked a final supplemental comparison. **58 of 428** candidates with passing public tests and known final grades failed hidden tests. Interpolation accounted for 30 of 71 eligible attempts and apportionment for 28 of 70. The other four families accounted for zero of 287. Repeated runs of related variants share failure modes.

We count a candidate once, using its final grade. An earlier successful check on a superseded patch cannot qualify it. The [episode implementation](../../../forgerl/bench/v03.py) matches verification to the current source hash. For completed attempts with a known disagreement flag, supplemental acceptance equals the exclusive OR of solved and disagreement. We also require all original visible tests to pass and verify the final hidden pass count. The public CSV supports that reconstruction but does not expose the later trajectories or hidden fixtures.

## How much review would an earlier warning require?

The earlier pilot used seed 17. Its 18 primary tasks had 107 eligible final passes across six policies, 12 of which failed hidden grading. Each task family contains three variants. Two rules assign one fixed flag per target task from the pilot, before applying it to that task's later eligible attempts.

* **Same task** flags a target with at least one pilot miss on that exact variant.
* **Related tasks** flags a target if either of its two other family variants had a pilot miss. It excludes the target's own pilot grades from its score.

| Review rule | Sent for review | Hidden misses flagged | Passing candidates flagged | Misses left | Expected misses flagged at random |
| --- | ---: | ---: | ---: | ---: | ---: |
| Review none | 0 | 0 | 0 | 58 | 0 |
| Same task | 165 | 47 | 118 | 11 | 22.4 |
| Related tasks | 213 | 58 | 155 | 0 | 28.9 |
| Review all | 428 | 58 | 370 | 0 | 58 |

Under a uniform random draw without replacement, the expected miss count for a budget of *k* reviews is *k* × 58 / 428. This is a workload reference. The analysis does not simulate reviewers or measure defects corrected. Related-task flags cover every observed miss at a cost of 155 additional passing candidates. The 213 flagged attempts include every eligible edit-distance, apportionment and interpolation candidate.

For a secondary probability check, let *m* be the historical miss count among *n* eligible pilot passes in each rule's reference group. We use the smoothed rate (*m* + 1) / (*n* + 2). The mean squared error of the predicted probability against a binary miss indicator, averaged over eligible later attempts, is the Brier score. Lower is better. The pooled pilot rate scores 0.117414, the same-task rate 0.109222 and the related-task rate 0.091318. The binary review rule uses the presence of an earlier miss, independently of this smoothing.

Only six related families contribute, and all 27 tasks were exposed before the follow-up. Even the related-task rule relies on prior labels from the target family. There is no independent repository holdout here. A prospective test could freeze the rules using historical outcomes, then measure review workload and corrected defects on newly authored or licensed tasks with separate graders.

## Reproduce without inference

From the repository root with Python 3.11 or later, run the standard-library audit.

```sh
python scripts/audit_verification.py
```

The script validates the design grid, task membership, pairing and grade consistency. It reconstructs both outputs in memory and compares their bytes with the checked-in files. The JSON includes SHA-256 hashes of the two public inputs. To regenerate both outputs intentionally, run `python scripts/audit_verification.py --write`. The tests in [test_verification_review.py](../../../tests/test_verification_review.py) include a perturbation of later labels to verify that no earlier score or review flag changes.
