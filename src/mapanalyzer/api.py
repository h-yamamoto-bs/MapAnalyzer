"""Stateless loopback API, also serving the built client."""

import secrets
from pathlib import Path
from threading import BoundedSemaphore
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import JSONResponse, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from PIL import Image, UnidentifiedImageError
from pydantic import Field, ValidationError
from pypdfium2 import PdfiumError

from .compare import Comparison, Differences, compare
from .follow import Followed, anchors_type, follow
from .guide import Guided, extract, marks_type
from .hydraulic import Scenario, prepare, simulate
from .inspection import Inspection, inspect
from .network import Graph, Operation, Record, edit, gaps, taps
from .ocr import TextSearch, search
from .schemas import Analysis, Simulation, Updated
from .vision import Settings, analyze

HERE = Path(__file__).resolve().parent
SAMPLES = HERE.parents[1] / "examples"
limit = BoundedSemaphore(1)


class Change(Record):
    graph: Graph
    operations: list[Operation] = Field(default_factory=list, max_length=100)
    gapLimit: int = Field(default=45, ge=1, le=500)


def create_app(token: str, save=None):
    if not token or not token.isascii() or any(ord(c) < 33 or ord(c) > 126 for c in token):
        raise ValueError("ASCII token required")
    auth = HTTPBearer(auto_error=False)

    def verify(creds: Annotated[HTTPAuthorizationCredentials | None, Depends(auth)]):
        if not creds or not secrets.compare_digest(creds.credentials.encode(), token.encode()):
            raise HTTPException(401, "起動時のトークンを確認してください")

    app = FastAPI(title="MapAnalyzer REST API", version="1.3.0", docs_url=None, redoc_url=None)

    @app.middleware("http")
    async def protect(request, call_next):
        if request.method == "POST":
            # Reject unauthenticated uploads before multipart parsing/spooling.
            scheme, _, value = request.headers.get("authorization", "").partition(" ")
            if scheme.lower() != "bearer" or not secrets.compare_digest(value.encode(), token.encode()):
                return JSONResponse({"detail": "起動時のトークンを確認してください"}, 401)
            length = request.headers.get("content-length", "")
            max_mb = 256 if save and request.url.path == "/api/v1/save" else 66
            if request.url.path == "/api/v1/inspect":
                max_mb = 74  # Up to 64 MiB of drawing plus 8 MiB of graph and multipart headers.
            if not length.isdigit() or len(length) > 12 or int(length) > max_mb * 1024 * 1024:
                return JSONResponse({"detail": f"リクエストは {max_mb} MiB 以下にしてください"}, 413)
        response = await call_next(request)
        if save:
            response.headers["X-Map-Save"] = "dialog"
        response.headers.update(
            {
                "Cache-Control": "no-store",
                "Referrer-Policy": "no-referrer",
                "X-Content-Type-Options": "nosniff",
                "X-Frame-Options": "DENY",
                "Content-Security-Policy": "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'",
            }
        )
        return response

    @app.exception_handler(ValueError)
    def bad_value(request, e):
        msg = e.errors()[0]["msg"] if isinstance(e, ValidationError) else str(e)
        return JSONResponse({"detail": msg[:250]}, 422)

    @app.get("/api/v1/health")
    def health():
        return {"status": "ok", "version": app.version}

    deps = [Depends(verify)]
    if save:

        @app.post("/api/v1/save", dependencies=deps, include_in_schema=False)
        def save_local(file: Annotated[UploadFile, File()]):
            try:
                return {"saved": save(file)}
            except OSError as e:
                raise HTTPException(422, "書き込み権限と空き容量を確認してください") from e

    @app.get("/api/v1/examples/{name}", dependencies=deps)
    def example(
        name: Literal[
            "west.pdf",
            "break.pdf",
            "parallel.pdf",
            "color.pdf",
            "scan.jpg",
            "grayworks.jpg",
            "repeated.jpg",
            "symbols.jpg",
            "grayworks-marks.json",
            "repeated-marks.json",
            "dashed.pdf",
            "grated.pdf",
            "grated.png",
            "west.png",
            "book.pdf",
        ],
    ):
        return Response(
            (SAMPLES / name).read_bytes(),
            media_type={
                "jpg": "image/jpeg",
                "png": "image/png",
                "pdf": "application/pdf",
                "json": "application/json",
            }[name.split(".")[-1]],
        )

    @app.get("/api/v1/settings", dependencies=deps)
    def settings():
        return Settings.model_json_schema()

    @app.post("/api/v1/analyze", dependencies=deps, response_model=Analysis)
    def parse(file: Annotated[UploadFile, File()], settings: Annotated[str, Form()] = "{}"):
        """Multipart file plus a JSON string matching GET /api/v1/settings."""
        return with_drawing(file, settings, analyze)

    @app.post("/api/v1/guide", dependencies=deps, response_model=Guided)
    def guided(
        file: Annotated[UploadFile, File()],
        marks: Annotated[str, Form()],
        patterns: Annotated[bool, Form()] = False,
        settings: Annotated[str, Form()] = "{}",
    ):
        """Extract using 1–32 stroke examples. marks is JSON [{x,y,pipe}] in analysis pixels."""
        points = marks_type.validate_json(marks)
        return with_drawing(file, settings, lambda data, s: extract(data, s, points, patterns=patterns))

    @app.post("/api/v1/labels", dependencies=deps, response_model=TextSearch)
    def labels(
        file: Annotated[UploadFile, File()],
        settings: Annotated[str, Form()] = "{}",
        term: Annotated[str, Form(max_length=40)] = "",
    ):
        """Find discharge annotations locally, without changing graph roles."""
        return with_drawing(file, settings, lambda data, s: search(data, s, term))

    @app.post("/api/v1/follow", dependencies=deps, response_model=Followed)
    def follow_plan(
        file: Annotated[UploadFile, File()],
        anchors: Annotated[str, Form()],
        settings: Annotated[str, Form()] = "{}",
    ):
        """Preview centerline between 2–12 anchors. Use a JSON array of [x, y] pairs in analysis pixels."""
        points = anchors_type.validate_json(anchors)
        return with_drawing(file, settings, lambda data, s: follow(data, s, points))

    @app.post("/api/v1/inspect", dependencies=deps, response_model=Inspection)
    def check_ink(
        file: Annotated[UploadFile, File()],
        graph: Annotated[UploadFile | str, File()],
        settings: Annotated[str, Form()] = "{}",
        radius: Annotated[int, Form(ge=0, le=20)] = 2,
        minimum: Annotated[int, Form(ge=1, le=1000)] = 7,
    ):
        """Check edited pipes against the drawing. Send graph as a JSON file or a small form string."""
        value = graph if isinstance(graph, str) else graph.file.read(8 * 1024 * 1024 + 1)
        if len(value) > 8 * 1024 * 1024:
            raise ValueError("配管網は8 MiBまでです")
        network = Graph.model_validate_json(value)
        return with_drawing(file, settings, lambda data, s: inspect(data, s, network, radius, minimum))

    def with_drawing(file, settings, process):
        opts = Settings.model_validate_json(settings)
        if file.size and file.size > 64 * 1024 * 1024:
            raise HTTPException(413, "図面は 64 MiB までです")
        try:
            with limit:
                return process(file.file.read(), opts)
        except (
            PdfiumError,
            UnidentifiedImageError,
            OSError,
            Image.DecompressionBombError,
            ZeroDivisionError,
            EOFError,
        ) as e:
            raise HTTPException(422, "図面を読めません。形式・破損・暗号化を確認してください") from e

    @app.post("/api/v1/compare", dependencies=deps, response_model=Differences)
    def compare_plans(data: Comparison):
        """Bidirectional centerline overlap and unmatched intervals in pixels."""
        return compare(data)

    @app.post("/api/v1/edit", dependencies=deps, response_model=Updated)
    def change(change: Change):
        """Apply operations atomically. An empty list validates a graph and finds gaps."""
        try:
            g = edit(change.graph, change.operations)
        except (KeyError, TypeError, ZeroDivisionError) as e:
            raise HTTPException(422, "対象 ID またはパラメータを確認してください") from e
        return {"graph": g, "gaps": gaps(g, change.gapLimit), "taps": taps(g, change.gapLimit)}

    @app.post("/api/v1/simulate", dependencies=deps, response_model=Simulation)
    def run(scenario: Scenario):
        """Route inflows with EPA SWMM Dynamic Wave. Units m, mm, s, L/s and percent slope."""
        with limit:
            return simulate(scenario)

    @app.post("/api/v1/swmm", dependencies=deps, response_class=Response)
    def inp(scenario: Scenario):
        return Response(
            prepare(scenario)["inp"],
            media_type="text/plain",
            headers={"Content-Disposition": 'attachment; filename="network.inp"'},
        )

    if (HERE / "web").is_dir():
        app.mount("/", StaticFiles(directory=HERE / "web", html=True))
    return app
