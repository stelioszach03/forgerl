"""Paired offline analysis of the locked fresh-transfer-v1 study. No model execution."""

from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path
import re

import numpy as np

HERE = Path(__file__).resolve().parent
SMALL, MID, LARGE = SIZES = ("1.5B", "7B", "14B")
ACTIONS = ("keep", "review", "direct_7B", "direct_14B")
PHASES = ("first", "review")
DRAWS, SEED = 10_000, 73
SOURCE_LOCK = {
    "cases/tasks.json": "e5931afbac27623f4e570089ee470982d2eae79f9d10d3c7ef3561a65dac1e48",
    "external/tasks.json": "f23e8615af96ad8431b856762dba72d9dbda71ac4e2d4af60a31f60488d1b1ca",
    "models.json": "80b05f7fb06e137e783a8eca65b8216d3f9298bf92a8582ff9e996da10dcea86",
    "PROTOCOL.md": "98322f1f7899806643f1ac54f374b5f91a2d43026088df17a75e0b6408734c07",
}


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def locked(name):
    raw = (HERE / name).read_bytes()
    check(hashlib.sha256(raw).hexdigest() == SOURCE_LOCK[name], "Modified study file: " + name)
    return raw


def public_task(row):
    return {k: row[k] for k in ("id", "files", "prompt", "visible")}


def tasks_from(rows):
    # Accept either the locked rows or their public projection. Recover the
    # grouping from the frozen task list, never from the model's output.
    check(
        isinstance(rows, list) and len(rows) in (24, 32), "Expected 24 primary or 24 + 8 separate tasks"
    )
    expected = json.loads(locked("cases/tasks.json"))
    if len(rows) == 32:
        expected += json.loads(locked("external/tasks.json"))
    result = []
    for supplied, row in zip(rows, expected, strict=True):
        valid = [row, public_task(row), {**public_task(row), "family": row["family"]}]
        check(
            any(json.dumps(supplied, sort_keys=True) == json.dumps(v, sort_keys=True) for v in valid),
            "Task order or content differs from the frozen suite",
        )
        result.append(
            dict(
                id=row["id"],
                family=row["family"],
                prompt_len=len(row["prompt"]),
                source_len=sum(len(text) for text in row["files"].values()),
            )
        )
    group_sizes = Counter(t["family"] for t in result[:24])
    check(len(group_sizes) == 8 and set(group_sizes.values()) == {3}, "Primary group mismatch")
    return result


def index_by_id(rows):
    data = {row["candidate_id"]: row for row in rows}
    check(len(data) == len(rows), "Duplicate candidate IDs")
    return data


def extract(text):
    # Same extraction as generate.py. Candidate text is data, never imported.
    found = re.search(r"```(?:python3?|py)?\s*\n?(.*?)```", text, re.S | re.I)
    return (found.group(1) if found else text).strip() + "\n"


@dataclass(frozen=True)
class Attempt:
    visible: int
    hidden: int
    status: str
    source_sha256: str
    input_tokens: int
    output_tokens: int
    limit_reached: bool

    @property
    def solved(self):
        return self.visible == 2 and self.hidden == 6

    def compact(self):
        return dict(
            visible=self.visible,
            hidden=self.hidden,
            status=self.status,
            solved=self.solved,
            output_tokens=self.output_tokens,
            limit_reached=self.limit_reached,
        )


def checked_attempt(item, grade, tid, model, phase, revision):
    check(
        item["task_id"] == grade["task_id"] == tid
        and item["model"] == model
        and item["phase"] == phase
        and item["revision"] == revision,
        "Misaligned task, model, phase or revision",
    )
    check(re.fullmatch("[0-9a-f]{64}", item["prompt_sha256"]), "Invalid prompt hash")
    check(
        extract(item["answer"]) == item["source"] and digest(item["source"]) == grade["source_sha256"],
        "Extracted and graded sources differ",
    )
    for key in ("input_tokens", "output_tokens", "batch_size"):
        check(type(item[key]) is int and item[key] > 0, "Invalid token or batch count")
    check(
        item["output_tokens"] <= 384 and item["limit_reached"] is (item["output_tokens"] == 384),
        "Invalid cap indicator",
    )
    check(
        type(item["batch_duration_s"]) in (int, float)
        and math.isfinite(item["batch_duration_s"])
        and item["batch_duration_s"] > 0,
        "Invalid batch duration",
    )
    for key, total in (("visible", 2), ("hidden", 6)):
        score = grade[key]
        check(
            type(score["total"]) is int
            and score["total"] == total
            and type(score["passed"]) is int
            and 0 <= score["passed"] <= total,
            "Invalid case counts",
        )
    check(set(grade["hidden"]) == {"passed", "total"}, "Expected aggregate hidden counts only")
    visible, hidden = grade["visible"]["passed"], grade["hidden"]["passed"]
    failure = grade["visible"]["first_failure"]
    if visible == 2:
        check(failure is None, "Unexpected failure for visible pass")
    else:
        check(
            isinstance(failure, dict)
            and type(failure["index"]) is int
            and 0 <= failure["index"] <= visible
            and failure["reason"] in ("rejected", "limit", "runtime", "mutation", "mismatch"),
            "Invalid visible failure",
        )
    status = grade["status"]
    check(
        status in ("ok", "wrong", "rejected", "limit")
        and (status == "ok") == (visible == 2 and hidden == 6),
        "Status contradicts grades",
    )
    return Attempt(
        visible,
        hidden,
        status,
        grade["source_sha256"],
        item["input_tokens"],
        item["output_tokens"],
        item["limit_reached"],
    )


