"""Web server has no imports from the optional window adapter in web mode."""

import argparse
import os
import secrets
import socket
import threading
import time
import webbrowser
from urllib.parse import quote

import uvicorn

from .api import create_app


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["web", "app"], default="web", nargs="?")
    ap.add_argument("--port", type=int, default=0)
    ap.add_argument("--no-open", action="store_true")
    args = ap.parse_args()
    token = os.environ.get("MAPANALYZER_TOKEN") or secrets.token_urlsafe(32)
    sock = socket.socket()
    if os.name != "nt":
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("127.0.0.1", args.port))
    url = f"http://127.0.0.1:{sock.getsockname()[1]}/#token={quote(token, safe='')}"
    save = None
    if args.mode == "app":
        from .desktop import save, window
    server = uvicorn.Server(uvicorn.Config(create_app(token, save), access_log=False, log_level="warning"))
    print("MapAnalyzer", url, flush=True)
    if args.mode == "web":
        if not args.no_open:
            threading.Timer(0.7, webbrowser.open, args=[url]).start()
        server.run(sockets=[sock])
    else:
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        while thread.is_alive() and not server.started:
            time.sleep(0.02)
        if not server.started:
            raise SystemExit("起動できませんでした")
        try:
            window(url)
        finally:
            server.should_exit = True
            thread.join(5)


if __name__ == "__main__":
    main()
