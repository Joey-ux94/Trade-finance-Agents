"""Check that a finished brief or cockpit lists its sources and references its figures."""

import re
import unicodedata

MAX_FINDINGS = 200
NOTICE = ("Checks that references are present and listed. It does not verify that a figure is correct "
          "or that the source supports it. Figures without a unit are not detected.")

_ID = re.compile(r"[A-Za-z0-9._-]{1,64}")
_BRACKET = re.compile(r"\[([^\[\]\n]{1,200})\](?!\()")
_UNIT = (r"(?:%|€|\$|£|¥|(?:k|m|md|mds|bn|mn|tn)\s?(?:€|\$|£)|(?:eur|usd|gbp|chf|jpy|cny)\b"
         r"|(?:billions?|millions?|trillions?|milliards?|bn|mn|mds?|bps|bp|pb|days?|jours?|months?|mois|x)\b)")
_FIGURE = re.compile(
    rf"(?<![\w.,])\d[\d.,' ]{{0,30}}(?<=\d)\s?{_UNIT}"
    r"|(?:€|\$|£|¥|\b(?:eur|usd|gbp|chf|jpy|cny))\s?\d", re.I)
_ENTRY = re.compile(r"[\s|>*_-]{0,12}\[?([A-Za-z0-9._-]{1,64})\]?[\s|*_:.,-]{1,12}(?=\S)")


def _registry(rows, supplied):
    if not isinstance(rows, list) or not 0 < len(rows) <= 500 or not isinstance(supplied, list):
        raise ValueError("expected a source registry and a list of supplied report IDs")
    titles = {}
    for row in rows:
        name, title = (row.get("source_id"), row.get("title")) if isinstance(row, dict) else (None, None)
        if (not isinstance(name, str) or not _ID.fullmatch(name) or name in titles
                or not isinstance(title, str) or not title.strip()):
            raise ValueError("invalid or duplicate registry entry")
        titles[name] = _plain(title)
    if any(not isinstance(name, str) or name not in titles for name in supplied):
        raise ValueError("supplied report missing from the registry")
    return titles


def _plain(text):
    return " ".join(unicodedata.normalize("NFKC", text).split()).casefold()


def _references(line, titles):
    """Return known IDs and whether the line also names an unregistered one."""
    known, unknown = set(), False
    for match in _BRACKET.finditer(line):
        for position, part in enumerate(re.split(r"[,;]", match[1])):
            token = part.strip()
            if token in titles:
                known.add(token)
            # Later parts can be locators, such as "p. 12" or "Note 7".
            elif re.fullmatch(r"[A-Z]{1,8}-?\d{1,6}" if position else r"(?=.*[A-Za-z])(?=.*\d)[\w.-]{1,64}", token):
                unknown = True
    return known, unknown


def _entry(line, titles):
    match = _ENTRY.match(line)
    name = match[1] if match else None
    return name if name in titles and titles[name] in _plain(line[match.end():]) else None


def check_sources(document, source_registry, supplied_report_ids):
    """Give one visible block per line. Findings carry line numbers, never document text."""
    if not isinstance(document, str) or not document.strip():
        raise ValueError("expected document text")
    titles = _registry(source_registry, supplied_report_ids)
    lines, findings, cited, listed = [], [], set(), set()
    for number, raw in enumerate(document.split("\n"), 1):
        # Invisible marks can split a figure so that it escapes the check. Report them, then read the line without them.
        line = "".join(ch for ch in raw if unicodedata.category(ch) not in ("Cc", "Cf", "Cs", "Zl", "Zp") or ch in "\t\r")
        if line != raw:
            findings.append(("hidden_characters", number))
        lines.append(unicodedata.normalize("NFKC", line))
    heading = None  # A heading with a figure must be sourced by the next block.
    for number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        name = _entry(line, titles)
        if name:
            listed.add(name)
            if heading:
                findings.append(("figure_without_source", heading))
                heading = None
            continue
        known, unknown = _references(line, titles)
        cited |= known
        if unknown:
            findings.append(("unknown_source", number))
        if heading and not known:
            findings.append(("figure_without_source", heading))
        heading = None
        if not known and _FIGURE.search(line):
            if re.match(r"\s{0,3}#{1,6}\s", line):
                heading = number
            else:
                findings.append(("figure_without_source", number))
    if heading:
        findings.append(("figure_without_source", heading))
    result = [{"code": code, "line": number, "source_id": None} for code, number in findings]
    for name in titles:
        if name not in listed:
            result.append({"code": "source_not_listed", "line": None, "source_id": name})
        if name not in cited:
            result.append({"code": "source_never_cited", "line": None, "source_id": name})
    # Registry gaps come first so that a long document cannot push them out of the report.
    result.sort(key=lambda item: (item["line"] is not None, item["line"] or 0))
    return {
        "complete": not result, "finding_count": len(result), "findings": result[:MAX_FINDINGS],
        "external_source_ids": [name for name in titles if name not in supplied_report_ids],
        "notice": NOTICE,
    }
