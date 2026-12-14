"""Make a self-contained, display-only artifact from the exact published records."""
from pathlib import Path
import json
import hashlib

HERE = Path(__file__).parent


def data(name):
    return json.loads((HERE / name).read_text())


def index(name):
    rows = [json.loads(line) for line in (HERE/name).read_text().splitlines()]
    values = {r["candidate_id"]:r for r in rows}
    if len(values)!=192 or len(rows)!=len(values):
        raise ValueError("Incomplete generation")
    return values


def build():
    answers=index("candidates.jsonl")
    grades=index("grades.jsonl")
    metrics=data("metrics.json")
    result=dict(schema=1,source="fresh-transfer-v1",license=(HERE/"external/LICENSES/QuixBugs.txt").read_text())
    for group, folder in (("primary","cases"),("external","external")):
        block=metrics if group=="primary" else metrics[group]
        sets=[]
        refs=data(folder+"/reference.json")
        actions={r["id"]:r["controller"]["action"] for r in metrics["tasks"]}
        for task in data(folder+"/tasks.json"):
            tid=task["id"]
            updated={**task,"reference":refs[tid],"runs":{}}
            if group=="primary":
                updated["action"]=actions[tid]
            for model in ("1.5B","7B","14B"):
                pair={}
                for phase in ("first","review"):
                    key=f"{model}-{tid}-{phase}"
                    a=answers[key]
                    g=grades[key]
                    if hashlib.sha256(a["source"].encode()).hexdigest()!=g["source_sha256"]:
                        raise ValueError("Unmatched answer and grade")
                    pair[phase]=dict(source=a["source"],public=g['visible']['passed'],
                        hidden=g['hidden']['passed'],status=g["status"],tokens=a['output_tokens'],
                        failed=g['visible'].get('first_failure'))
                updated['runs'][model]=pair
            sets.append(updated)
        result[group]=dict(models=block["models"], tasks=sets)
    for key in ("controller","escalation"):
        result["primary"][key]=metrics[key]
    return json.dumps(result,ensure_ascii=False,allow_nan=False,separators=(',',':'))+"\n"


if __name__=="__main__":
    import sys
    Path(sys.argv[1]).write_text(build())
