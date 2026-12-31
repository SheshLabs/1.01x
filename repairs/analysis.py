"""Deterministic, offline paired scoring of the recorded outcomes. Standard library only."""
from pathlib import Path
import argparse, collections, csv, json, math, random, statistics
import experiment as ex
import projects as p
import reference as ref
from reuse import ARMS, TYPE, stamp_for, keys

DRAWS=10_000
def static(c,v):
    """Expected set of input digests. These never enter the measured loop."""
    return {k:keys(item["files"],p.TASKS[c]["repo"]) for k,item in v.items()}

def read(f):
    return json.loads(f.read_text(encoding="utf-8"))

def verdict(e,refset,menu):
    """Rebuild the model inputs, stop rule, edit sequence, cost and comparisons to clean execution."""
    c,arm,seed,repo=e["task"],e["arm"],e["seed"],e["repo"]
    task=p.TASKS[c]
    assert repo==task["repo"] and arm in ARMS and seed in ex.SEEDS
    d=e["decisions"]
    steps=e["gates"]
    assert len(d) in (1,2) and len(steps)==len(d)+2
    expected=["base","red"]+[str(k["selected"]) for k in d]
    assert expected==[s["state"] for s in steps]
    fields=[TYPE,*p.suite(repo)]
    ids=ex.choices(c,seed)
    for j,m in enumerate(d):
        prompt=ex.message(task,menu,ids,steps[j+1]["observed"])
        assert m["order"]==ids and prompt==m["prompt"] and m["seed"]==seed+1000*j
        assert m["selected"]==ids.pop("ABC".index(m["letter"]))
        assert m["tokens"]["completion_tokens"]==1 and m["cpu_ns"]>0
        assert m["tokens"]["total_tokens"]==1+m["tokens"]["prompt_tokens"]
    assert (len(d)==2)==any(steps[2]["observed"].values())
    hashes=static(c,refset)
    history={}
    stale=mismatches=bad_hits=executed=requested=type_hits=module_hits=tcpu=pcpu=book=0
    type_calls=test_calls=0
    edits=[]
    changed_tests=changed_typing=0
    for i,s in enumerate(steps):
        k=s["state"]
        if i:edits.append(task["test" if i==1 else "src"])
        index=stamp_for(arm,k,repo,refset[k]["files"],edits)
        this=refset[k]
        expected_hits={f:history[f][1] for f in fields if f in history and history[f][0]==index[f]}
        if arm in ("fresh","flush"):expected_hits={}
        assert s["hits"]==expected_hits
        run=[f for f in fields if f!=TYPE and f not in expected_hits]
        assert s["executed"]==run and set(s["tests"])==set(p.suite(repo))
        assert ("pytest" in s["calls"])==bool(run)
        assert ("mypy" in s["calls"])==(TYPE not in expected_hits)
        obs=dict(failures=ref.bad(s["tests"]),new_types=ref.regression(steps[0]["types"],s["types"]))
        assert s["observed"]==obs
        type_hits+=TYPE in s["hits"]
        module_hits+=len(s["hits"])-(TYPE in s["hits"])
        requested+=sum(v["total"] for v in this["tests"].values())
        executed+=sum(s["tests"][f]["total"] for f in run)
        book+=s["bookkeeping_ns"]
        for f in fields:
            value=s["types"] if f==TYPE else s["tests"][f]
            good=this["types"] if f==TYPE else this["tests"][f]
            if f in expected_hits:
                src=expected_hits[f]
                assert value==history[f][2]
                stale+=hashes[src][f]!=hashes[k][f]
                bad_hits+=value!=good
            else: history[f]=[index[f],k,value]
            mismatches+=value!=good
            if value!=good:
                changed_tests+=int(f!=TYPE)
                changed_typing+=int(f==TYPE)
        for call,measure in s["calls"].items():
            assert measure["cpu_ns"]>0 and measure["wall_ns"]>0
            if call=="pytest":
                test_calls+=1
                pcpu+=measure["cpu_ns"]
            if call=="mypy":
                type_calls+=1
                tcpu+=measure["cpu_ns"]
    final=refset[expected[-1]]
    assert final["hidden"]==e["hidden"] and len(e["hidden"])==3
    correct_types=not ref.regression(refset["base"]["types"],final["types"])
    correct_tests=not ref.bad(final["tests"])
    correct_hidden=e["hidden"]==["pass"]*3
    solved=int(correct_types and correct_tests and correct_hidden)
    green=not any(steps[-1]["observed"].values())
    assert pcpu+tcpu==e["child_ns"] and e["cpu_ns"]==e["controller_ns"]+e["child_ns"]
    assert e["wall_ns"]>=sum(s["wall_ns"] for s in steps)+sum(x["wall_ns"] for x in d)
    model_ns=sum(x["cpu_ns"] for x in d)
    assert model_ns<=e["controller_ns"]
    return dict(index=e["index"],repo=repo,task=c,seed=seed,arm=arm,solved=solved,
                passed_visible=int(correct_tests and correct_types),observed_green=int(green),
                false_green=int(green and not(correct_types and correct_tests)),
                hidden_fail=int(not correct_hidden),final_option=int(expected[-1]),
                patches=len(d),gates=len(steps),mypy_calls=type_calls,pytest_calls=test_calls,
                input_tokens=sum(x["tokens"]["prompt_tokens"] for x in d),output_tokens=len(d),
                requested_modules=len(steps)*len(p.suite(repo)),type_hits=type_hits,module_hits=module_hits,
                cases_requested=requested,cases_run=executed,stale=stale,mismatches=mismatches,
                mismatch_on_hit=bad_hits,types_mismatched=changed_typing,tests_mismatched=changed_tests,
                cpu_ns=e["cpu_ns"],wall_ns=e["wall_ns"],type_cpu_ns=tcpu,test_cpu_ns=pcpu,
                model_cpu_ns=model_ns,other_cpu_ns=e["controller_ns"]-model_ns,book_wall_ns=book,
                grade_cpu_ns=e["hidden_cost"]["cpu_ns"],grade_wall_ns=e["hidden_cost"]["wall_ns"])

