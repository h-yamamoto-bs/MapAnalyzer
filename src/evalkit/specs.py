"""Export public schemas from the Web API. Run from root with PYTHONPATH=src."""

import json
from pathlib import Path

from mapanalyzer.api import create_app
from mapanalyzer.vision import Settings

DOCS = Path(__file__).resolve().parents[2] / "docs"


def specs():
    return {"openapi": create_app("schema-export").openapi(), "settings.schema": Settings.model_json_schema()}


if __name__ == "__main__":
    for name, value in specs().items():
        (DOCS / (name + ".json")).write_text(
            json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
