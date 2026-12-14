# Does a task-aware policy selector earn its cost?

A retrospective test using the [public replication logs](../exposed-replication-v1/analysis/cells.csv) and [original task inputs](../v0.3-pilot1/explorer/tasks.json). [Per-task decisions](decisions.csv) · [Fold summaries and input hashes](summary.json) · [Offline implementation](../../../scripts/route_holdout.py)

At a predicted budget of **$0.000150 per episode**, the task-aware selector solved 121/144 at $0.021233, versus 120/144 at $0.019612 for the fixed policy selected in each training fold. The one extra solve came from interpolation, where the fixed choice encountered one provider error. The [hand-written router alone](../exposed-replication-v1/RESULTS.md) solved 121/144 at $0.017272. The experiment gives no clear evidence of a cost or quality advantage for the learned selector.

## Results by held-out family

Each family contributes three variants and eight attempts per variant. Costs in this table are totals in millionths of a US dollar. At the 150 target each selector picked the same policy for all three variants within a fold.

| Held-out family | Ridge choice | Solved / 24 | Cost | Training-best fixed choice | Solved / 24 | Cost |
| --- | --- | ---: | ---: | --- | ---: | ---: |
| Apportionment | Hand-written | 5 | 2,986 | Hand-written | 5 | 2,986 |
| Edit distance | Cheap only | 24 | 6,469 | Cheap only | 24 | 6,469 |
| Expression engine | Hand-written | 24 | 1,913 | Hand-written | 24 | 1,913 |
| Graph dependencies | Strong only | 24 | 4,727 | Hand-written | 24 | 2,081 |
| Interpolation | Hand-written | 20 | 2,662 | Cheap only | 19 | 3,687 |
| Tabular join | Hand-written | 24 | 2,476 | Hand-written | 24 | 2,476 |

## Sensitivity to the predicted budget

All costs below are per episode in millionths of a dollar. Each result cell shows **ridge / fixed**. Fallback counts tasks with no affordable prediction. Overruns count tasks whose actual mean exceeded the chosen target. Success is out of 144 attempts per method. Fallback and overrun counts are each out of 18 tasks.

| Target | Solved | Actual mean cost | Fallback | Overruns |
| ---: | ---: | ---: | ---: | ---: |
| 100 | 121 / 121 | 170.771 / 130.215 | 15 / 18 | 15 / 10 |
| 150 | 121 / 120 | 147.451 / 136.194 | 2 / 0 | 4 / 3 |
| 200 | 118 / 120 | 212.604 / 219.701 | 0 / 0 | 8 / 7 |
| 250 | 112 / 112 | 158.764 / 165.104 | 0 / 0 | 2 / 2 |

These are soft targets. At 150 the ridge model found no predicted affordable policy on two tabular-join tasks and chose its cheapest estimate. Its four observed overruns occurred on edit-distance and graph tasks. Raising the threshold can change the selected policy and lower observed success.

## Design and limits

1. Validate every row against the [frozen replication schedule](../exposed-replication-v1/freeze.json). Keep the 18 primary tasks and all six policies, including provider failures as unsolved. Each policy has an observed result at every task, requested seed (31, 47, 73, 101) and VERIFY condition. This complete matrix permits direct replay of a single **pre-task** policy choice, averaged equally over both verification settings and the four seeds. It cannot evaluate a new sequence of actions inside an episode.
2. In each of six folds, remove one entire family. Each policy has 15 training task means for success and cost. Inputs are the word count of the problem description, nonempty source line count and count of Python if statements, conditional expressions, for and while loops and Boolean operations. Only the original source is parsed. Names, IDs, titles, tests, outcomes and model traces are excluded from the features. The IDs join records and assign folds.
3. Standardize each input with the training mean and population standard deviation. Map a constant column to zero. For each policy and target fit ridge regression minimizing mean squared error plus the squared coefficient norm, with an unpenalized intercept. Clip success to [0, 1] and cost to nonnegative values. The fixed selector uses only each policy's training means.
4. Among policies within the predicted budget, maximize predicted success and break ties by lower predicted cost. If none qualifies, minimize predicted cost and break ties by higher predicted success. Residual ties use the script's fixed policy order. Score the chosen arm on all eight observed attempts. Accounted costs include uncertainty reserves.

These are exposed families of related miniature tasks. Generic program features can still distinguish families. The selectors were designed after the catalog was inspected. The six folds share training examples, provider timing can confound comparisons and requested seeds do not imply independence. These results cannot establish transfer to new repositories.

Run `python scripts/route_holdout.py` at the repository root to reproduce and compare both outputs byte for byte. Use `--write` to regenerate them. The [tests](../../../tests/test_route_holdout.py) remove each held-out family's outcomes before fitting and check that every selection stays identical. No inference, candidate execution, credentials or network are required.
