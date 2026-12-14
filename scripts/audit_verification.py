"""Recompute verification and review-triage results from two existing public artifacts.

No model calls, candidate execution, private trajectories or network are required.
Use --write to regenerate the compact JSON and inspectable per-task audit CSV.
"""

from __future__ import annotations
import argparse
import csv
from collections import Counter, defaultdict
from decimal import Decimal
import hashlib
import io
import json
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[1]
PILOT = "artifacts/forgebench/v0.3-pilot1/explorer/benchmark.json"
FOLLOW = "artifacts/forgebench/exposed-replication-v1/analysis/cells.csv"
OUT = "static/verification.json"
TASKS = "artifacts/forgebench/verification-review-v1/tasks.csv"
POLICIES = (
    "strong_only",
    "cheap_only",
    "escalate_on_failure",
    "static_router",
    "adaptive",
    "supervised_cost",
)
SEEDS = ("31", "47", "73", "101")


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def paired_results(cells):
    """Every scheduled attempt counts for the direct on/off comparison."""
    index = {}
    membership = {}
    for r in cells:
        tag = r["task_id"], r["policy"], r["seed"], r["verify_enabled"]
        check(
            tag not in index and tag[1] in POLICIES and tag[2] in SEEDS and tag[3] in ("0", "1"),
            "Unexpected design cell",
        )
        check(r["solved"] in ("0", "1") and r["status"] in ("failed", "completed"), "Unexpected status")
        expected = f"{tag[2]}:{tag[0]}:{tag[1]}:verify-{tag[3]}"
        check(r["design_id"] == expected, "Design identifier does not match treatment")
        group = r["split"], r["family"]
        check(membership.setdefault(r["task_id"], group) == group, "Task assignment changed")
        check(r["status"] == "completed" or r["solved"] == "0", "Failed call marked solved")
        index[tag] = r
    check(len(index) == 1296 and len({key[0] for key in index}) == 27, "Incomplete replication")
    check(
        Counter(s for s, _ in membership.values()) == {"test": 18, "validation": 6, "external": 3},
        "Wrong replication splits",
    )
    primary = [r for r in cells if r["split"] == "test"]
    check(len(primary) == 864 and len({r["task_id"] for r in primary}) == 18, "Wrong primary split")
    table = {}
    for policy in (*POLICIES, "all"):
        subset = [r for r in primary if policy == "all" or r["policy"] == policy]
        pairs = Counter()
        for on in subset:
            if on["verify_enabled"] != "1":
                continue
            off = index[on["task_id"], on["policy"], on["seed"], "0"]
            check(off["split"] == on["split"] and off["family"] == on["family"], "Invalid comparison")
            pairs[off["solved"] + on["solved"]] += 1
        check(sum(pairs.values()) == len(subset) // 2, "Incomplete pairing")
        table[policy] = dict(
            n=sum(pairs.values()),
            off_solved=pairs["11"] + pairs["10"],
            on_solved=pairs["11"] + pairs["01"],
            gain=pairs["01"],
            loss=pairs["10"],
            unchanged=pairs["00"] + pairs["11"],
            solved=pairs["11"] * 2 + pairs["01"] + pairs["10"],
            accounted_total_usd=str(sum(Decimal(r["accounted_cost_usd"]) for r in subset)),
        )
    return primary, table


def history(rows):
    """Only pilot seed 17 can contribute to a historical risk estimate."""
    counts = defaultdict(Counter)
    families = {}
    seen = set()
    for row in rows:
        if row["split"] != "test":
            continue
        key = row["task_id"]
        check(
            row["seed"] == 17 and row["policy"] in POLICIES and (key, row["policy"]) not in seen,
            "Bad pilot coverage",
        )
        seen.add((key, row["policy"]))
        check(families.setdefault(key, row["family"]) == row["family"], "Changed pilot family")
        if row["verification_total"] and row["verification_passed"] == row["verification_total"]:
            check(row["status"] == "completed" and row["heldout_total"] > 0, "Missing final pilot grade")
            check(
                row["public_total"] > 0 and row["public_passed"] == row["public_total"],
                "Unverified pilot public checks",
            )
            missed = row["verification_grader_disagreement_direction"] == "missed_failure"
            check(
                row["verification_grader_disagreement"]
                == missed
                == (row["heldout_passed"] < row["heldout_total"])
                == (not row["solved"]),
                "Incorrect pilot grade",
            )
            counts[key].update(observed=1, missed=int(missed))
    check(
        len(seen) == 108 and sorted(Counter(families.values()).values()) == [3] * 6,
        "Changed pilot matrix",
    )
    return counts, families


def estimate(counts, families, key):
    """Same task, related tasks excluding this task, and a fixed pooled reference."""
    out = {}
    for rule, keep in (
        ("pooled", list(families)),
        ("same", [key]),
        ("siblings", [t for t, family in families.items() if family == families[key] and t != key]),
    ):
        n = sum(counts[t]["observed"] for t in keep)
        misses = sum(counts[t]["missed"] for t in keep)
        out[rule] = (misses + 1) / (n + 2)
        out[rule + "_misses"] = misses
    return out


def grade(row):
    """Recover final supplemental passes via the v03.result disagreement definition."""
    if row["verify_enabled"] != "1":
        return None
    verdict = row["supplemental_grader_disagreement"]
    direction = row["supplemental_grader_disagreement_direction"]
    if verdict == "unknown":
        return None
    check(
        verdict in ("0", "1") and row["status"] == "completed" and int(row["hidden_total"]) > 0,
        "Missing recorded grade",
    )
    solved = row["solved"] == "1"
    if verdict == "1":
        check(direction == ("false_rejection" if solved else "missed_failure"), "Inconsistent direction")
    else:
        check(not direction, "Unexpected direction")
    accepted = solved != (verdict == "1")
    if not accepted:
        return None
    check(
        int(row["public_total"]) > 0 and int(row["public_passed"]) == int(row["public_total"]),
        "Unverified public checks",
    )
    missed = int(row["hidden_passed"]) < int(row["hidden_total"])
    check(missed == (not solved), "Conflicting hidden checks")
    return int(missed)


def measure(observations, rule):
    """A review flag is neither a rejection nor a repair. Report its workload."""
    flags = [(score[rule + "_misses"] > 0, y) for score, y in observations]
    tp = sum(flag and y == 1 for flag, y in flags)
    fp = sum(flag and y == 0 for flag, y in flags)
    actual = sum(y for _, y in flags)
    return dict(
        brier=round(mean((s[rule] - y) ** 2 for s, y in observations), 8),
        flagged=tp + fp,
        misses_flagged=tp,
        passing_flagged=fp,
        random_expected_misses_flagged=round((tp + fp) * actual / len(flags), 4),
        misses_left=actual - tp,
        precision=round(tp / (tp + fp), 6) if tp + fp else None,
        recall=round(tp / actual, 6) if actual else None,
    )


def calculate(pilot, follow):
    prior, families = history(pilot["runs"])
    scores = {key: estimate(prior, families, key) for key in families}
    primary, table = paired_results(follow)
    usable = []
    totals = defaultdict(Counter)
    censor = Counter()
    for row in primary:
        task = row["task_id"]
        check(families.get(task) == row["family"], "Pilot and follow-up tasks diverge")
        if row["verify_enabled"] == "1":
            label = grade(row)
            if label is None:
                censor[
                    "provider_error" if row["status"] == "failed" else "no_final_green_comparison"
                ] += 1
                continue
            usable.append((scores[task], label))
            totals[task].update(n=1, missed=label)
    groups = []
    tasks = []
    for family in sorted(set(families.values())):
        related = [k for k in sorted(families) if families[k] == family]
        for key in related:
            opts = scores[key]
            tasks.append(
                dict(
                    family=family,
                    task_id=key,
                    prior_n=prior[key]["observed"],
                    prior_misses=prior[key]["missed"],
                    **{
                        f"score_{method}": round(opts[method], 8)
                        for method in ("pooled", "siblings", "same")
                    },
                    review_siblings=int(opts["siblings_misses"] > 0),
                    review_same=int(opts["same_misses"] > 0),
                    later_n=totals[key]["n"],
                    later_misses=totals[key]["missed"],
                )
            )
        groups.append(
            dict(
                family=family,
                n=sum(totals[k]["n"] for k in related),
                misses=sum(totals[k]["missed"] for k in related),
            )
        )
    result = dict(
        schema="forgebench-verification-review-v1",
        attempts=len(follow),
        seeds=list(map(int, SEEDS)),
        paired=table,
        eligible=len(usable),
        excluded=dict(censor),
        misses=sum(y for _, y in usable),
        pilot_n=sum(x["observed"] for x in prior.values()),
        pilot_misses=sum(x["missed"] for x in prior.values()),
        groups=groups,
        rules={m: measure(usable, m) for m in ("same", "siblings")},
        pooled_brier=round(mean((s["pooled"] - y) ** 2 for s, y in usable), 8),
    )
    return result, tasks


def render(root):
    pilot, rep = [(root / f).read_bytes() for f in (PILOT, FOLLOW)]
    result, tasks = calculate(json.loads(pilot), list(csv.DictReader(io.StringIO(rep.decode()))))
    result["source_sha256"] = {
        k: hashlib.sha256(v).hexdigest() for k, v in [(PILOT, pilot), (FOLLOW, rep)]
    }
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=list(tasks[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(tasks)
    return {OUT: json.dumps(result, indent=2, allow_nan=False) + "\n", TASKS: out.getvalue()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    for name, body in render(ROOT).items():
        location = ROOT / name
        if args.write:
            location.parent.mkdir(exist_ok=True, parents=True)
            location.write_bytes(body.encode())
        check(location.read_bytes() == body.encode(), "Stored artifact changed: " + name)
    print("Verified the matched replication grid, pilot review rules, and per-task report.")
