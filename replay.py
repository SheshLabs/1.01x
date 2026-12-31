"""Offline replay for the two published 1.01x studies. Python 3.12, standard library."""
import argparse
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
from zipfile import ZipFile

from verify_results import ZIP_SHA256

ROOT = Path(__file__).resolve().parent
PILOT_SHA256 = "ff4f135e9ce05ae0e90d2a07163df7104091a291fe21248ca4fed522069f6577"


def unpack(target, study, archive_name, expected, prefix=""):
    path = ROOT / archive_name
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
            raise ValueError(f"Unexpected contents in {path.name}")
        stream.seek(0)
        with ZipFile(stream) as archive:
            folder = target / study
            folder.mkdir()
            for entry in archive.infolist():
                name = entry.filename.removeprefix(prefix)
                if (not entry.filename.startswith(prefix) or not name or
                        not (folder / name).resolve().is_relative_to(folder.resolve())):
                    raise ValueError(f"Bad archive path: {entry.filename}")
                data = archive.read(entry)
                mirror = ROOT / study / name
                if mirror.is_file() and mirror.read_bytes() != data:
                    raise ValueError(f"{study}/{name} differs from the published version.")
                out = folder / name
                out.parent.mkdir(parents=True, exist_ok=True)
                with out.open("xb") as file:
                    file.write(data)


def prepare(target):
    unpack(target, "repairs", "agent-reuse-v2.zip", ZIP_SHA256, "agent-reuse-v2/")
    unpack(target, "pilot", "agent-reuse-results-v1.zip", PILOT_SHA256)
    print("Both releases checked and unpacked.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--extract", type=Path, metavar="NEW_DIRECTORY",
                        help="leave a working copy with raw runs, reports and sources instead of replaying")
    args = parser.parse_args()
    if args.extract:
        args.extract.mkdir(exist_ok=False)
        prepare(args.extract)
        print("Open", args.extract / "repairs" / "review.html")
        return
    with tempfile.TemporaryDirectory(prefix="one-replay-") as tmp:
        root = Path(tmp)
        prepare(root)
        for study, cmd in [
            ("repairs", ["verify.py"]),
            ("pilot", ["agent.py"]),
            ("pilot", ["score.py", "results"]),
            ("pilot", ["repeat.py", "score", "followup"]),
        ]:
            print(f"\n{study} / {' '.join(cmd)}", flush=True)
            subprocess.run([sys.executable, "-B", "-X", "utf8", *cmd], cwd=root / study, check=True)
        print("\nReplay complete. All decisions and timings came from recorded runs.")


if __name__ == "__main__":
    main()
