"""Regression checks with synthetic counts only. No grader, inference or candidate execution."""

import importlib.util
import json
from pathlib import Path
import sys

import pytest

np = pytest.importorskip("numpy")
HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("fresh_transfer_analysis", HERE / "analyze.py")
a = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = a
spec.loader.exec_module(a)


def fake_data(external=False):
    tasks = json.loads((HERE / "cases/tasks.json").read_bytes())
    if external:
        tasks += json.loads((HERE / "external/tasks.json").read_bytes())
    models = json.loads((HERE / "models.json").read_bytes())
    candidates, grades = [], []
    for i, t in enumerate(tasks):
        for model, (_, rev) in models.items():
            for phase in ("first", "review"):
                key = f"{model}-{t['id']}-{phase}"
                response = "fixture source only " + phase
                item = dict(
                    task_id=t["id"],
                    candidate_id=key,
                    model=model,
                    revision=rev,
                    phase=phase,
                    prompt_sha256="a" * 64,
                    answer=response,
                    source=response + "\n",
                    input_tokens=10,
                    output_tokens=20 if phase == "first" else 30,
                    batch_start=(i if i < 24 else i - 24) // 6 * 6,
                    batch_size=min(6, len(tasks) - i // 6 * 6),
                    batch_duration_s=1.5,
                    limit_reached=False,
                )
                candidates.append(item)
                # Every fourth task is a visible false pass. Every fourth task
                # is a visible failure. Reviews correct both and break one prior solve.
                passed = phase == "review" or i % 4 != 0
                solved = (i % 4 != 2) if phase == "review" else (i % 4 >= 2)
                grades.append(
                    dict(
                        task_id=t["id"],
                        candidate_id=key,
                        source_sha256=a.digest(item["source"]),
                        status="ok" if solved else "wrong",
                        visible=dict(
                            total=2,
                            passed=2 if passed else 1,
                            first_failure=None if passed else dict(index=1, reason="mismatch"),
                        ),
                        hidden=dict(total=6, passed=6 if solved else 5),
                    )
                )
    return tasks, candidates, grades


def test_policy_semantics_and_accounting():
    result = a.analyze(*fake_data())
    for m in result["models"].values():
        assert m["first"]["solved"] == 12 and m["first"]["false_pass"] == 6
        assert m["retry"]["solved"] == 18
        assert (m["retry"]["gained"], m["retry"]["lost"]) == (6, 0)
        assert (m["retry"]["calls"], m["retry"]["output_tokens"]) == (30, 660)
        assert (m["review"]["gained"], m["review"]["lost"]) == (12, 6)
        assert (m["review"]["calls"], m["review"]["output_tokens"]) == (48, 1200)
        assert m["review_changes"]["false_pass_corrected"] == 6
        assert m["review_changes"]["changed"] == 24
    assert result["escalation"]["calls"] == 30 and result["escalation"]["solved"] == 12
    assert result["research"]["calls"] == 144 and result["research"]["output_tokens"] == 3600
    assert result["research"]["batch_generation_s"] == 36
    assert len(result["tasks"]) == 24 and len(result["families"]) == 8
    assert "fixture source" not in json.dumps(result)
    assert sum(f["controller"]["solved"] for f in result["families"]) == result["controller"]["solved"]


def test_changed_holdout_rewards_cannot_change_own_decisions():
    tasks, answers, grades = fake_data()
    family = tasks[0]["family"]
    ids = {t["id"] for t in tasks if t["family"] == family}
    before = a.analyze(tasks, answers, grades)
    for g in grades:
        if g["task_id"] in ids:
            g["hidden"]["passed"] = 6 - g["hidden"]["passed"]
            g["status"] = "ok" if g["hidden"]["passed"] == 6 and g["visible"]["passed"] == 2 else "wrong"
    after = a.analyze(tasks, answers, grades)

    def decisions(report):
        return [r["controller"]["action"] for r in report["tasks"] if r["family"] == family]

    assert decisions(before) == decisions(after)
    assert before["models"]["1.5B"]["first"]["solved"] != after["models"]["1.5B"]["first"]["solved"]


def test_external_never_changes_primary_methods():
    primary = a.analyze(*fake_data())
    combined = a.analyze(*fake_data(external=True))
    external = combined.pop("external")
    assert set(external["models"]["7B"]) == {"first", "review", "review_changes"}
    assert external["models"]["7B"]["first"]["total"] == 8
    assert "controller" not in external and "tasks" not in external
    assert primary == combined


def test_ridge_unpenalized_intercept_zero_sd_and_action_ties():
    x = np.ones((24, 5))
    y = np.tile([0.25, 0.4, 0.4, 0.3], (24, 1))
    groups = np.repeat(np.arange(8), 3)
    assert np.all(a.route(x, y, groups) == 1)
    assert np.all(a.route(x, np.ones((24, 4)), groups) == 0)
    y[:3, 3] = 100
    assert np.all(a.route(x, y, groups)[:3] == 1)


def test_family_resampling_keeps_whole_groups_together():
    groups = np.repeat(np.arange(8), 3)
    weights = a.bootstrap(groups)
    assert weights.shape == (10000, 24)
    assert np.all(weights.sum(1) == 24)
    assert np.array_equal(weights[:, ::3], weights[:, 1::3])
    assert np.array_equal(weights[:, ::3], weights[:, 2::3])
    assert np.array_equal(weights, a.bootstrap(groups))


@pytest.mark.parametrize(
    "problem",
    [
        "extra",
        "missing",
        "bad_sha",
        "revision",
        "changed_source",
        "grade_id",
        "count",
        "duration",
        "relabel",
    ],
)
def test_partial_or_changed_inputs_fail_closed(problem):
    tasks, candidates, grades = fake_data()
    if problem == "extra":
        grades.append(grades[0])
    if problem == "missing":
        candidates.pop()
    if problem == "bad_sha":
        grades[0]["source_sha256"] = "f" * 64
    if problem == "revision":
        candidates[0]["revision"] = "different"
    if problem == "changed_source":
        candidates[0]["answer"] = "another answer"
    if problem == "grade_id":
        grades[1]["task_id"] = "wrong"
    if problem == "count":
        grades[0]["hidden"]["total"] = 3
    if problem == "duration":
        candidates[0]["batch_duration_s"] = 2
    if problem == "relabel":
        tasks[0]["family"] = "incorrect"
    with pytest.raises(ValueError):
        a.analyze(tasks, candidates, grades)


def test_cli_reads_public_projection_without_releasing_answers(tmp_path, monkeypatch):
    tasks, answers, grades = fake_data(external=True)
    public = tmp_path / "public.json"
    inputs = tmp_path / "generated"
    inputs.mkdir()
    public.write_text(json.dumps([a.public_task(t) for t in tasks]))
    for model in a.SIZES:
        for phase in a.PHASES:
            rows = [row for row in answers if row["model"] == model and row["phase"] == phase]
            (inputs / f"{model}-{phase}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    results = tmp_path / "grades.jsonl"
    results.write_text("".join(json.dumps(r) + "\n" for r in reversed(grades)))
    out = tmp_path / "metrics.json"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "analyze.py",
            "--tasks",
            str(public),
            "--candidates",
            str(inputs),
            "--grades",
            str(results),
            "--out",
            str(out),
        ],
    )
    a.main()
    assert json.loads(out.read_bytes()) == a.analyze(tasks, answers, grades)
    with pytest.raises(FileExistsError):
        a.main()


