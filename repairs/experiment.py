"""Measured repair loop. Always execute the real model. No judge results as input."""
import argparse, csv, hashlib, importlib.metadata as md, json, os, platform, random, shutil, sys, tempfile, time
from pathlib import Path
import projects as p
from repairs import menu
import reference as judge
from reuse import ARMS, Gate, TYPE
from datetime import datetime, timezone

SEEDS=(17,47,83)
ORDER_SEED=20261230
MODEL="qwen2.5-coder-1.5b-instruct-q4_k_m.gguf"
CHECKSUM="cc324af070c2ecbfd324a30884d2f951a7ff756aba85cb811a6ec436933bb046"
URL="https://huggingface.co/Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF/resolve/f86cb2c1fa58255f8052cc32aeede1b7482d4361/"+MODEL
RUNTIME=dict(n_ctx=1024,n_batch=256,n_threads=4,n_threads_batch=4,n_gpu_layers=0)
SAMPLE=dict(temperature=.35,top_p=.95,top_k=40,min_p=0.0,repeat_penalty=1.0,max_tokens=1)
FIXED=("PROTOCOL.md","tasks.json","menus.json","mypy.ini","pytest.ini","requirements.txt","projects.py",
       "measure.py","checks.py","repairs.py","holdout.py","reference.py","reuse.py",
       "experiment.py","analysis.py","challenge.py")

def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

