"""Public REST response contracts. Coordinates and IDs match the editable graph."""

from pydantic import BaseModel

from .network import Graph
from .vision import Settings


class XY(BaseModel):
    x: float
    y: float


class Label(XY):
    label: str


class Gap(BaseModel):
    a: int
    b: int
    pixels: float
    corner: XY | None = None


class Updated(BaseModel):
    graph: Graph
    gaps: list[Gap]


class Detection(Updated):
    ms: int


class Analysis(BaseModel):
    recommended: str
    reason: str
    pdfStyles: dict[str, int]
    outletLabels: list[Label]
    width: int
    height: int
    image: str
    pages: int
    settings: Settings
    results: dict[str, Detection]
    warnings: list[str]


class Frame(BaseModel):
    t: int
    flows: list[float]
    depths: list[float]
    discharge: list[float]
    flood: float


class Simulation(BaseModel):
    engine: str
    frames: list[Frame]
    error: float
    warnings: list[str]
    conduitIds: list[int]
    junctions: list[int]
    links: list[tuple[int, int, int]]
    outlets: list[int]
    elevations: dict[int, float]
    excluded: int
    assumed: int
    duration: int
    step: int
