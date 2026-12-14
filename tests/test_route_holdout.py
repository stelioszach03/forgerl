"""No inference or candidate execution."""

import json
from statistics import mean

from scripts import route_holdout as r


def test_release_bytes_and_accounting():
    rendered = r.render()
    for name, body in rendered.items():
        assert (r.OUTPUT / name).read_bytes() == body.encode()
    metrics = json.loads(rendered["summary.json"])["by_budget"]["150"]
    for key, value in {"ridge": (121, 21233, 2, 4), "fixed": (120, 19612, 0, 3)}.items():
        assert metrics[key]["episodes"] == 144
        assert (
            tuple(metrics[key][k] for k in ("solved", "total_micro", "fallback", "task_over")) == value
        )


def test_entire_heldout_family_can_be_deleted_before_fit_and_selection():
    tasks, obs = r.dataset()
    for family in {t["family"] for t in tasks.values()}:
        restricted = {k: v for k, v in obs.items() if tasks[k]["family"] != family}
        assert len(restricted) == 15
        chosen = r.fold(tasks, restricted, family)
        assert chosen == r.fold(tasks, obs, family)
        assert all(tasks[c["task"]]["family"] == family for c in chosen)
        scores = {
            a: tuple(mean(o[j] for row in restricted.values() for o in row[a]) for j in (0, 1))
            for a in r.ARMS
        }
        for c in chosen:
            if c["method"] == "fixed":
                assert (c["arm"], bool(c["fallback"])) == r.choose(scores, c["budget_micro"])


def test_input_whitelist_and_training_only_scaling():
    tasks, _ = r.dataset()
    for task in tasks.values():
        assert r.features(task) == r.features(
            dict(
                description=task["description"],
                files={str(i): v for i, v in enumerate(task["files"].values())},
            )
        )
    # One active feature, one constant. Standardized x = -1, +1.
    train = [((x, 42), {arm: [(y, 100 + y, 0)] for arm in r.ARMS}) for x, y in [(10, 0), (20, 1)]]
    pred = r.fit(train)
    assert pred((20, 1000000))["adaptive"] == (0.75, 100.75)
    assert pred(None)["adaptive"] == (0.5, 100.5)


def test_soft_budget_and_fallback():
    scores = {arm: (0.8, 180) for arm in r.ARMS}
    scores["cheap_only"] = (0.5, 110)
    scores["strong_only"] = (0.9, 200)
    assert r.choose(scores, 109) == ("cheap_only", True)
    assert r.choose(scores, 110) == ("cheap_only", False)
    assert r.choose(scores, 200) == ("strong_only", False)
