"""Package tracked sources. No working files, caches, local projects or untracked drawings."""

import hashlib
import subprocess
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "dist"
OUT.mkdir(exist_ok=True)
files = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().strip("\0").split("\0")
assert "src/mapanalyzer/web/index.html" in files
web_excludes = {"src/mapanalyzer/desktop.py", "src/requirements-desktop.txt"}
for name in ["MapAnalyzer", "MapAnalyzer-Web"]:
    path = OUT / f"{name}.zip"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for f in files:
            if name.endswith("-Web") and f in web_excludes:
                continue
            if f.startswith(".github/"):
                continue
            z.write(ROOT / f, f"{name}/{f}")
    with zipfile.ZipFile(path) as z:
        assert z.testzip() is None
    print(path.name, hashlib.sha256(path.read_bytes()).hexdigest())
