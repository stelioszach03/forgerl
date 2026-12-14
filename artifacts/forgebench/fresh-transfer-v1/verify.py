"""Replay the recorded evaluation without running candidates, downloading models or contacting APIs."""
import hashlib
import json
from pathlib import Path

import analyze
import export_view
from stress.audit import audit
from generate import request,review
from project_public import project

BASE = Path(__file__).resolve().parent
ROOT = BASE.parents[2]


def require(ok, message):
    if not ok:
        raise ValueError(message)


def load(name):
    return json.loads((BASE/name).read_bytes())


def read_lines(name):
    return [json.loads(line) for line in (BASE/name).read_text().splitlines()]


def chat_digest(messages):
    # Exact text template used by the three pinned Qwen tokenizers.
    chat="".join("<|im_start|>"+m["role"]+"\n"+m["content"]+"<|im_end|>\n" for m in messages)
    return hashlib.sha256((chat+"<|im_start|>assistant\n").encode()).hexdigest()


def verify():
    for lock in ("LOCK.sha256","EXTERNAL.sha256"):
        for line in (BASE/lock).read_text().splitlines():
            expected,key=line.split()
            path=(BASE/key).resolve()
            require(path.is_relative_to(ROOT) and hashlib.sha256(path.read_bytes()).hexdigest()==expected, key)
    tasks=load('cases/tasks.json')+load('external/tasks.json')
    answers=read_lines('candidates.jsonl')
    grades=read_lines('grades.jsonl')
    metrics=analyze.analyze(tasks,answers,grades)
    require(metrics==load('metrics.json'),"Aggregate mismatch")
    lookup={r["candidate_id"]:r for r in answers}
    rows={r["candidate_id"]:r for r in grades}
    refs={**load('cases/reference.json'),**load('external/reference.json')}
    checks={(r["task_id"],r["candidate_id"]):r for r in read_lines("reference-checks.jsonl")}
    require(len(checks)==64,"Reference checks incomplete")
    for t in project(tasks):
        tid=t["id"]
        for kind,code in (("reference",refs[tid]),("starter",t["files"]["service.py"])):
            result=checks[tid,kind]
            require(hashlib.sha256(code.encode()).hexdigest()==result["source_sha256"],tid+" fixture digest")
            require((result["status"]=="ok")== (kind=="reference"),tid+" fixture status")
        first=request(t)
        for m in analyze.SIZES:
            a=lookup[m+"-"+tid+"-first"]
            b=lookup[m+"-"+tid+"-review"]
            g=rows[a["candidate_id"]]
            msgs=review(first,a,dict(visible=g["visible"]))
            require(chat_digest(first)==a['prompt_sha256'] and chat_digest(msgs)==b['prompt_sha256'],tid+" prompt digest")
    require(export_view.build()==(ROOT/"static/transfer.json").read_text(),"UI artifact differs")
    require(audit()==load("stress/summary.json"),"Stress mismatch")
    print("Verified 32 tasks, 64 reference/starter records, 192 prompts and graded sources, eight held-out families and the public UI.")
    return metrics


if __name__=="__main__":
    verify()
