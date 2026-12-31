"""Untimed verification. Reopen each admissible tree; tests run in one batch, mypy cache off."""
from pathlib import Path
from tempfile import TemporaryDirectory
import collections, json, os, re, sys
import projects as p
import measure, repairs

def to_file(path, obj):
    path.write_text(json.dumps(obj,indent=2,ensure_ascii=False)+"\n",encoding="utf8",newline="\n")

def loss(diagnostics):
    return collections.Counter(re.sub(r"^(.+?\.py):[0-9]+(:[0-9]+)?: ",r"\1: ",v)
                               for v in diagnostics["messages"] if ": error: " in v)

def regression(base, now):
    if now["exit"] and not loss(now): raise RuntimeError("unidentified type failure")
    return sorted((loss(now)-loss(base)).elements())

def bad(results):
    return [k for file in sorted(results) for k in results[file]["failed"]]

def hashes(d):
    return {f.relative_to(d).as_posix():p.digest(f.read_bytes())
            for f in sorted(d.rglob("*")) if f.is_file()}

def hidden(d,c):
    text,cost=measure.execute(d,[p.ROOT/"holdout.py",c,p.TASKS[c]["repo"]])
    return json.loads(text),cost

def validation(d,c):
    r=p.TASKS[c]["repo"]
    initial=hashes(d)
    ty,tc=measure.types(d,r,None)
    py,pc=measure.tests(d,r,p.suite(r))
    extra,hc=hidden(d,c)
    if hashes(d)!=initial:raise ValueError("tool mutated project")
    return dict(files=initial,types=ty,tests=py,hidden=extra,costs=[tc,pc,hc])

def reference(c):
    t=p.TASKS[c]
    with TemporaryDirectory(dir=p.LAB) as td:
        d=p.prepare(c,Path(td)/"tree")
        values={"base":validation(d,c)}
        (d/t["test"]).write_bytes(p.grab(t,t["test"]))
        values["red"]=validation(d,c)
        for k,b in enumerate(repairs.menu(c)[-1]):
            (d/t["src"]).write_bytes(b)
            values[str(k)]=validation(d,c)
    return values

def check(c,v):
    def good(key):
        x=v[key]
        return not (regression(v["base"]["types"],x["types"]) or bad(x["tests"])) and x["hidden"]==["pass"]*3
    if bad(v["base"]["tests"]): raise ValueError((c,"base",bad(v["base"]["tests"])[:3]))
    if not bad(v["red"]["tests"]):raise ValueError((c,"no red test"))
    if not good("0"): raise ValueError((c,"bad upstream",bad(v["0"]["tests"])[:2],v["0"]["hidden"],regression(v["base"]["types"],v["0"]["types"])))
    assert v["base"]["types"]==v["red"]["types"]
    assert all(not good(k) for k in ("base","red","1","2")),c
    for k in ("red","0","1","2"):
        prev=v["base"] if k=="red" else v["red"]
        diff={f for f in prev["files"] if prev["files"][f]!=v[k]["files"][f]}
        assert diff=={p.TASKS[c]["test" if k=="red" else "src"]}
    return {k: [len(bad(v[k]["tests"])),len(regression(v["base"]["types"],v[k]["types"])),v[k]["hidden"].count("pass")] for k in v}

def load_ref(folder):
    return {c:json.loads((folder/(c+".json")).read_text("utf-8")) for c in p.TASKS}

if __name__=="__main__":
    folder=Path(sys.argv[1])
    folder.mkdir(exist_ok=True,parents=True)
    for c in (sys.argv[2:] or list(p.TASKS)[::-1]):
        file=folder/(c+".json")
        if file.exists(): raise FileExistsError(file)
        print(c,"running",flush=True)
        v=reference(c)
        to_file(file,v)
        print(c,check(c,v),flush=True)