def totals(rows):
    additive=list(rows[0])[list(rows[0]).index("solved"):]
    sums={k:sum(r[k] for r in rows) for k in additive if k!="final_option"}
    n=len(rows)
    sol=sums["solved"]
    out=dict(n=n,**sums,completion=sol/n)
    for clock in ("cpu","wall"):
        seconds=out[clock+"_ns"]/1e9
        out[clock+"_per_correct"]=seconds/sol if sol else None
        out[clock+"_per_run"]=seconds/n
    return out

def aggregate(rows):
    return {a:totals([r for r in rows if r["arm"]==a]) for a in ARMS}

def quantile(xs,p):
    t=(len(xs)-1)*p
    lo=math.floor(t)
    idx=min(lo+1,len(xs)-1)
    return xs[lo]+(xs[idx]-xs[lo])*(t-lo)

def compare(rows,arm,draws=DRAWS):
    by_task={c:{} for c in p.TASKS}
    for r in rows:by_task[r["task"]][r["arm"],r["seed"]]=r
    x="tracked"
    wins=losses=same=0
    for block in by_task.values():
        for s in ex.SEEDS:
            a=block[x,s]; b=block[arm,s]
            wins+=a["solved"]>b["solved"]
            losses+=a["solved"]<b["solved"]
            same+=a["final_option"]==b["final_option"]
    data=[]
    for c in p.TASKS:
        data.append(tuple(sum(by_task[c][a,s][f] for s in ex.SEEDS)
                    for a in (x,arm) for f in ("solved","cpu_ns","wall_ns")))
    groups=[[i for i,c in enumerate(p.TASKS) if p.TASKS[c]["repo"]==r] for r in p.VISIBLE]
    def metrics(sample):
        s,c,w,t,d,y=map(sum,zip(*sample))
        return dict(cpu_ratio=(c*t)/(d*s) if s and t else None,
                    wall_ratio=(w*t)/(y*s) if s and t else None,
                    completion_delta=(s-t)/(len(sample)*len(ex.SEEDS)),
                    cpu_delta_per_run=(c-d)/(1e9*len(sample)*len(ex.SEEDS)))
    point=metrics(data)
    rng=random.Random(20261230)
    dist={k:[] for k in point}
    for _ in range(draws):
        stats=metrics([data[rng.choice(g)] for g in groups for _ in g])
        for k,v in stats.items():
            if v is not None:dist[k].append(v)
    out=dict(wins=wins,losses=losses,same_patch=same)
    for key,v in point.items():
        a=sorted(dist[key])
        out[key]=dict(point=v,defined=len(a),lo=quantile(a,.025) if a else None,hi=quantile(a,.975) if a else None)
    cpu=out["cpu_ratio"]
    out["cost_and_no_loss"]=bool(cpu["defined"]==draws and draws>0 and cpu["point"]<=.9 and cpu["hi"]<1 and not losses)
    return out