def file_hash(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def schedule():
    rng=random.Random(ORDER_SEED)
    blocks=[(c,seed) for c in p.TASKS for seed in SEEDS]
    rng.shuffle(blocks)
    runs=[]
    for c,seed in blocks:
        order=list(ARMS)
        rng.shuffle(order)
        runs.extend((c,seed,a) for a in order)
    return runs

def choices(c,seed):
    opt=[0,1,2]
    random.Random(ORDER_SEED+int(c,16)).shuffle(opt)
    pos=SEEDS.index(seed)
    return opt[pos:]+opt[:pos]

def message(task,menu_data,ids,evidence):
    issue,snippet,opts=menu_data[:3]
    failures=evidence["failures"]
    example=failures[0].split("::")[-1][:95] if failures else "none"
    types=evidence["new_types"]
    tip=types[0][:130] if types else "none"
    return ("<|im_start|>system\nChoose the Python repair for <EDIT>. Reply with one letter.<|im_end|>\n"
        "<|im_start|>user\n"+task["src"]+"\n"+issue+"\n"+snippet+
        "\nFailing test: "+example+"\nNew mypy errors: "+tip+"\n"+
        "\n".join(f"{l}. {opts[i]}" for l,i in zip("ABC",ids))+
        "<|im_end|>\n<|im_start|>assistant\n")

def load_model(path):
    from llama_cpp import Llama,LlamaGrammar
    if file_hash(path)!=CHECKSUM:raise ValueError("wrong model")
    t=time.perf_counter_ns()
    llm=Llama(model_path=str(path),verbose=False,**RUNTIME)
    info=dict(load_ns=time.perf_counter_ns()-t,sha256=CHECKSUM,url=URL,settings=RUNTIME,sampling=SAMPLE)
    def generate(prompt,seed,n):
        wall,cpu=time.perf_counter_ns(),time.process_time_ns()
        llm.reset()
        llm._ctx.kv_cache_clear()
        grammar=LlamaGrammar.from_string('root ::= ['+'ABC'[:n]+']',verbose=False)
        ret=llm.create_completion(prompt=prompt,grammar=grammar,seed=seed,**SAMPLE)
        return dict(letter=ret["choices"][0]["text"],tokens=ret["usage"],cpu_ns=time.process_time_ns()-cpu,
                    wall_ns=time.perf_counter_ns()-wall)
    t=time.perf_counter_ns()
    for seed in (0,1,2):
        generate("<|im_start|>user\nPick A, B or C.<|im_end|>\n<|im_start|>assistant\n",seed,3)
    info["warmup_ns"]=time.perf_counter_ns()-t
    return generate,info

def run_one(c,seed,arm,model,tree,cache,test_body,menu_data):
    """Tree creation, oracle validation, final judgement and serialization are outside timers."""
    t=p.TASKS[c]
    start_stamp=now()
    start=time.perf_counter_ns()
    cpu=time.process_time_ns()
    gate=Gate(tree,t["repo"],arm,cache)
    seq=[gate.check("base")]
    gate.write(t["test"],test_body)
    seq.append(gate.check("red"))
    ids=choices(c,seed)
    generated=[]
    for attempt in (0,1):
        prompt=message(t,menu_data,ids,seq[-1]["observed"])
        request_seed=seed+1000*attempt
        answer=model(prompt,request_seed,len(ids))
        letter=answer["letter"]
        if len(letter)!=1 or letter not in "ABC"[:len(ids)]:raise ValueError(letter)
        take=ids["ABC".index(letter)]
        generated.append(dict(prompt=prompt,seed=request_seed,order=list(ids),selected=take,**answer))
        ids.remove(take)
        gate.write(t["src"],menu_data[3][take])
        seq.append(gate.check(str(take)))
        if not any(seq[-1]["observed"].values()):break
    controller=time.process_time_ns()-cpu
    wall=time.perf_counter_ns()-start
    children=sum(v["cpu_ns"] for s in seq for v in s["calls"].values())
    return dict(task=c,repo=t["repo"],seed=seed,arm=arm,started=start_stamp,gates=seq,
                decisions=generated,cpu_ns=controller+children,controller_ns=controller,
                child_ns=children,wall_ns=wall)

def lock():
    return {f:file_hash(p.ROOT/f) for f in FIXED}

def freeze():
    fp=p.ROOT/"protocol.json"
    if fp.exists():raise FileExistsError(fp)
    judge.to_file(fp,dict(frozen_at=now(),inputs=lock(),model=CHECKSUM,schedule=schedule()))
    print(file_hash(fp))

def check_lock():
    fp=p.ROOT/"protocol.json"
    doc=json.loads(fp.read_text("utf8"))
    assert doc["inputs"]==lock() and doc["model"]==CHECKSUM
    assert doc["schedule"]==[list(x) for x in schedule()]
    return file_hash(fp)

def run(dest,ref,weights):
    if not __debug__:raise RuntimeError("Python assertions are required")
    protocol=check_lock()
    # References only validate inputs and grade outputs. The controller receives no oracle.
    refs=judge.load_ref(ref)
    recorded_menus=json.loads((p.ROOT/"menus.json").read_text("utf8"))
    for c,v in refs.items():judge.check(c,v)
    dest.mkdir(parents=True,exist_ok=True)
    versions={key:md.version(key) for key in (s.split("==")[0] for s in
                (p.ROOT/"requirements.txt").read_text().splitlines() if "==" in s)}
    start=now()
    model,info=load_model(weights)
    settings=dict(lock=protocol,python=platform.python_version(),os=platform.platform(),
                  model=info,packages=versions,ref={c:file_hash(ref/(c+".json")) for c in p.TASKS})
    file=dest/"settings.json"
    if file.exists():
        prev=json.loads(file.read_text("utf8"))
        for k in ("lock","python","os","packages","ref"):
            assert settings[k]==prev[k],k
    else:judge.to_file(file,settings)
    def note(entry):
        with (dest/"events.jsonl").open("a",encoding="utf8",newline="\n") as log:
            print(json.dumps(entry),file=log)
    note(dict(started=start,ready=now(),model=info))
    runs=schedule()
    pending=None
    try:
        for i,(c,seed,arm) in enumerate(runs,1):
            pending=i
            target=dest/f"run-{i:03d}.json"
            if target.exists():
                row=json.loads(target.read_text("utf8"))
                assert [row[k] for k in ("task","seed","arm")]==[c,seed,arm] and row["protocol"]==protocol
                continue
            t=p.TASKS[c]
            with tempfile.TemporaryDirectory(dir=p.LAB) as td:
                tree=p.prepare(c,Path(td)/"tree")
                test_body=p.grab(t,t["test"])
                edit_menu=menu(c)
                assert list(edit_menu[:3])==recorded_menus[c]
                assert judge.hashes(tree)==refs[c]["base"]["files"]
                assert p.digest(test_body)==refs[c]["red"]["files"][t["test"]]
                for k,b in enumerate(edit_menu[3]):
                    assert p.digest(b)==refs[c][str(k)]["files"][t["src"]]
                row=run_one(c,seed,arm,model,tree,Path(td)/"native",test_body,edit_menu)
                row.update(index=i,protocol=protocol)
                state=row["gates"][-1]["state"]
                assert judge.hashes(tree)==refs[c][state]["files"]
                row["hidden"],row["hidden_cost"]=judge.hidden(tree,c)
                if row["hidden"]!=refs[c][state]["hidden"]:raise RuntimeError("nonrepeatable hold-out")
                tmp=target.with_suffix(".partial")
                judge.to_file(tmp,row)
                tmp.replace(target)
            print(now(),i,"/",len(runs),c,seed,arm,round(row["wall_ns"]/1e9,2),"wall s",flush=True)
    except BaseException as e:
        note(dict(interrupted=now(),index=pending,error=type(e).__name__))
        raise
    note(dict(ended=now()))

if __name__=="__main__":
    if sys.argv[1:]==["freeze"]:freeze()
    else:
        parser=argparse.ArgumentParser()
        parser.add_argument("dest",type=Path)
        parser.add_argument("--reference",type=Path,default=p.ROOT/"reference")
        parser.add_argument("--model",type=Path,default=p.LAB/MODEL)
        a=parser.parse_args()
        run(a.dest,a.reference,a.model)
