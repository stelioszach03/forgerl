"""Whole-family offline policy selection on the released full-information matrix."""

from __future__ import annotations

import argparse
import ast
import csv
from collections import Counter
from decimal import Decimal
from hashlib import sha256
import io
import json
from pathlib import Path
from statistics import mean, pstdev

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "artifacts/forgebench"
CATALOG = DATA / "v0.3-pilot1/explorer/tasks.json"
CELLS = DATA / "exposed-replication-v1/analysis/cells.csv"
FREEZE = DATA / "exposed-replication-v1/freeze.json"
OUTPUT = DATA / "policy-holdout-v1"
ARMS = (
    "strong_only",
    "cheap_only",
    "escalate_on_failure",
    "static_router",
    "adaptive",
    "supervised_cost",
)
BUDGETS = (100, 150, 200, 250)


def check(valid, message):
    if not valid:
        raise ValueError(message)


def features(task):
    """Read original problem size and program structure only. Parse without execution."""
    sources = list(task["files"].values())
    return (
        len(task["description"].split()),
        sum(bool(line.strip()) for source in sources for line in source.splitlines()),
        sum(
            isinstance(n, (ast.If, ast.IfExp, ast.For, ast.While, ast.BoolOp))
            for source in sources
            for n in ast.walk(ast.parse(source))
        ),
    )


def dataset():
    tasks = {r["id"]: r for r in json.loads(CATALOG.read_bytes())["tasks"] if r["split"] == "test"}
    check(
        sorted(Counter(t["family"] for t in tasks.values()).values()) == [3] * 6,
        "Expected six primary families",
    )
    planned = json.loads(FREEZE.read_bytes())["configuration"]["study_order"]
    plan = {r["design_id"]: r for r in planned}
    check(len(plan) == len(planned) == 1296, "Incomplete schedule")
    observed = {}
    with CELLS.open(newline="") as src:
        for row in csv.DictReader(src):
            design = row["design_id"]
            p = plan.pop(design, None)
            check(
                p
                and (
                    row["task_id"],
                    row["family"],
                    row["split"],
                    row["policy"],
                    row["seed"],
                    row["verify_enabled"],
                )
                == (
                    p["task_id"],
                    p["family"],
                    p["original_split"],
                    p["policy"],
                    str(p["seed"]),
                    str(int(p["verify_enabled"])),
                ),
                "Unexpected or duplicate design cell",
            )
            if row["split"] != "test":
                continue
            t = row["task_id"]
            check(tasks[t]["family"] == row["family"], "Family changed")
            key = (t, row["policy"], int(row["seed"]), int(row["verify_enabled"]))
            check(key not in observed, "Duplicate observation")
            cost = Decimal(row["accounted_cost_usd"]) * 1000000
            check(cost >= 0 and cost == int(cost), "Invalid accounting precision")
            fail = int(row["status"] == "failed")
            check(
                row["status"] in ("completed", "failed")
                and row["solved"] in ("0", "1")
                and not (fail and row["solved"] == "1"),
                "Invalid outcome",
            )
            observed[key] = (int(row["solved"]), int(cost), fail)
    check(not plan and len(observed) == 864, "Incomplete logs")
    records = {
        t: {a: tuple(observed[t, a, s, v] for s in (31, 47, 73, 101) for v in (0, 1)) for a in ARMS}
        for t in tasks
    }
    return tasks, records


def dot(x, y):
    return sum(a * b for a, b in zip(x, y))


def solve(A, b):
    """Gaussian elimination on the strictly positive definite ridge normal matrix."""
    rows = [list(row) + [y] for row, y in zip(A, b)]
    for i, row in enumerate(rows):
        scale = row[i]
        check(scale > 0, "Invalid ridge system")
        rows[i] = [v / scale for v in row]
        for j in range(len(rows)):
            if j != i:
                rows[j] = [x - rows[j][i] * z for x, z in zip(rows[j], rows[i])]
    return [row[-1] for row in rows]


