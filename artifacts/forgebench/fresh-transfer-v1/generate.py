"""Generate repairs from a public-only input projection. No execution of model outputs."""
import argparse
import hashlib
import json
import re
import time
from pathlib import Path

SYSTEM = ("Repair a small Python program. Return only the complete replacement source of service.py, "
          "starting with def solve(data):. No Markdown, prose, annotations, decorators or imports. "
          "The unchanged helpers.py is loaded before your code. Call its functions directly. "
          "Use Python 3.12 builtins and ordinary string, list and dictionary operations. "
          "Use a single top-level solve function with no side effects, no I/O, and do not mutate the input. "
          "Respect the exact JSON types and order. Solve all cases described by the contract.")
BATCH=6
LIMIT=384


def request(task):
    if set(task)!={"id","files","prompt","visible"} or set(task["files"])!={"service.py","helpers.py"}:
        raise ValueError("Expected a public-only projection")
    files=task["files"]
    user=(task["prompt"]+"\n\nhelpers.py (read only):\n"+files["helpers.py"]+
        "\nservice.py (broken):\n"+files["service.py"]+
        "\nPublic examples:\n"+json.dumps(task["visible"],ensure_ascii=False))
    return [{"role":"system","content":SYSTEM},{"role":"user","content":user}]


def review(messages, first, grade):
    if "hidden" in grade and grade["hidden"]:
        raise ValueError("Private grading data not allowed")
    visible=grade["visible"]
    failure=visible.get("first_failure")
    info=f'{visible["passed"]}/{visible["total"]} public examples passed.'
    if failure:
        info+=f' First failure: example {int(failure["index"])+1}, {failure["reason"]}.'
    return messages+[{"role":"assistant","content":first["answer"]},
        {"role":"user","content":info+" Check the contract and revise the function. If correct, repeat it. "
        "Return only the complete Python source for service.py starting with def solve(data):."}]


def extract(s):
    found=re.search(r"```(?:python3?|py)?\s*\n?(.*?)```",s,re.S|re.I)
    return (found.group(1) if found else s).strip()+"\n"


def main(a):
    import torch,transformers
    from transformers import AutoModelForCausalLM,AutoTokenizer
    torch.manual_seed(73)
    models=json.loads(Path("models.json").read_text())
    data=json.loads(a.public.read_text())
    results=a.output
    results.mkdir(parents=True,exist_ok=True)
    log=lambda p:[json.loads(t) for t in p.read_text().splitlines() if t.strip()]
    feedback={e["candidate_id"]:e for e in log(a.feedback)} if a.feedback else {}
    for name,(repo,rev) in models.items():
        if a.only and name not in a.only:
            continue
        fname=results/(name+("-review.jsonl" if a.feedback else "-first.jsonl"))
        if fname.exists():
            if len(log(fname))!=len(data):
                raise ValueError("Incomplete output")
            continue
        path=Path(a.models)/repo.split("/")[-1]
        print("loading",name,flush=True)
        tok=AutoTokenizer.from_pretrained(path,local_files_only=True,padding_side="left")
        model=AutoModelForCausalLM.from_pretrained(path,dtype=torch.bfloat16,attn_implementation="sdpa",
                      local_files_only=True,device_map={"":"cuda:0"}).eval()
        originals={x["task_id"]:x for x in log(results/(name+"-first.jsonl"))} if a.feedback else {}
        inputs=[]
        for t in data:
            msg=request(t)
            if a.feedback:
                prior=originals[t["id"]]
                g=feedback[prior["candidate_id"]]
                if g["source_sha256"]!=hashlib.sha256(prior["source"].encode()).hexdigest():
                    raise ValueError("Grade source mismatch")
                msg=review(msg,prior,g)
            inputs.append(tok.apply_chat_template(msg,tokenize=False,add_generation_prompt=True))
        with fname.with_suffix(".part").open("w") as out, torch.inference_mode():
            for ix in range(0,len(data),BATCH):
                prompts=inputs[ix:ix+BATCH]
                batch=tok(prompts,add_special_tokens=False,padding=True,return_tensors="pt").to("cuda")
                torch.cuda.synchronize()
                start=time.perf_counter()
                ids=model.generate(**batch,do_sample=False,temperature=None,top_k=None,top_p=None,max_new_tokens=LIMIT,pad_token_id=tok.pad_token_id)
                torch.cuda.synchronize()
                dt=time.perf_counter()-start
                for j,prompt in enumerate(prompts):
                    key=data[ix+j]["id"]
                    phase="review" if a.feedback else "first"
                    tokens=ids[j,batch.input_ids.shape[-1]:].tolist()
                    if tok.eos_token_id in tokens:
                        tokens=tokens[:tokens.index(tok.eos_token_id)+1]
                    response=tok.decode(tokens,skip_special_tokens=True)
                    item=dict(task_id=key,candidate_id=name+"-"+key+"-"+phase,model=name,revision=rev,phase=phase,
                         prompt_sha256=hashlib.sha256(prompt.encode()).hexdigest(),answer=response,source=extract(response),
                         input_tokens=int(batch.attention_mask[j].sum()),output_tokens=len(tokens),batch_start=ix,
                         batch_duration_s=round(dt,6),batch_size=len(prompts),limit_reached=len(tokens)==LIMIT)
                    out.write(json.dumps(item,ensure_ascii=False)+"\n")
                out.flush()
                print(name,ix,len(prompts),round(dt,3),flush=True)
        fname.with_suffix(".part").rename(fname)
        del model, tok
        torch.cuda.empty_cache()
    (results/"environment.json").write_text(json.dumps(dict(torch=torch.__version__,transformers=transformers.__version__,
            cuda=torch.version.cuda,gpu=torch.cuda.get_device_name(0),dtype='bfloat16',batch_size=BATCH,limit=LIMIT),indent=2)+"\n")


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--public",type=Path,required=True)
    cli.add_argument("--models",required=True)
    cli.add_argument("--output",type=Path,required=True)
    cli.add_argument("--feedback",type=Path)
    cli.add_argument("--only",nargs="*")
    main(cli.parse_args())
