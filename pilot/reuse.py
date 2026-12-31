"""A file-read interceptor for a closed workspace, independent of the LLM and UI.

Only cache read_text(name). All writes must pass through write_text so that
versions are authoritative. Tests, edits and unknown tools are never cached.
"""
from pathlib import Path
from time import perf_counter_ns

ARMS = ("fresh", "exact", "flush", "tracked")


class Workspace:
    def __init__(self, root, arm):
        if arm not in ARMS:
            raise ValueError(arm)
        self.root = Path(root)
        self.arm = arm
        self.versions = {}
        self.cache = {}
        self.events = []
        self.bookkeeping_ns = 0

    def path(self, name):
        if not name or Path(name).name != name or name in (".", ".."):
            raise ValueError("Expected a fixture filename")
        return self.root / name

    def write_text(self, name, text, actor="agent"):
        self.path(name).write_text(text, encoding="utf-8", newline="\n")
        start = perf_counter_ns()
        self.versions[name] = self.versions.get(name, 0) + 1
        if self.arm == "flush":
            self.cache.clear()
        self.bookkeeping_ns += perf_counter_ns() - start
        self.events.append({"tool": "write", "actor": actor, "path": name,
                            "version": self.versions[name], "content": text})

    def read_text(self, name):
        start = perf_counter_ns()
        current = self.versions.get(name, 0)
        entry = self.cache.get(name)
        hit = entry is not None and (self.arm != "tracked" or entry[0] == current)
        self.bookkeeping_ns += perf_counter_ns() - start
        elapsed = 0
        if not hit:
            start = perf_counter_ns()
            text = self.path(name).read_text(encoding="utf-8")
            elapsed = perf_counter_ns() - start
            start = perf_counter_ns()
            entry = (current, text)
            if self.arm != "fresh":
                self.cache[name] = entry
            self.bookkeeping_ns += perf_counter_ns() - start
        version, text = entry
        # Audit fields are recorded after the decision and never shown to the model.
        self.events.append({"tool": "read", "path": name, "version": version,
                            "current": current, "hit": hit, "disk_ns": elapsed, "content": text})
        return text
