"""Check the trade finance reading of an exposure map. It never changes a score."""

import re

from .amounts import _visible

_AREAS = ("receivables", "payables", "inventory", "advance_guarantee", "standby_guarantee",
          "documentary_credit", "group_limit")
_EFFECTS = ("reinforces", "limits", "partner_need", "none", "unknown")
_KEYS = {"area", "effect", "entity_ids", "basis", "reason", "question", "source_ids"}


def _ids(value, known, limit=60):
    if not isinstance(value, list) or len(value) > limit or any(not isinstance(v, str) or v not in known for v in value):
        raise ValueError("unknown entity or source in an impact")
    return list(dict.fromkeys(value))


def review_impacts(config):
    """Require one explicit answer per trade finance area, with evidence or a question."""
    if not isinstance(config, dict) or set(config) != {"entity_ids", "source_ids", "impacts"}:
        raise ValueError("invalid fields in impact review")
    known = []
    for key in ("entity_ids", "source_ids"):
        rows = config[key]
        if (not isinstance(rows, list) or not 0 < len(rows) <= 500
                or any(not isinstance(v, str) or not re.fullmatch(r"[A-Za-z0-9._-]{1,64}", v) for v in rows)):
            raise ValueError(f"invalid {key}")
        known.append(set(rows))
    if not isinstance(config["impacts"], list) or len(config["impacts"]) > 40:
        raise ValueError("invalid list of impacts")
    out = []
    for raw in config["impacts"]:
        if not isinstance(raw, dict) or set(raw) != _KEYS:
            raise ValueError("invalid fields in impact")
        for key, options in (("area", _AREAS), ("effect", _EFFECTS), ("basis", ("fact", "inference"))):
            if not isinstance(raw[key], str) or raw[key] not in options:
                raise ValueError(f"invalid {key}")
        for key in ("reason", "question"):
            if not isinstance(raw[key], str) or not raw[key].strip() or len(raw[key]) > 400:
                raise ValueError(f"expected text for {key}")
            _visible(raw[key])
        entities, sources = _ids(raw["entity_ids"], known[0]), _ids(raw["source_ids"], known[1])
        if raw["effect"] != "unknown" and not sources:
            raise ValueError("an impact needs a source unless its effect is unknown")
        if raw["effect"] in ("reinforces", "limits", "partner_need") and not entities:
            raise ValueError("an impact must name the companies behind it")
        out.append({**raw, "entity_ids": entities, "source_ids": sources,
                    # Another company's need belongs to that company's own review.
                    "separate_review": raw["effect"] == "partner_need"})
    if len({row["area"] for row in out}) != len(_AREAS):
        raise ValueError("every trade finance area needs an explicit answer")
    return {"schema_version": "1.0", "impacts": sorted(out, key=lambda row: _AREAS.index(row["area"])),
            "score_change": None, "requires_review": True}
