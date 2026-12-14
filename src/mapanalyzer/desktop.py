"""Optional window. Only the native file picker can determine a save path."""

from pathlib import Path
from shutil import copyfileobj
from threading import Lock

import webview

gate = Lock()


def save(file):
    name = Path(file.filename or "").name
    if name not in (
        "MapAnalyzer.map.json",
        "network.json",
        "lines.csv",
        "simulation.json",
        "simulation.csv",
        "network.rpt",
        "network.inp",
        "drainage.png",
    ):
        raise ValueError("未対応のファイルです")
    with gate:
        paths = webview.windows[0].create_file_dialog(webview.FileDialog.SAVE, save_filename=name)
        if not paths:
            return False
        dest = Path(paths if isinstance(paths, str) else paths[0])
        with dest.open("wb") as f:
            copyfileobj(file.file, f)
        return True


def window(url):
    webview.create_window("MapAnalyzer", url, width=1460, height=930, min_size=(960, 660))
    webview.start()
