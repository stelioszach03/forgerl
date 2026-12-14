"""Grade pure transfer candidates in fresh, verified rootless Docker containers.

Run on the dedicated executor account with DOCKER_HOST=unix:///run/user/$UID/docker.sock.
Input is JSONL of {task_id,candidate_id,source}. No Markdown cleanup, edits or imports.
The only executed program is the existing v2 runner inside the pinned local image.
The trusted host parses source for admission and compares strictly typed JSON.
Use --split visible before selection. Grade locked candidates with --split hidden.
The hidden report contains counts only. Runtime infrastructure failures abort the batch.
No Docker daemon is contacted by --check-only.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from forgerl import sandbox as base  # noqa: E402
from forgerl.bench.sandbox import payload  # noqa: E402

IMAGE = "sha256:43d9028399e4fd616793768e61ea241162cb8e1bb53d862f6197e3619393eb1b"
# The installed v2 image predates a source-formatting pass. Its /app/runner.py
# and this checkout's sandbox/runner.py have identical ASTs. Pin both separately.
V2_RUNNER = "b3207e146416da1694eb6e5cebe62ca97b7a78a017f77d12d977dc96d3f128fa"
RUNNER_SHA = "e04ba060fbe9e784cc2a9e48eed95b9b8b452a30c63a46e009f4105fb86a7be5"
ID = re.compile(r"[a-zA-Z0-9_.:@/+~-]{1,192}")
MAX_FILE = 32 * 1024 * 1024
MAX_ROWS = 4096
MAX_LINE = 192 * 1024

# No file writes or network connections. Measure effective limits on the exact
# container configuration used for grading before accepting any candidate.
PROBE = """
import os, json, hashlib, socket, resource
from pathlib import Path
def limit(name):
    return Path('/sys/fs/cgroup',name).read_text().strip()