def bootstrap(groups):
    """Return paired task multiplicities from complete, equally sized family draws."""
    labels, group_ids = np.unique(groups, return_inverse=True)
    check(len(labels) == 8 and np.all(np.bincount(group_ids) == 3), "Need eight three-task families")
    draws = np.random.default_rng(SEED).integers(0, 8, size=(DRAWS, 8))
    counts = np.column_stack([(draws == i).sum(axis=1) for i in range(8)])
    return counts[:, group_ids]


def route(features, rewards, groups):
    """Fit four response columns jointly using only the seven training families."""
    selected = np.empty(len(groups), dtype=int)
    for family in np.unique(groups):
        held = groups == family
        x = features[~held]
        y = rewards[~held]
        mu = x.mean(axis=0)
        scale = x.std(axis=0, ddof=0)
        scale[scale == 0] = 1
        train = (x - mu) / scale
        baseline = y.mean(axis=0)
        weights = np.linalg.solve(train.T @ train + np.eye(train.shape[1]), train.T @ (y - baseline))
        scores = ((features[held] - mu) / scale) @ weights + baseline
        # First action within numerical roundoff of the highest prediction.
        selected[held] = (scores >= scores.max(axis=1, keepdims=True) - 1e-12).argmax(axis=1)
    return selected


def counts(attempts):
    return dict(
        calls=len(attempts),
        input_tokens=sum(r.input_tokens for r in attempts),
        output_tokens=sum(r.output_tokens for r in attempts),
    )


def strategy(first, final, extra, draws=None):
    n = len(first)
    delta = np.array([int(b.solved) - int(a.solved) for a, b in zip(first, final, strict=True)])
    spent = first + [b for plus, b in zip(extra, final, strict=True) if plus]
    solved = sum(r.solved for r in final)
    result = dict(
        solved=solved,
        total=n,
        rate=round(solved / n, 8),
        **counts(spent),
        gained=int((delta > 0).sum()),
        lost=int((delta < 0).sum()),
        delta_pp=round(100 * delta.sum().item() / n, 6),
        public_pass=sum(r.visible == 2 for r in final),
        false_pass=sum(r.visible == 2 and not r.solved for r in final),
        limit_reached=sum(r.limit_reached for r in spent),
        statuses=dict(sorted(Counter(r.status for r in final).items())),
    )
    if draws is not None:
        values = np.sort(draws @ delta)
        result["sensitivity_pp"] = [round(100 * int(values[j - 1]) / n, 6) for j in (250, 9750)]
    return result


def changes(first, review):
    pairs = list(zip(first, review, strict=True))
    return dict(
        changed=sum(a.source_sha256 != b.source_sha256 for a, b in pairs),
        corrected=sum(not a.solved and b.solved for a, b in pairs),
        broken=sum(a.solved and not b.solved for a, b in pairs),
        stayed_solved=sum(a.solved and b.solved for a, b in pairs),
        stayed_unsolved=sum(not a.solved and not b.solved for a, b in pairs),
        false_pass_corrected=sum(a.visible == 2 and not a.solved and b.solved for a, b in pairs),
    )


def model_summary(first, review, draws, external):
    result = dict(
        first=strategy(first, first, [False] * len(first)),
        review=strategy(first, review, [True] * len(first), draws),
        review_changes=changes(first, review),
    )
    if not external:
        final = [b if a.visible < 2 else a for a, b in zip(first, review, strict=True)]
        result["retry"] = strategy(first, final, [a.visible < 2 for a in first], draws)
    return result