def test_every_task_counts_even_on_limits_and_rejections():
    tasks, answers, grades = fake_data()
    for i, status in enumerate(("limit", "rejected")):
        answers[i].update(limit_reached=True, output_tokens=384)
        grades[i].update(
            status=status,
            visible=dict(total=2, passed=0, first_failure=dict(index=0, reason=status)),
            hidden=dict(total=6, passed=0),
        )
    result = a.analyze(tasks, answers, grades)
    small = result["models"]["1.5B"]
    assert small["first"]["statuses"]["limit"] == 1 and small["retry"]["statuses"]["rejected"] == 1
    assert small["retry"]["total"] == 24
    assert small["retry"]["limit_reached"] == 2
    assert result["research"]["calls"] == 144


def test_training_scaling_does_not_see_other_heldout_examples():
    rng = np.random.default_rng(3)
    features = rng.normal(size=(24, 5))
    rewards = rng.normal(size=(24, 4))
    groups = np.repeat(np.arange(8), 3)
    before = a.route(features, rewards, groups)
    features[1:3] = 1e9
    after = a.route(features, rewards, groups)
    assert before[0] == after[0]


def test_reward_regression_matches_augmented_least_squares():
    # Independent implementation with an explicit intercept column and penalty rows.
    rng = np.random.default_rng(5)
    features = rng.normal(size=(24, 5))
    rewards = rng.normal(size=(24, 4))
    groups = np.repeat(np.arange(8), 3)
    actions = a.route(features, rewards, groups)
    for group in range(8):
        held = groups == group
        train = features[~held]
        z = (features - train.mean(axis=0)) / train.std(axis=0)
        X = np.column_stack([np.ones(24), z])
        fit = np.vstack([X[~held], np.eye(6)[1:]])
        target = np.vstack([rewards[~held], np.zeros((5, 4))])
        B = np.linalg.lstsq(fit, target, rcond=None)[0]
        assert np.all(actions[held] == np.argmax(X[held] @ B, axis=1))
