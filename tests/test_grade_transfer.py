"""Synthetic fixtures only. Unit tests never evaluate candidate source on the host."""

import json
from unittest.mock import Mock

import pytest
from scripts import grade_transfer as grade

SOURCE = "def solve(data):\n    return adjust(data)\n"


def task():
    return {
        "id": "case-1",
        "family": "demo",
        "prompt": "Adjust the fictional numeric field.",
        "files": {
            "service.py": "def solve(data): return data",
            "helpers.py": "def adjust(x): return x+1",
        },
        "visible": [{"input": 1, "expected": 2}, {"input": 3, "expected": 4}],
        "hidden": [{"input": 97, "expected": 98}],
    }


def candidate(source=SOURCE):
    return {"task_id": "case-1", "candidate_id": "a:0", "source": source}


def response(actual, index=0, *, error=None, mutated=False):
    return {
        "name": str(index),
        "actual": actual,
        "error": error,
        "input_mutated": mutated,
    }


def test_payload_and_split_isolation():
    archive = task()
    runner = Mock(side_effect=[[response(2), response(4, 1)], [response(98)]])
    result = grade.grade(archive, candidate(), "both", runner)
    assert result["status"] == "ok"
    assert result["visible"] == {"passed": 2, "total": 2, "first_failure": None}
    assert result["hidden"] == {"passed": 1, "total": 1}
    assert runner.call_count == 2
    payload = json.loads(runner.call_args_list[0].args[0])
    assert payload["kind"] == "repository-v2"
    assert payload["entrypoint"] == "service:solve"
    assert payload["files"] == {
        "service.py": archive["files"]["helpers.py"] + "\n" + SOURCE
    }
    assert payload["cases"] == [
        {"name": "0", "args": [1], "kwargs": {}},
        {"name": "1", "args": [3], "kwargs": {}},
    ]
    assert "expected" not in json.dumps(payload)
    assert set(result) == {
        "candidate_id",
        "task_id",
        "source_sha256",
        "visible",
        "hidden",
        "status",
    }
    assert SOURCE not in json.dumps(result)


def test_strict_types_and_mutation():
    assert not grade.equal(True, 1)
    assert not grade.equal([1.0], [1])
    assert not grade.equal({"k": 1}, {"k": True})
    assert not grade.equal([1, 2], [2, 1])
    assert grade.equal({"a": None, "b": [1]}, {"b": [1], "a": None})
    runner = Mock(return_value=[response(2), response(4, 1, mutated=True)])
    result = grade.grade(task(), candidate(), "visible", runner)
    assert "hidden" not in result
    assert result["visible"]["first_failure"] == {"index": 1, "reason": "mutation"}
    assert result["visible"]["passed"] == 1
    assert result["status"] == "wrong"


def test_hidden_counts_only_even_on_error():
    runner = Mock(return_value=[response("sentinel", error="secret message")])
    result = grade.grade(task(), candidate(), "hidden", runner)
    assert result["hidden"] == {"passed": 0, "total": 1}
    assert "visible" not in result
    assert "sentinel" not in str(result) and "secret" not in str(result)


@pytest.mark.parametrize(
    "invalid",
    [
        "",
        "def solve(data):",
        "def other(x): return x",
        "import math\n" + SOURCE,
        "def solve(data,extra): return extra",
        "def solve(data): return 1\n" + "#a" * 12000,
    ],
)
def test_invalid_candidate_counts_without_running(invalid):
    runner = Mock()
    result = grade.grade(task(), candidate(invalid), "both", runner)
    runner.assert_not_called()
    assert result["status"] == "rejected"
    assert result["visible"]["first_failure"] == {"index": 0, "reason": "rejected"}
    assert result["hidden"] == {"passed": 0, "total": 1}


def test_limits_and_transport_failure_are_distinct():
    result = grade.grade(
        task(), candidate(), "visible", Mock(side_effect=grade.Limit())
    )
    assert result["status"] == "limit" and result["visible"]["passed"] == 0
    with pytest.raises(grade.base.SandboxUnavailable):
        grade.grade(
            task(),
            candidate(),
            "visible",
            Mock(side_effect=grade.base.SandboxUnavailable()),
        )


def test_no_evaluator_fallback_on_unavailable_runtime(monkeypatch):
    monkeypatch.delenv("DOCKER_HOST", raising=False)
    with pytest.raises(grade.base.SandboxUnavailable):
        grade.preflight(grade.IMAGE)


