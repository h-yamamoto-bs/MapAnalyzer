"""Bootstrap either local web mode or the optional native window."""

import argparse
import hashlib
import subprocess
import sys
import venv
from pathlib import Path

SRC = Path(__file__).resolve().parent


def main():
    if sys.version_info < (3, 11):  # noqa: UP036 - bootstrap runs outside the environment
        raise SystemExit("Python 3.11 以降が必要です。")
    p = argparse.ArgumentParser()
    desktop = (SRC / "mapanalyzer/desktop.py").is_file() and (SRC / "requirements-desktop.txt").is_file()
    p.add_argument(
        "mode",
        nargs="?",
        choices=["web", "app"] if desktop else ["web"],
        default="app" if desktop else "web",
    )
    p.add_argument("--check", action="store_true")
    p.add_argument("--port", type=int, default=0)
    p.add_argument("--no-open", action="store_true")
    opt = p.parse_args()
    env = SRC.parent / ".venv" / f"map-{opt.mode}-{sys.implementation.cache_tag}"
    python = env / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    req = SRC / "requirements.txt"
    target = SRC / "requirements-desktop.txt" if opt.mode == "app" else req
    digest = hashlib.sha256(req.read_bytes() + target.read_bytes()).hexdigest()
    marker = env / ".ready"
    if not python.exists() or not marker.exists() or marker.read_text() != digest:
        print("初回のライブラリを準備しています…", flush=True)
        venv.create(env, with_pip=True)
        subprocess.run(
            [python, "-I", "-m", "pip", "install", "--upgrade", "pip", "setuptools>=84.1.0"], check=True
        )
        subprocess.run([python, "-I", "-m", "pip", "install", "-r", target], check=True)
        marker.write_text(digest)
    if not (SRC / "mapanalyzer/web/index.html").exists():
        raise SystemExit(
            "画面ビルドが見つかりません。src/ui で npm ci と npm run build を実行してください。"
        )
    if opt.check:
        checks = 'import mapanalyzer.api,cv2,pypdfium2,uvicorn; from swmm.toolkit import solver; print("OK - SWMM",solver.swmm_version_info())'
        if opt.mode == "app":
            checks = "import webview;" + checks
        else:
            checks = (
                'import importlib.util; print("pywebview:",importlib.util.find_spec("webview"));' + checks
            )
        command = ["-c", checks]
    else:
        command = ["-m", "mapanalyzer", opt.mode, "--port", str(opt.port)]
        if opt.no_open:
            command.append("--no-open")
    try:
        return subprocess.call([python, "-E", "-s", "-X", "utf8", *command], cwd=SRC)
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
