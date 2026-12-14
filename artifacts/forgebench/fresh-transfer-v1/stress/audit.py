"""Recompute the post-study stress comparison. Candidate source is never executed here."""
from pathlib import Path
import hashlib
import json

ROOT=Path(__file__).parent

def read(file):
    return [json.loads(row) for row in (ROOT/file).read_text().splitlines()]


def data(name):
    return json.loads((ROOT/name).read_text())


def prepare():
    tasks=data('../cases/tasks.json')
    extra=data("blind.json")
    if set(extra)!={t["id"] for t in tasks}:raise ValueError("Incomplete coverage")
    for t in tasks:
        rows=extra[t['id']]
        distinct={json.dumps(x["input"],sort_keys=True) for x in t['visible']+t['hidden']+rows}
        if len(rows)!=9 or len(distinct)!=17: raise ValueError("Missing or duplicate stress case")
        t["hidden"]=rows
    return json.dumps(tasks,ensure_ascii=False,indent=2)+"\n"


def audit():
    digest=hashlib.sha256(prepare().encode()).hexdigest()
    if digest!="4da2d161ba1169a92d26b735afe173dd704752414e21cd2eb97119bc5d138e68":
        raise ValueError("Unexpected supplemental test inputs")
    refs=data('../cases/reference.json')
    checked=read('ref-grades.jsonl')
    if len(checked)!=24 or {r['task_id'] for r in checked}!=set(refs):
        raise ValueError("Reference checks missing")
    for r in checked:
        if r['hidden']!={'passed':9,'total':9} or hashlib.sha256(refs[r['task_id']].encode()).hexdigest()!=r['source_sha256']:
            raise ValueError("Reference did not pass")
    original={r["candidate_id"]:r for r in read('../grades.jsonl') if r['task_id'] in refs}
    extra=read('stress-grades.jsonl')
    if len(extra)!=144 or {r['candidate_id'] for r in extra}!=set(original):
        raise ValueError("Expected all 144 locked primary answers")
    tally={}
    for r in extra:
        key=r["candidate_id"];other=original[key]
        if other['task_id']!=r['task_id'] or other['source_sha256']!=r['source_sha256'] or r['hidden']['total']!=9:
            raise ValueError("Wrong candidate or tests")
        name=key.split('-')[0];phase=key.split('-')[-1]
        row=tally.setdefault(name,{}).setdefault(phase,dict(n=0,solved=0,confirmed=0,lost=[]))
        row['n']+=1
        if other['status']=='ok':
            row['solved']+=1
            if r['status']=='ok' and r['hidden']['passed']==9:row['confirmed']+=1
            else:row['lost'].append(r['task_id'])
    return tally

if __name__=="__main__":
    print(json.dumps(audit(),indent=2,sort_keys=True))
