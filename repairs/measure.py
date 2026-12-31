"""Time the controller in process and add child kernel+user CPU including startup."""
import os,sys,subprocess,time,json,ctypes,sysconfig
from pathlib import Path
from projects import ROOT,pkg
if os.name=="nt":
    from ctypes import wintypes
    _times=ctypes.WinDLL("kernel32",use_last_error=True).GetProcessTimes
    _times.argtypes=[wintypes.HANDLE]+[ctypes.POINTER(ctypes.c_ulonglong)]*4
    _times.restype=wintypes.BOOL
    def child_ns(proc):
        times=[ctypes.c_ulonglong() for _ in range(4)]
        if not _times(int(proc._handle),*(ctypes.byref(v) for v in times)):
            raise ctypes.WinError(ctypes.get_last_error())
        return (times[2].value+times[3].value)*100
else:
    import resource
    def child_ns(proc):
        x = resource.getrusage(resource.RUSAGE_CHILDREN)
        return int((x.ru_utime+x.ru_stime)*1e9)

def execute(cwd,args,allowed=(0,),debug=False):
    t=time.perf_counter_ns()
    env={k:os.environ[k] for k in ("SystemRoot","SYSTEMROOT","WINDIR","PATH","TEMP","TMP","HOME","USERPROFILE","LOCALAPPDATA","APPDATA","SYSTEMDRIVE","COMSPEC") if k in os.environ}
    env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONUTF8="1",PYTHONHASHSEED="17",
               PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",COLUMNS="80",LINES="25",OPENBLAS_NUM_THREADS="1",
               OMP_NUM_THREADS="1",PYTHONNOUSERSITE="1",TZ="UTC")
    if debug:env["PREFLIGHT"]="1"
    base=0 if os.name=="nt" else child_ns(None)
    # A Windows venv python.exe is a redirector. Start the actual interpreter so
    # GetProcessTimes measures the tool itself. Use only this venv's packages.
    env["PYTHONPATH"]=sysconfig.get_path("purelib")
    exe=sys._base_executable if os.name=="nt" else sys.executable
    with subprocess.Popen([exe,"-S","-B","-X","utf8",*map(str,args)],cwd=cwd,
            stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=env) as p:
        try:
            so,se=p.communicate(timeout=120)
        except BaseException:
            if p.poll() is None:p.kill()
            p.communicate()
            raise
        cpu=child_ns(p)-base
        if p.returncode not in allowed:
            raise RuntimeError(f"Exit {p.returncode}: {so[-2800:]!r} {se[-1900:]!r}")
        if debug and se:
            print(se.decode("utf8","replace")[-1100:])
        if cpu<=0: raise ValueError("unmeasured child CPU time")
        return so.decode("utf8").replace("\r",""),dict(wall_ns=time.perf_counter_ns()-t,cpu_ns=cpu,exit=p.returncode)

def types(cwd,repo,cache):
    mode=["--cache-dir",str(cache)] if cache else ["--no-incremental","--cache-dir",os.devnull]
    out,cost=execute(cwd,["-m","mypy","--config-file","mypy.ini","--no-error-summary",
                          "--no-site-packages",*mode,pkg(repo)],(0,1))
    messages=sorted(x.replace("\\","/") for x in out.strip().splitlines())
    if cost["exit"] and not messages:raise ValueError("missing diagnostic")
    return dict(exit=cost["exit"],messages=messages),cost

def tests(cwd,repo,files,debug=False):
    out,cost=execute(cwd,[ROOT/"checks.py",repo,*files],debug=debug)
    results=json.loads(out)
    assert set(files)==set(results)
    return results,cost