def summarize(rows):
    assert len(rows)==len(ex.schedule())
    byrepo={repo:aggregate([r for r in rows if r["repo"]==repo]) for repo in p.VISIBLE}
    totals_=aggregate(rows)
    comparisons={a:compare(rows,a) for a in ARMS if a!="tracked"}
    clean=all(totals_[k]["stale"]==totals_[k]["mismatches"]==0 for k in ("tracked","fresh","flush"))
    passed=clean and all(comparisons[a]["cost_and_no_loss"] for a in ("fresh","flush"))
    return dict(target_met=passed,clean=clean,overall=totals_,paired=comparisons,repositories=byrepo)

def score(folder,refdir,partial=False):
    fixed=ex.check_lock()
    settings=read(folder/"settings.json")
    assert settings["lock"]==fixed and settings["model"]["sha256"]==ex.CHECKSUM
    assert settings["model"]["settings"]==ex.RUNTIME and settings["model"]["sampling"]==ex.SAMPLE
    menus=read(p.ROOT/"menus.json")
    refs=ref.load_ref(refdir)
    for c,v in refs.items():
        assert settings["ref"][c]==ex.file_hash(refdir/(c+".json"))
        ref.check(c,v)
    rows=[]
    expected=ex.schedule()
    for i,(c,s,arm) in enumerate(expected,1):
        path=folder/f"run-{i:03d}.json"
        if partial and not path.exists():break
        data=read(path)
        assert (i,c,s,arm,fixed)==tuple(data[k] for k in ("index","task","seed","arm","protocol"))
        rows.append(verdict(data,refs[c],menus[c]))
    if not partial:
        assert len(list(folder.glob("run-*.json")))==len(expected)
    return rows

def save(out,rows,summary):
    out.mkdir(exist_ok=True)
    with (out/"runs.csv").open("w",encoding="utf8",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    ref.to_file(out/"summary.json",summary)
    ref.to_file(out/"manifest.json",{item.name:ex.file_hash(item) for item in sorted(out.glob("*.json"))
                  if item.name!="manifest.json"}|{f:ex.file_hash(out/f) for f in ("runs.csv","events.jsonl")})

if __name__=="__main__":
    a=argparse.ArgumentParser()
    a.add_argument("folder",type=Path)
    a.add_argument("--reference",type=Path,default=p.ROOT/"reference")
    a.add_argument("--write",action="store_true")
    a.add_argument("--progress",action="store_true")
    args=a.parse_args()
    assert __debug__
    rows=score(args.folder,args.reference,args.progress)
    if args.progress:
        print(len(rows),"recorded and checked,",sum(r["mismatches"] for r in rows if r["arm"]!="exact"),"safe-arm result differences")
    else:
        summary=summarize(rows)
        if args.write:save(args.folder,rows,summary)
        else:
            assert summary==read(args.folder/"summary.json")
            for file,h in read(args.folder/"manifest.json").items():assert ex.file_hash(args.folder/file)==h,file
            print("Hashed logs and summary verified")
        print("10% original criterion:",summary["target_met"])
        for a,r in summary["overall"].items():
            print(a,r["solved"],"/",r["n"],r["cpu_per_correct"],r["wall_per_correct"],"mismatch:",r["mismatches"])
        print(json.dumps(summary["paired"],indent=2))
