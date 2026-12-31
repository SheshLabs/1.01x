"""Pinned source and test fixtures for the four upstream projects. No setup.py is run."""
from pathlib import Path
import os, sys, json, subprocess, shutil, io, tarfile, hashlib

ROOT = Path(__file__).resolve().parent
LAB = Path(os.environ.get("SHESH_LAB", ROOT / ".work")).resolve()
TASKS = json.loads((ROOT / "tasks.json").read_text(encoding="utf-8"))
VISIBLE = {
    "packaging": "markers specifiers utils",
    "click": "options shell_completion defaults",
    "humanize": "filesize number",
    "rich": "table pretty text markdown",
}
def suite(repo):
    return ["tests/test_" + s + ".py" for s in VISIBLE[repo].split()]

def pkg(repo):
    return "rich" if repo == "rich" else "src/" + repo

def git(repo,*args):
    return subprocess.check_output(["git","-C",str(LAB / repo),*args],timeout=90)

def grab(row, path, after=True):
    return git(row["repo"], "show", (row["commit"] if after else row["parent"]) + ":" + path)

def fetch():
    LAB.mkdir(parents=True,exist_ok=True)
    for r in {x["repo"]:x for x in TASKS.values()}.values():
        if not (LAB / r["repo"]).exists():
            subprocess.run(["git","-c","core.autocrlf=false","clone","--no-tags","--depth=260",
                           "--branch",r["tag"],r["upstream"]+".git",str(LAB / r["repo"])],check=True)
    for r in TASKS.values():
        found = git(r["repo"],"rev-parse",r["commit"]+"^").decode().strip()
        assert found == r["parent"]

def prepare(c,out):
    t = TASKS[c]
    repo = t["repo"]
    assert t["test"] in suite(repo)
    out.mkdir(parents=True,exist_ok=False)
    tree = git(repo, "archive", "--format=tar", t["parent"], pkg(repo), "tests")
    with tarfile.open(fileobj=io.BytesIO(tree)) as tf:
        for m in tf:
            if not m.isfile() or ".." in Path(m.name).parts or Path(m.name).is_absolute():
                continue
            # Only the Python modules, package markers and the tests in the protocol.
            if m.name.startswith("tests/"):
                support=["tests/conftest.py","tests/__init__.py"]
                if repo=="packaging": support.append("tests/test_version.py")
                if m.name not in suite(repo)+support: continue
            elif not m.name.endswith((".py",".pyi","py.typed")): continue
            p = out / m.name
            p.parent.mkdir(parents=True,exist_ok=True)
            p.write_bytes(tf.extractfile(m).read())
    for f in suite(repo):
        assert (out / f).exists(),f
    if repo == "humanize":
        # Supply a deterministic version in lieu of building an sdist with generated metadata.
        path = out / "src/humanize-0.0.dev0.dist-info"
        path.mkdir()
        (path/"METADATA").write_bytes(b"Metadata-Version: 2.1\nName: humanize\nVersion: 0.0.dev0\n")
        (out/"src/humanize/_version.py").write_bytes(b'__version__ = "0.0.dev0"\n')
    (out/"mypy.ini").write_bytes((ROOT/"mypy.ini").read_bytes())
    (out/"pytest.ini").write_bytes((ROOT/"pytest.ini").read_bytes())
    return out

def digest(b):
    return hashlib.sha256(b).hexdigest()

if __name__ == "__main__":
    fetch()
    print("All upstream fix and first-parent IDs match tasks.json")