status=dict(line.split(':',1) for line in Path('/proc/self/status').read_text().splitlines() if ':' in line)
quota,period=map(int,limit('cpu.max').split())
print(json.dumps(dict(
    uid=os.getuid(),gid=os.getgid(),network=[name for _,name in socket.if_nameindex()],
    cpu=quota/period,pids=int(limit('pids.max')),memory=int(limit('memory.max')),
    swap=int(limit('memory.swap.max')),no_new_privileges=int(status['NoNewPrivs']),
    read_only=bool(os.statvfs('/').f_flag & os.ST_RDONLY),seccomp=int(status['Seccomp']),
    capabilities=int(status['CapEff'],16),nofile=resource.getrlimit(resource.RLIMIT_NOFILE)[1],
    runner_sha256=hashlib.sha256(Path('/app/runner.py').read_bytes()).hexdigest(),
    minimal_env=set(os.environ).issubset({'PATH','LC_CTYPE'})
)))
"""
LIMITS = dict(
    uid=65534,
    gid=65534,
    network=["lo"],
    cpu=0.5,
    pids=32,
    memory=134217728,
    swap=0,
    no_new_privileges=1,
    read_only=True,
    seccomp=2,
    capabilities=0,
    nofile=64,
    runner_sha256=RUNNER_SHA,
    minimal_env=True,
)


class Limit(Exception):
    """A bounded container failed to produce a complete reply."""


def require(ok):
    if not ok:
        raise ValueError("Invalid transfer inputs")


def loads(raw):
    def pairs(items):
        values = dict(items)
        require(len(values) == len(items))
        return values

    def bad_value(_):
        raise ValueError("Non-finite numeric JSON")

    def decimal(value):
        x = float(value)
        require(math.isfinite(x))
        return x

    return json.loads(
        raw, object_pairs_hook=pairs, parse_constant=bad_value, parse_float=decimal
    )


def equal(a, b):
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(equal(a[k], b[k]) for k in b)
    if isinstance(a, list):
        return len(a) == len(b) and all(equal(x, y) for x, y in zip(a, b))
    return a == b


def command(image, name, probe=False):
    # Preserve ForgeRL's existing limits, then refuse image pulls, disable IPC
    # and clear the image environment before invoking the same runner.
    args = base.docker_command(image, name)[:-1]
    return [
        *args,
        "--pull=never",
        "--ipc=none",
        "--entrypoint",
        "/usr/bin/env",
        image,
        "-i",
        "PATH=/usr/local/bin:/usr/bin:/bin",
        "python",
        "-I",
        "-B",
        *(["-c", PROBE] if probe else ["/app/runner.py"]),
    ]


def clean_host():
    uid = os.getuid()
    target = f"unix:///run/user/{uid}/docker.sock"
    if uid == 0 or sys.platform != "linux" or os.environ.get("DOCKER_HOST") != target:
        raise base.SandboxUnavailable("Run on the dedicated rootless account")
    # Never forward user context, proxy settings or a client credentials file.
    return [
        "/usr/bin/env",
        "-i",
        "PATH=/usr/bin:/bin",
        "HOME=/nonexistent",
        "DOCKER_CONFIG=/nonexistent/.docker",
        f"DOCKER_HOST={target}",
        f"XDG_RUNTIME_DIR=/run/user/{uid}",
    ]


def cli(*args):
    try:
        raw = subprocess.check_output(
            [*clean_host(), "docker", *args],
            stdin=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=12,
        )
        return loads(raw)
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        raise base.SandboxUnavailable("Cannot inspect rootless Docker") from exc


def run_container(image, encoded, *, probe=False):
    name = "forgerl-transfer-" + uuid.uuid4().hex
    prefix = clean_host()
    code = None
    limited = False
    try:
        code, out, limited = base._bounded_process(
            [*prefix, *command(image, name, probe)], encoded, base.EXECUTION_TIMEOUT
        )
    finally:
        if limited or code != 0:
            # --rm handles normal exits. The Docker client may be killed
            # while a timed-out container is still alive. Force bounded cleanup.
            try:
                subprocess.run(
                    [*prefix, "docker", "rm", "--force", name],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    stdin=subprocess.DEVNULL,
                    timeout=4,
                    check=False,
                )
            except (OSError, subprocess.SubprocessError) as exc:
                raise base.SandboxUnavailable("Container cleanup unavailable") from exc
    if limited or code in (137, 152):
        raise Limit()
    if code != 0:
        if not probe and code == 1 and b'"runner_error":' in out:
            raise Limit()
        raise base.SandboxUnavailable("Container failed to start or stop normally")
    try:
        return loads(out)
    except (ValueError, RecursionError) as exc:
        raise Limit() from exc


def preflight(image):
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", image):
        raise base.SandboxUnavailable("An immutable local image ID is required")
    info = cli(
        "info",
        "--format",
        '{"options":{{json .SecurityOptions}},"version":{{json .CgroupVersion}}}',
    )
    if "name=rootless" not in info["options"] or str(info["version"]) != "2":
        raise base.SandboxUnavailable("Rootless Docker and cgroup v2 required")
    config = cli("image", "inspect", image, "--format", "{{json .Config}}")
    if (
        config.get("Volumes")
        or config.get("Cmd")
        or config.get("Entrypoint") != ["python", "-I", "-B", "/app/runner.py"]
    ):
        raise base.SandboxUnavailable("Unexpected image execution policy")
    result = run_container(image, b"", probe=True)
    expected = {**LIMITS, "runner_sha256": V2_RUNNER if image == IMAGE else RUNNER_SHA}
    if result != expected:
        raise base.SandboxUnavailable("Runtime or runner verification failed")
    return {"image": image, "rootless": True, **result}


def submitted(source):
    if not isinstance(source, str) or len(source.encode()) > base.MAX_SOURCE_BYTES:
        raise base.SandboxRejected("Source limit")
    try:
        tree = ast.parse(source)
    except (ValueError, SyntaxError, RecursionError, OverflowError) as exc:
        raise base.SandboxRejected("Invalid syntax") from exc
    functions = [
        n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "solve"
    ]
    if len(functions) != 1:
        raise base.SandboxRejected("One solve function required")
    fn = functions[0]
    args = fn.args
    if (
        fn.decorator_list
        or args.vararg
        or args.kwarg
        or args.kwonlyargs
        or args.defaults
        or args.posonlyargs
        or [a.arg for a in args.args] != ["data"]
    ):
        raise base.SandboxRejected("Require solve(data)")
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            raise base.SandboxRejected("No imports")
    base.validate_source(source, "solve")


def prepare(task, source, split):
    submitted(source)
    combined = task["files"]["helpers.py"] + "\n" + source
    cases = [
        {"name": str(i), "args": [case["input"]]} for i, case in enumerate(task[split])
    ]
    return payload({"service.py": combined}, "service:solve", cases)[1]


def validate_tasks(items):
    require(isinstance(items, list) and 1 <= len(items) <= MAX_ROWS)
    tasks = {}
    for task in items:
        key = task["id"]
        require(ID.fullmatch(key) and key not in tasks)
        require(isinstance(task["family"], str) and isinstance(task["prompt"], str))
        require(set(task["files"]) == {"service.py", "helpers.py"})
        helpers = task["files"]["helpers.py"]
        require(
            len(helpers.encode()) <= 40000
            and not any(
                isinstance(n, (ast.Import, ast.ImportFrom))
                for n in ast.walk(ast.parse(helpers))
            )
        )
        seen = set()
        for split in ("visible", "hidden"):
            cases = task[split]
            require(isinstance(cases, list) and 1 <= len(cases) <= base.MAX_CASES)
            for case in cases:
                require("input" in case and "expected" in case)
                signature = json.dumps(case["input"], allow_nan=False, sort_keys=True)
                require(signature not in seen)
                seen.add(signature)
            prepare(task, task["files"]["service.py"], split)
        tasks[key] = task
    return tasks


def grade(task, candidate, split, runner):
    source = candidate["source"]
    result = dict(
        candidate_id=candidate["candidate_id"],
        task_id=task["id"],
        source_sha256=hashlib.sha256(source.encode()).hexdigest(),
        status="ok",
    )
    for part in ("visible", "hidden") if split == "both" else (split,):
        cases = task[part]
        failures = []
        try:
            encoded = prepare(task, source, part)
            rows = runner(encoded)
            if len(rows) != len(cases):
                raise base.SandboxUnavailable("Incomplete case response")
            for index, (case, row) in enumerate(zip(cases, rows, strict=True)):
                reason = None
                if row["error"] is not None:
                    reason = "runtime"
                elif row["input_mutated"]:
                    reason = "mutation"
                elif not equal(row["actual"], case["expected"]):
                    reason = "mismatch"
                if reason:
                    failures.append({"index": index, "reason": reason})
            if failures and result["status"] == "ok":
                result["status"] = "wrong"
            passed = len(cases) - len(failures)
        except (base.SandboxRejected, Limit) as exc:
            result["status"] = (
                "rejected" if isinstance(exc, base.SandboxRejected) else "limit"
            )
            failures = [{"index": 0, "reason": result["status"]}]
            passed = 0
        result[part] = {"passed": passed, "total": len(cases)}
        if part == "visible":
            result[part]["first_failure"] = failures[0] if failures else None
    return result


def execute(image, encoded):
    clean = loads(encoded)
    value = run_container(image, encoded)
    reply = base._validate_result(value, clean["cases"])
    if "execution_error" in reply:
        raise Limit()
    return reply["cases"]


def read_candidates(stream, tasks):
    rows = []
    seen = set()
    total = 0
    while True:
        line = stream.readline(MAX_LINE + 1)
        if not line:
            break
        total += len(line)
        require(len(line) <= MAX_LINE and total <= MAX_FILE and len(rows) < MAX_ROWS)
        item = loads(line)
        key = (item["task_id"], item["candidate_id"])
        require(key[0] in tasks and ID.fullmatch(key[1]) and key not in seen)
        require(isinstance(item["source"], str))
        item["source"].encode()
        seen.add(key)
        rows.append(item)
    require(rows)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tasks", type=Path)
    parser.add_argument("--candidates", help="JSONL, or - for stdin")
    parser.add_argument("--out", help="New JSONL file, or - for stdout")
    parser.add_argument(
        "--split", choices=("visible", "hidden", "both"), default="both"
    )
    parser.add_argument("--image", default=IMAGE)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--check-only", action="store_true")
    modes.add_argument("--preflight", action="store_true")
    args = parser.parse_args()
    if args.preflight:
        print(json.dumps(preflight(args.image), sort_keys=True))
        return
    if not args.tasks or (
        not args.check_only and (not args.candidates or not args.out)
    ):
        parser.error("Specify --tasks, --candidates and --out or select --check-only")
    with args.tasks.open("rb") as stream:
        raw = stream.read(MAX_FILE + 1)
    require(len(raw) <= MAX_FILE)
    tasks = validate_tasks(loads(raw))
    candidates = []
    if args.candidates == "-":
        candidates = read_candidates(sys.stdin.buffer, tasks)
    elif args.candidates:
        with Path(args.candidates).open("rb") as stream:
            candidates = read_candidates(stream, tasks)
    if args.check_only:
        for row in candidates:
            for part in ("visible", "hidden"):
                prepare(tasks[row["task_id"]], row["source"], part)
        print(
            json.dumps(
                {"tasks": len(tasks), "candidates": len(candidates), "executed": False}
            )
        )
        return
    if args.out != "-":
        require(not Path(args.out).exists())
    preflight(args.image)
    reports = [
        grade(
            tasks[item["task_id"]],
            item,
            args.split,
            lambda raw: execute(args.image, raw),
        )
        for item in candidates
    ]
    output = "".join(
        json.dumps(r, sort_keys=True, allow_nan=False) + "\n" for r in reports
    )
    if args.out == "-":
        sys.stdout.write(output)
    else:
        with Path(args.out).open("x") as f:
            f.write(output)


if __name__ == "__main__":
    try:
        main()
    except (base.SandboxUnavailable, Limit):
        sys.exit("Isolated execution unavailable. Batch aborted without scores.")
    except (
        SyntaxError,
        ValueError,
        TypeError,
        KeyError,
        OSError,
        OverflowError,
        RecursionError,
    ):
        sys.exit("Invalid transfer input or output path. Batch aborted without scores.")