def test_docker_command_never_pulls_or_mounts():
    command = grade.command(grade.IMAGE, "fixed")
    for flag, value in {
        "--user": "65534:65534",
        "--network": "none",
        "--pids-limit": "32",
        "--memory": "128m",
        "--memory-swap": "128m",
        "--cpus": "0.5",
        "--cap-drop": "ALL",
        "--security-opt": "no-new-privileges:true",
    }.items():
        assert command[command.index(flag) + 1] == value
    assert {"--read-only", "--pull=never", "--rm", "--ipc=none"} <= set(command)
    assert not {
        "--privileged",
        "-v",
        "--volume",
        "--mount",
        "--publish",
        "--env-file",
    }.intersection(command)
    assert command[-1] == "/app/runner.py"


def test_unusable_inputs_rejected():
    with pytest.raises(ValueError):
        grade.validate_tasks([task(), task()])
    changed = task()
    changed["hidden"] = [{"input": 1, "expected": 9}]
    with pytest.raises(ValueError):
        grade.validate_tasks([changed])
    with pytest.raises(ValueError):
        grade.loads('{"name":"test","name":"duplicate"}')


def test_preflight_fails_on_changed_limits_or_image(monkeypatch):
    info = {"options": ["name=rootless"], "version": "2"}
    config = {"Entrypoint": ["python", "-I", "-B", "/app/runner.py"]}
    monkeypatch.setattr(grade, "cli", Mock(side_effect=[info, config] * 3))
    monkeypatch.setattr(
        grade,
        "run_container",
        Mock(
            side_effect=[
                {**grade.LIMITS, "runner_sha256": grade.V2_RUNNER},
                {**grade.LIMITS, "runner_sha256": grade.V2_RUNNER, "memory": 0},
                {**grade.LIMITS, "runner_sha256": "different"},
            ]
        ),
    )
    assert grade.preflight(grade.IMAGE)["rootless"]
    for _ in range(2):
        with pytest.raises(grade.base.SandboxUnavailable):
            grade.preflight(grade.IMAGE)
    with pytest.raises(grade.base.SandboxUnavailable):
        grade.preflight("image:mutable")


def test_timeout_enforces_explicit_container_cleanup(monkeypatch):
    monkeypatch.setattr(grade, "clean_host", lambda: [])
    command = Mock(return_value=(-1, b"", True))
    monkeypatch.setattr(grade.base, "_bounded_process", command)
    cleanup = Mock()
    monkeypatch.setattr(grade.subprocess, "run", cleanup)
    with pytest.raises(grade.Limit):
        grade.run_container(grade.IMAGE, b"")
    args, _, timeout = command.call_args.args
    name = args[args.index("--name") + 1]
    assert timeout == 8.0
    assert cleanup.call_args.args[0] == ["docker", "rm", "--force", name]


def test_structural_preflight_never_starts_docker(monkeypatch, tmp_path, capsys):
    tasks = tmp_path / "tasks.json"
    candidates = tmp_path / "candidates.jsonl"
    tasks.write_text(json.dumps([task()]))
    candidates.write_text(json.dumps(candidate()) + "\n")
    monkeypatch.setattr(
        grade.sys,
        "argv",
        [
            "grade_transfer.py",
            "--tasks",
            str(tasks),
            "--candidates",
            str(candidates),
            "--check-only",
        ],
    )
    inspect = Mock(side_effect=AssertionError)
    monkeypatch.setattr(grade, "preflight", inspect)
    grade.main()
    assert json.loads(capsys.readouterr().out) == {
        "tasks": 1,
        "candidates": 1,
        "executed": False,
    }
    inspect.assert_not_called()


def test_duplicate_candidates_or_oversized_line_fail_batch():
    from io import BytesIO

    row = (json.dumps(candidate()) + "\n").encode()
    tasks = grade.validate_tasks([task()])
    for raw in (row + row, b" " * (grade.MAX_LINE + 1), b""):
        with pytest.raises(ValueError):
            grade.read_candidates(BytesIO(raw), tasks)


def test_malformed_runner_rows_cannot_pass_as_json_null(monkeypatch):
    encoded = grade.prepare(task(), SOURCE, "visible")
    monkeypatch.setattr(grade, "run_container", Mock(return_value={"cases": []}))
    with pytest.raises(grade.Limit):
        grade.execute(grade.IMAGE, encoded)


def test_mismatch_index_no_raw_values_or_output_in_history():
    runner = Mock(return_value=[response(2), response("private", 1)])
    result = grade.grade(task(), candidate(), "visible", runner)
    assert result["visible"]["first_failure"] == {"index": 1, "reason": "mismatch"}
    assert "private" not in str(result)