def fit(train):
    # One row per task, equal weight across the eight episodes of each arm.
    cols = list(zip(*(x for x, _ in train)))
    scale = [(mean(col), pstdev(col)) for col in cols]

    def normalize(x):
        return [(v - m) / s if s else 0.0 for v, (m, s) in zip(x, scale)]

    X = [normalize(x) for x, _ in train]
    cols = list(zip(*X))
    A = [[dot(x, y) + (len(X) if i == j else 0) for j, y in enumerate(cols)] for i, x in enumerate(cols)]
    models = {}
    for arm in ARMS:
        for j in (0, 1):
            target = [mean(o[j] for o in vals[arm]) for _, vals in train]
            intercept = mean(target)
            centered = [y - intercept for y in target]
            models[arm, j] = intercept, solve(A, [dot(x, centered) for x in cols])

    def predict(features_or_none):
        z = normalize(features_or_none) if features_or_none is not None else [0] * len(cols)

        def value(arm, j):
            base, beta = models[arm, j]
            return base + dot(beta, z)

        return {
            a: (round(min(1, max(0, value(a, 0))), 10), round(max(0, value(a, 1)), 10)) for a in ARMS
        }

    return predict


def choose(scores, limit):
    affordable = [a for a in ARMS if scores[a][1] <= limit]
    if affordable:
        return min(affordable, key=lambda a: (-scores[a][0], scores[a][1])), False
    return min(ARMS, key=lambda a: (scores[a][1], -scores[a][0])), True


def fold(tasks, records, family):
    train = [(features(t), records[k]) for k, t in sorted(tasks.items()) if t["family"] != family]
    test = [(k, features(t)) for k, t in sorted(tasks.items()) if t["family"] == family]
    check((len(train), len(test)) == (15, 3), "Invalid holdout")
    predict = fit(train)
    rows = []
    for key, x in test:
        for method, values in (("ridge", predict(x)), ("fixed", predict(None))):
            for limit in BUDGETS:
                arm, fallback = choose(values, limit)
                rows.append(
                    dict(
                        family=family,
                        task=key,
                        budget_micro=limit,
                        method=method,
                        arm=arm,
                        predicted_success=round(values[arm][0], 6),
                        predicted_micro=round(values[arm][1], 4),
                        fallback=int(fallback),
                    )
                )
    return rows


def replay(choices, records):
    results = []
    for row in choices:
        obs = records[row["task"]][row["arm"]]
        n, cost, errors = map(sum, zip(*obs))
        results.append(
            dict(
                **row,
                solved=n,
                episodes=len(obs),
                total_micro=cost,
                task_over=int(cost > row["budget_micro"] * len(obs)),
                provider_errors=errors,
            )
        )
    return results


def summarize(rows):
    totals = {
        k: sum(r[k] for r in rows)
        for k in ("solved", "episodes", "total_micro", "provider_errors", "task_over", "fallback")
    }
    totals["mean_micro"] = round(totals["total_micro"] / totals["episodes"], 3)
    totals["arms"] = dict(Counter(r["arm"] for r in rows))
    return totals


def render():
    tasks, records = dataset()
    families = sorted({t["family"] for t in tasks.values()})
    # All decisions for each held-out family are complete before replaying its labels.
    rows = replay([r for f in families for r in fold(tasks, records, f)], records)
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    summary = dict(
        input_sha256={p.name: sha256(p.read_bytes()).hexdigest() for p in (FREEZE, CELLS, CATALOG)},
        by_budget={
            b: {
                m: summarize([r for r in rows if r["budget_micro"] == b and r["method"] == m])
                for m in ("fixed", "ridge")
            }
            for b in BUDGETS
        },
        by_family_150={
            f: {
                m: summarize(
                    [
                        r
                        for r in rows
                        if r["family"] == f and r["method"] == m and r["budget_micro"] == 150
                    ]
                )
                for m in ("fixed", "ridge")
            }
            for f in families
        },
    )
    return {"decisions.csv": out.getvalue(), "summary.json": json.dumps(summary, indent=2) + "\n"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    for name, text in render().items():
        path = OUTPUT / name
        if args.write:
            OUTPUT.mkdir(exist_ok=True)
            path.write_bytes(text.encode())
        check(path.read_bytes() == text.encode(), "Stale output " + name)
    print("Six whole-family holdouts verified. See artifacts/forgebench/policy-holdout-v1.")
