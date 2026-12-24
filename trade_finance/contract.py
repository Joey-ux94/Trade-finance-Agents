"""Load only schemas shipped in this checkout."""

from pathlib import Path


def schema_text(name):
    return (Path(__file__).resolve().parents[1] / "schemas" / name).read_text(encoding="utf-8")
