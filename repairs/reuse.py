"""Pre-call scope checks. This is a closed workload with fixed tools, environment and test roots."""
from pathlib import Path
import hashlib, json, time, os
from projects import suite, digest, pkg
from measure import tests, types
from reference import hashes, bad, regression

ARMS=("fresh","flush","exact","simple","tracked")
TYPE="@mypy"

def keys(files,repo):
    """One key for package-wide typing, one per independently requested pytest module.

    Static footprints were fixed following inspection of the selected imports. All package
    files are deliberately charged to all consumers. Tests use shared support, including
    test_version.py, and their own file. No external versions change during an episode.
    """
    chosen=suite(repo)
    package={f:h for f,h in files.items() if not f.startswith("tests/") and f!="pytest.ini" and f!="mypy.ini"}
    shared={f:h for f,h in files.items() if f.startswith("tests/") and f not in chosen}
    def stamp(x):
        return digest(json.dumps(x,sort_keys=True,separators=(",",":")).encode())
    all_code=stamp(package)
    out={TYPE:stamp((TYPE,all_code,files["mypy.ini"]))}
    common=stamp((all_code,shared,files["pytest.ini"]))
    for f in chosen:
        out[f]=stamp((common,f,files[f]))
    return out

def stamp_for(arm, state, repo, files, edits):
    tools=[TYPE,*suite(repo)]
    if arm=="fresh":return {f:state for f in tools}
    if arm=="flush":return {f:len(edits) for f in tools}
    if arm=="exact":return {f:f for f in tools}
    if arm=="simple":
        # Only the explicitly announced test module changed at the second checkpoint.
        # At all production or unknown edits re-issue every tool.
        return {key:tuple(e for e in edits if e not in suite(repo) or e==key) for key in tools}
    if arm=="tracked":return keys(files,repo)
    raise ValueError(arm)

class Gate:
    def __init__(self,tree,repo,arm,native):
        self.tree=tree
        self.repo=repo
        self.native=native
        self.arm=arm
        self.edits=[]
        self.items={}
        self.base=None
        self.previous={}
        self.generation=0

    def write(self,f,body):
        path=self.tree/f
        ts=int(path.stat().st_mtime)+1
        path.write_bytes(body)
        # Protect mypy's native incremental cache even on equal-length rewrites.
        ts=max(ts,int(time.time()))
        os.utime(path,(ts,ts))
        self.edits.append(f)
        if self.arm=="flush":self.items.clear()

    def check(self,state):
        start=time.perf_counter_ns()
        if self.arm=="fresh":self.items.clear()
        files=hashes(self.tree) if self.arm=="tracked" else None
        if files is not None:
            # If an external edit preserves file size and coarse modification time,
            # do not let a native timestamp shortcut hide a content change.
            stamps={f:(h,int((self.tree/f).stat().st_mtime),(self.tree/f).stat().st_size)
                    for f,h in files.items() if not f.startswith("tests/") and f!="pytest.ini"}
            if self.previous and (stamps.keys()!=self.previous.keys() or any(
                    old[0]!=stamps[f][0] and (f=="mypy.ini" or old[1:]==stamps[f][1:])
                    for f,old in self.previous.items())):
                self.generation+=1
            self.previous=stamps
        fp=stamp_for(self.arm,state,self.repo,files,self.edits)
        prior={k:self.items[k][2] for k in fp if k in self.items and fp[k]==self.items[k][0]}
        needed=[f for f in suite(self.repo) if f not in prior]
        lookup_ns=time.perf_counter_ns()-start
        calls={}
        produced={}
        if TYPE not in prior:
            cache=self.native if not self.generation else self.native.with_name("native-"+str(self.generation))
            produced[TYPE],calls["mypy"]=types(self.tree,self.repo,cache)
        if needed:
            result,calls["pytest"]=tests(self.tree,self.repo,needed)
            produced.update(result)
        fill=time.perf_counter_ns()
        for k,v in produced.items():
            self.items[k]=(fp[k],v,state)
        fill_ns=time.perf_counter_ns()-fill
        ty=self.items[TYPE][1]
        ts={f:self.items[f][1] for f in suite(self.repo)}
        if self.base is None:self.base=ty
        obs=dict(failures=bad(ts),new_types=regression(self.base,ty))
        return dict(state=state,hits=prior,executed=needed,types=ty,tests=ts,generation=self.generation,
                    calls=calls,observed=obs,bookkeeping_ns=lookup_ns+fill_ns,
                    wall_ns=time.perf_counter_ns()-start)
