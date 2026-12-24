"""Load only schemas shipped in this checkout."""

from pathlib import Path


def schema_text(name):
    if name not in ("review.schema.json", "working-capital.schema.json"):
        raise ValueError("unknown schema")
    path = Path(__file__).resolve().parents[1] / "schemas" / name
    if path.resolve() != path or not path.is_file():
        raise ValueError("expected a bundled schema")
    return path.read_text(encoding="utf-8")
