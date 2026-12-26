"""Say what every displayed company is for and link its official site, or state why there is none."""

import re

from .amounts import _visible

_SITES = {
    "official": {"url", "source_id", "access"},
    # The company has no site of its own. The page of its parent or its brand explains it.
    "related": {"url", "source_id", "access", "owner"},
    "none_found": {"reason"},
    "withheld": {"reason"},
    "not_a_company": set(),
}
_PLACES = ("investor_filing", "ownership_declaration", "investee_filing", "public_register", "joint_release", "press")
_HOST = re.compile(r"(?=.{4,253}\Z)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}")
_PATH = re.compile(r"(?:/[A-Za-z0-9._~-]+)*/?")
_LOCAL = ("localhost", "local", "internal", "test", "invalid", "lan", "home", "onion")
# A short link hides where it leads.
_SHORT = ("bit.ly", "t.co", "tinyurl.com", "goo.gl", "lnkd.in", "ow.ly", "is.gd", "buff.ly", "rebrand.ly", "cutt.ly")
PROFILE_NOTICE = ("Checks that every company has a role with a source and a safe link or a reason. It does not open the "
                  "links or check that a site belongs to the company.")


def _site(value):
    """Accept a plain https address only, so that the text on screen is where the link leads."""
    if not isinstance(value, str) or not value.startswith("https://") or len(value) > 300:
        raise ValueError("expected an https address")
    host, slash, path = value[8:].partition("/")
    if not _HOST.fullmatch(host) or "xn--" in host or not _PATH.fullmatch(slash + path):
        raise ValueError("unsafe address: use the plain https page without user, port, parameters or encoded characters")
    if host.rsplit(".", 1)[-1] in _LOCAL or set(path.split("/")) & {".", ".."}:
        raise ValueError("unsafe address: local host or relative path")
    if any(host == short or host.endswith("." + short) for short in _SHORT):
        raise ValueError("unsafe address: a short link hides its destination")
    return value, host.removeprefix("www.")


def _sentence(value, label, limit=400):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(f"expected text for {label}")
    return _visible(value)


def _fields(value, keys, label):
    if not isinstance(value, dict) or set(value) != keys:
        raise ValueError(f"invalid fields in {label}")
    return value


def _names(value, label, minimum):
    if not isinstance(value, list) or not minimum <= len(value) <= 300:
        raise ValueError(f"invalid list of {label}")
    return [_sentence(v, label, 120) for v in value]


def _website(raw, known, flagged):
    status = raw.get("status") if isinstance(raw, dict) else None
    if not isinstance(status, str) or status not in _SITES:
        raise ValueError("invalid website status")
    _fields(raw, {"status", *_SITES[status]}, "website")
    out = {"status": status, "url": None, "host": None, "owner": None, "opened": None, "reason": None, "source_id": None}
    if "url" in raw:
        if flagged:
            raise ValueError("withhold the link of a company flagged by compliance")
        out["url"], out["host"] = _site(raw["url"])
        if not isinstance(raw["source_id"], str) or raw["source_id"] not in known:
            raise ValueError("missing or unknown source for website")
        if raw["access"] not in ("opened", "address_only"):
            raise ValueError("invalid website access")
        out.update(source_id=raw["source_id"], opened=raw["access"] == "opened")
        if status == "related":
            out["owner"] = _sentence(raw["owner"], "website owner", 120)
    elif "reason" in raw:
        out["reason"] = _sentence(raw["reason"], "website reason")
    return out


def _profile(raw, known, flagged):
    _fields(raw, {"name", "purpose", "basis", "source_ids", "gap", "website"}, "profile")
    name, sources, gap = _sentence(raw["name"], "name", 120), raw["source_ids"], raw["gap"]
    if not isinstance(sources, list) or len(sources) > 20 or any(not isinstance(s, str) or s not in known for s in sources):
        raise ValueError("unknown source for purpose")
    if raw["purpose"] is None:
        _fields(gap, {"searched", "question"}, "purpose gap")
        places = gap["searched"]
        if not isinstance(places, list) or any(not isinstance(p, str) or p not in _PLACES for p in places) or len(set(places)) < 2:
            raise ValueError("an unknown purpose needs at least two different places searched")
        if sources or raw["basis"] is not None:
            raise ValueError("source or basis supplied for a missing purpose")
        gap = {"searched": list(dict.fromkeys(places)), "question": _sentence(gap["question"], "question")}
    else:
        _sentence(raw["purpose"], "purpose", 300)
        if not sources or gap is not None:
            raise ValueError("a known purpose needs a source and no gap")
        if raw["basis"] not in ("fact", "inference"):
            raise ValueError("invalid basis")
    website = _website(raw["website"], known, name in flagged)
    return {"name": name, "purpose": raw["purpose"], "basis": raw["basis"], "source_ids": list(dict.fromkeys(sources)),
            "gap": gap, "website": website}


def review_profiles(config):
    """Return one profile per company and list each displayed name that still has none."""
    _fields(config, {"companies", "flagged_companies", "source_ids", "profiles"}, "profile review")
    shown = list(dict.fromkeys(_names(config["companies"], "company", 1)))
    flagged = set(_names(config["flagged_companies"], "flagged company", 0))
    if flagged - set(shown):
        raise ValueError("a flagged company is not in the list of companies")
    known = config["source_ids"]
    if (not isinstance(known, list) or not 0 < len(known) <= 500
            or any(not isinstance(v, str) or not re.fullmatch(r"[A-Za-z0-9._-]{1,64}", v) for v in known)):
        raise ValueError("invalid source_ids")
    if not isinstance(config["profiles"], list) or len(config["profiles"]) > 300:
        raise ValueError("invalid list of profiles")
    profiles, owned = {}, {}
    for raw in config["profiles"]:
        row = _profile(raw, set(known), flagged)
        if row["name"] in profiles:
            raise ValueError("duplicate profile")
        if row["name"] not in shown:
            raise ValueError("profile for a company that is not displayed")
        if row["website"]["status"] == "official":
            address = row["website"]["url"].rstrip("/").replace("https://www.", "https://")
            if address in owned:
                raise ValueError("one official site cannot serve two companies, use related")
            owned[address] = row["name"]
        profiles[row["name"]] = row
    missing = [name for name in shown if name not in profiles]
    return {"schema_version": "1.0", "complete": not missing, "missing": missing,
            "profiles": [profiles[name] for name in shown if name in profiles],
            "not_opened": [n for n, p in profiles.items() if p["website"]["opened"] is False],
            "requires_review": True, "notice": PROFILE_NOTICE}
