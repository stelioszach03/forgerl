"""Replay the published verification review with no inference or candidate execution."""

import csv
import json
from collections import Counter
from pathlib import Path

import pytest

from scripts import audit_verification as audit

ROOT = Path(__file__).resolve().parents[1]


def datasets():
    pilot = json.loads((ROOT / audit.PILOT).read_bytes())
    with (ROOT / audit.FOLLOW).open(newline="") as src:
        return pilot, list(csv.DictReader(src))


def test_released_review_is_byte_reproducible():
    released = audit.render(ROOT)
    assert set(released) == {audit.OUT, audit.TASKS}
    for path, text in released.items():
        assert (ROOT / path).read_bytes() == text.encode()


def test_paired_denominators_and_eligibility():
    pilot, replication = datasets()
    report, tasks = audit.calculate(pilot, replication)
    paired = report["paired"]["all"]
    assert (paired["off_solved"], paired["on_solved"], paired["n"]) == (372, 372, 432)
    assert (paired["gain"], paired["loss"], paired["unchanged"]) == (21, 21, 390)
    assert all(report["paired"][policy]["n"] == 72 for policy in audit.POLICIES)
    assert report["excluded"] == {"provider_error": 2, "no_final_green_comparison": 2}
    assert (report["pilot_n"], report["pilot_misses"], report["eligible"]) == (107, 12, 428)
    direct = Counter(
        r["family"]
        for r in replication
        if r["split"] == "test"
        and r["verify_enabled"] == "1"
        and r["supplemental_grader_disagreement_direction"] == "missed_failure"
    )
    assert direct == {"apportionment": 28, "interpolation": 30}
    assert len(tasks) == 18
    assert sum(t["later_misses"] for t in tasks) == report["misses"] == sum(direct.values())
    for group in report["groups"]:
        assert direct[group["family"]] == group["misses"]
    for method, expected in [("same", (165, 47, 118, 11)), ("siblings", (213, 58, 155, 0))]:
        stats = report["rules"][method]
        assert (
            tuple(stats[k] for k in ("flagged", "misses_flagged", "passing_flagged", "misses_left"))
            == expected
        )
        assert stats["random_expected_misses_flagged"] == round(58 * expected[0] / 428, 4)


def test_sibling_prior_excludes_the_target_variant():
    pilot, _ = datasets()
    counts, membership = audit.history(pilot["runs"])
    key = "interpolation-repair-2"
    before = audit.estimate(counts, membership, key)
    # Replacing the target's pilot labels cannot affect a sibling-only prediction.
    counts[key]["missed"] = 0
    after = audit.estimate(counts, membership, key)
    assert before["siblings"] == after["siblings"] == 4 / 14
    assert before["siblings_misses"] == after["siblings_misses"] == 3
    assert before["same"] != after["same"]


def test_future_outcomes_cannot_change_pilot_scores_or_review_flags():
    pilot, cells = datasets()
    _, results = audit.calculate(pilot, cells)
    later = next(
        r
        for r in cells
        if r["split"] == "test" and r["supplemental_grader_disagreement_direction"] == "missed_failure"
    )
    later.update(
        solved="1",
        hidden_passed=later["hidden_total"],
        supplemental_grader_disagreement="0",
        supplemental_grader_disagreement_direction="",
    )
    changed, alternate = audit.calculate(pilot, list(reversed(cells)))
    assert changed["misses"] == 57

    def prior(tbl):
        return [{k: v for k, v in r.items() if not k.startswith("later_")} for r in tbl]

    assert prior(results) == prior(alternate)


def test_rejects_missing_duplicate_crossed_and_ungraded_cells():
    pilot, cells = datasets()
    with pytest.raises(ValueError, match="Incomplete"):
        audit.paired_results(cells[:-1])
    with pytest.raises(ValueError, match="design cell"):
        audit.paired_results(cells[:-1] + [cells[0]])
    old = cells[0].copy()
    cells[0]["split"] = "test"
    with pytest.raises(ValueError, match="assignment"):
        audit.paired_results(cells)
    cells[0] = old
    bad = next(
        r
        for r in cells
        if r["split"] == "test" and r["supplemental_grader_disagreement_direction"] == "missed_failure"
    )
    bad["hidden_passed"] = bad["hidden_total"]
    with pytest.raises(ValueError, match="Conflicting hidden"):
        audit.calculate(pilot, cells)
    bad_pilot = next(r for r in pilot["runs"] if r["split"] == "test")
    bad_pilot["seed"] = 31
    with pytest.raises(ValueError, match="pilot coverage"):
        audit.history(pilot["runs"])
