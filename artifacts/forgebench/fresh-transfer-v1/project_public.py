"""Write a projection for inference. Never send evaluation data or reference files."""
import json
import sys
from pathlib import Path

def project(tasks):
    return [{k:t[k] for k in ("id","files","prompt","visible")} for t in tasks]

if __name__=="__main__":
    print(json.dumps(project(json.loads(Path(sys.argv[1]).read_text())),ensure_ascii=False))
