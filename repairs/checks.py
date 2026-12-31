"""Fresh subprocess for each pytest batch. No plugin autoload, cache or pyc.
Report exactly the data the repair loop uses: node IDs and verdicts, grouped by file.
"""
import contextlib, hashlib, io, json, os, sys
from pathlib import Path

def pytest_check(repo, files):
    import importlib
    root = Path.cwd()
    lib = root if repo == "rich" else root/"src"
    sys.path.insert(0,str(lib))
    # Import the pinned local package ahead of site-packages, including packaging.
    where=importlib.import_module(repo).__file__
    if not Path(where).resolve().is_relative_to(lib.resolve()):
        raise RuntimeError("used installed library")
    import pytest

    class Collector:
        def __init__(self):
            self.rows={file:{} for file in files}
        def pytest_runtest_logreport(self,report):
            if report.when=="call" or report.outcome!="passed":
                file=report.nodeid.split("::",1)[0].replace("\\","/")
                if file not in self.rows:
                    raise RuntimeError("unexpected file "+file)
                self.rows[file][report.nodeid] = report.outcome
        def compact(self):
            out={}
            for file,items in self.rows.items():
                if not items: raise RuntimeError("no tests collected for "+file)
                out[file] = dict(total=len(items), failed=sorted(k for k,v in items.items() if v=="failed"),
                                  skipped=sum(x=="skipped" for x in items.values()),
                                  verdicts=hashlib.sha256(json.dumps(items,sort_keys=True).encode()).hexdigest())
            return out
    plugin=Collector()
    log=io.StringIO()
    # Upstream terminal/golden text fixtures that also fail on unedited revisions
    # in our redirected Windows console. Keep the new regression tests.
    exclusions = [] if repo != "rich" else [
        "--deselect=tests/test_table.py::test_placement_table_box_elements",
        "--deselect=tests/test_text.py::test_no_wrap_no_crop",
        "--deselect=tests/test_text.py::test_render",
        "--deselect=tests/test_markdown.py::test_inline_code",
        "--deselect=tests/test_markdown.py::test_markdown_render",
    ]
    with contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):
        rc=pytest.main(["-c","pytest.ini","-q","--tb=short","--disable-warnings","--color=no",*exclusions,*files], plugins=[plugin])
    if rc not in (0,1) or (os.environ.get("PREFLIGHT") and rc):
        print(log.getvalue()[-3200:],file=sys.stderr)
    if rc not in (0,1): raise RuntimeError(f"pytest exit {rc}")
    actual=plugin.compact()
    assert bool(rc)==any(v["failed"] for v in actual.values())
    print(json.dumps(actual,sort_keys=True))

def guard(name,args):
    if name in {"subprocess.Popen","os.system","os.exec","os.spawn","socket.connect","socket.bind"}:
        raise RuntimeError(f"unexpected operation during test {name}")

if __name__ == "__main__":
    sys.addaudithook(guard)
    pytest_check(sys.argv[1],sys.argv[2:])