def analyze_cohort(tasks, answers, grades, revisions, *, external=False):
    n = len(tasks)
    groups = np.array([t["family"] for t in tasks])
    draws = None if external else bootstrap(groups)
    lookup = {}
    times = {}
    for m in SIZES:
        for phase in PHASES:
            rows = []
            for i, t in enumerate(tasks):
                key = f"{m}-{t['id']}-{phase}"
                item = answers[key]
                rows.append(checked_attempt(item, grades[key], t["id"], m, phase, revisions[m][1]))
                position = i // 6 * 6
                batch = item["batch_start"]
                check(
                    type(batch) is int
                    and batch == position
                    and item["batch_size"] == min(6, n - position),
                    "Batch membership differs from generation order",
                )
                duration = item["batch_duration_s"]
                check(
                    times.setdefault((m, phase, batch), duration) == duration,
                    "Inconsistent timing within batch",
                )
            lookup[m, phase] = rows
    attempts = [r for rows in lookup.values() for r in rows]
    report = dict(
        models={},
        research={
            **counts(attempts),
            "batches": len(times),
            "batch_generation_s": round(math.fsum(times.values()), 6),
            "limit_reached": sum(r.limit_reached for r in attempts),
            "statuses": dict(sorted(Counter(r.status for r in attempts).items())),
        },
    )
    for m in SIZES:
        report["models"][m] = model_summary(lookup[m, "first"], lookup[m, "review"], draws, external)
    if external:
        return report

    first = lookup[SMALL, "first"]
    # Only first-call public evidence and immutable task metadata enter features.
    features = np.array(
        [
            [r.visible / 2, int(r.visible == 2), r.output_tokens, t["source_len"], t["prompt_len"]]
            for r, t in zip(first, tasks, strict=True)
        ],
        dtype=np.float64,
    )
    actions = [first, lookup[SMALL, "review"], lookup[MID, "first"], lookup[LARGE, "first"]]
    reward = np.array([[float(r.solved) for r in rows] for rows in actions]).T - np.array(
        [0.0, 0.05, 0.05, 0.05]
    )
    choices = {
        "escalation": np.where(features[:, 1] == 1, 0, 3),
        "controller": route(features, reward, groups),
    }

    def summary(indices, selection, samples):
        action_ids = [selection[i] for i in indices]
        outcome = strategy(
            [first[i] for i in indices],
            [actions[selection[i]][i] for i in indices],
            [index != 0 for index in action_ids],
            samples,
        )
        outcome["actions"] = {a: action_ids.count(j) for j, a in enumerate(ACTIONS)}
        return outcome

    for name, selection in choices.items():
        report[name] = summary(range(n), selection, draws)
    report["families"] = []
    for group in sorted(set(groups.tolist())):
        ids = np.flatnonzero(groups == group).tolist()
        by_model = {
            m: model_summary(
                [lookup[m, "first"][i] for i in ids], [lookup[m, "review"][i] for i in ids], None, False
            )
            for m in SIZES
        }
        report["families"].append(
            dict(family=group, models=by_model, **{k: summary(ids, v, None) for k, v in choices.items()})
        )
    report["tasks"] = []
    for i, t in enumerate(tasks):
        row = dict(id=t["id"], family=t["family"], models={})
        for m in SIZES:
            a, b = lookup[m, "first"][i], lookup[m, "review"][i]
            row["models"][m] = dict(
                first=a.compact(),
                review=b.compact(),
                retry_selected="first" if a.visible == 2 else "review",
                retry=(a if a.visible == 2 else b).solved,
                changed=a.source_sha256 != b.source_sha256,
            )
        for name, picks in choices.items():
            chosen = picks[i]
            row[name] = dict(action=ACTIONS[chosen], solved=actions[chosen][i].solved)
        report["tasks"].append(row)
    return report


def analyze(tasks, candidates, grades):
    locked("PROTOCOL.md")
    models = json.loads(locked("models.json"))
    data = tasks_from(tasks)
    answers = index_by_id(candidates)
    scores = index_by_id(grades)
    expected = {f"{m}-{t['id']}-{phase}" for t in data for m in SIZES for phase in PHASES}
    check(set(answers) == set(scores) == expected, "Missing or unexpected candidate or grade")
    report = analyze_cohort(data[:24], answers, scores, models)
    report["protocol_sha256"] = SOURCE_LOCK["PROTOCOL.md"]
    if len(data) == 32:
        report["external"] = analyze_cohort(data[24:], answers, scores, models, external=True)
    return report


def records(path, *, candidate=False):
    files = [path]
    if candidate and path.is_dir():
        files = [path / f"{m}-{phase}.jsonl" for m in SIZES for phase in PHASES]
    return [
        json.loads(line)
        for file in files
        for line in file.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tasks", type=Path, required=True)
    parser.add_argument("--candidates", type=Path, required=True)
    parser.add_argument("--grades", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    report = analyze(
        json.loads(args.tasks.read_bytes()),
        records(args.candidates, candidate=True),
        records(args.grades),
    )
    output = json.dumps(report, sort_keys=True, indent=2, allow_nan=False) + "\n"
    with args.out.open("x", encoding="utf-8") as file:
        file.write(output)


if __name__ == "__main__":
    main()
