"""Secondary correctness controls. No timings from these controls enter the repair outcome."""
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse, json
import projects as p
import reference as ref
from reuse import ARMS,Gate,TYPE,keys
import measure

CASE="a79fb3a"
LABELS=["start","pytest settings","imported file","typing settings","silent rewrite","restore"]
def step(d,gate,label):
    def write(path,b):
        if gate is None:(d/path).write_bytes(b)
        else:gate.write(path,b)
    if label=="start":return
    if label=="pytest settings":
        write("pytest.ini", (d/"pytest.ini").read_bytes().strip()+b" --deselect=tests/test_number.py::test_ordinal\n")
    elif label=="typing settings":
        write("mypy.ini",(d/"mypy.ini").read_bytes().rstrip()+b"\ndisallow_any_explicit = True\n")
    else:
        import os
        f="src/humanize/i18n.py"
        path=d/f
        b=path.read_bytes()
        if label=="imported file":
            assert b.count(b'sep = ","')==1
            write(f,b.replace(b'sep = ","',b'sep = "_"'))
        elif label=="silent rewrite":
            # Simulate an outside edit, same path, same mtime, same number of bytes.
            stat=path.stat()
            assert b.count(b'sep = "_"')==1
            path.write_bytes(b.replace(b'sep = "_"',b'sep=False'))
            os.utime(path,ns=(stat.st_atime_ns,stat.st_mtime_ns))
            assert path.stat().st_size==stat.st_size
        elif label=="restore":
            write(f,p.grab(p.TASKS[CASE],f,False))
        else:raise KeyError(label)

def challenge(label,baseline):
    t=p.TASKS[CASE]
    repo=t["repo"]
    data=[]
    with TemporaryDirectory(dir=p.LAB) as td:
        d=p.prepare(CASE,Path(td)/"tree")
        gate=Gate(d,repo,label,Path(td)/"native") if label!="judge" else None
        for i,setting in enumerate(LABELS):
            step(d,gate,setting)
            if gate is None:
                ty,tc=measure.types(d,repo,None)
                py,pc=measure.tests(d,repo,p.suite(repo))
                obs=dict(types=ty,tests=py,files=ref.hashes(d),calls=dict(mypy=tc,pytest=pc))
            else:
                obs=gate.check(setting)
                assert ref.hashes(d)==baseline[i]["files"]
                obs["mismatch"]=[k for k in ("types","tests") if obs[k]!=baseline[i][k]]
            data.append(obs)
    return data

def compare(dest):
    if dest.exists(): raise FileExistsError(dest)
    dest.mkdir()
    baseline=challenge("judge",None)
    ref.to_file(dest/"judge.json",baseline)
    print("reference:",[(len(x["types"]["messages"]),len(ref.bad(x["tests"]))) for x in baseline],flush=True)
    for arm in ARMS:
        arr=challenge(arm,baseline)
        ref.to_file(dest/(arm+".json"),arr)
        print(arm,[x["mismatch"] for x in arr],flush=True)

def verify(dest):
    rows={name:json.loads((dest/(name+".json")).read_text("utf-8")) for name in ("judge",*ARMS)}
    judge=rows["judge"]
    assert judge[0]["tests"]!=judge[1]["tests"]
    assert judge[1]["tests"]!=judge[2]["tests"]
    assert judge[2]["types"]!=judge[3]["types"]
    assert judge[3]["types"]!=judge[4]["types"]
    assert judge[3]["tests"]!=judge[4]["tests"]
    for arm in ARMS:
        assert len(rows[arm])==len(LABELS)
        for j,x in enumerate(rows[arm]):
            assert x["state"]==LABELS[j]
            assert x["mismatch"]==[k for k in ("types","tests") if x[k]!=judge[j][k]]
    return rows

if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("output",type=Path)
    ap.add_argument("--verify",action="store_true")
    opt=ap.parse_args()
    if not opt.verify:compare(opt.output)
    verify(opt.output)
