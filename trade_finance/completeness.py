"""Check that every fact shown on screen reaches every exported file."""

import re
import unicodedata

from .citations import _FIGURE, _UNIT

_REFERENCE = re.compile(r"\[[A-Za-z]{1,8}-?\d{1,6}(?:[,;][^\[\]]{0,200})?\]")
_IDENTIFIER = re.compile(r"[A-Za-z]{1,8}-?\d{1,6}")
_UNITS = {"jour", "jours", "day", "days", "mois", "month", "months"}
_POINT, _MINUS, _GAP = "\x00", "\x01", "\x02"
_MEASURE = re.compile(rf"(?<![\d{_POINT}])({_MINUS}?)(\d{{1,64}})(?:{_POINT}(\d{{1,64}}))?\s*({_UNIT})")
MAX_HITS = 1000
COMPLETENESS_NOTICE = ("Checks that each visible text or its figures appear in each file. It does not check that they are "
                       "correct, that they carry the right unit or that the layout is readable.")


def _clean(text):
    """Drop accents, invisible marks and source references. Keep decimal points and minus signs distinct."""
    text = "".join("\n" if ch == "\n" else " " if ch.isspace() else ch for ch in unicodedata.normalize("NFKD", text)
                   if ch.isspace() or unicodedata.category(ch) not in ("Cc", "Cf", "Cs", "Mn"))
    text = _REFERENCE.sub(" ", text).casefold()
    text = re.sub(r"(?<=\d) (?=\d{3}(?!\d))", "", text)
    text = re.sub(r"(?<=\d)[.,](?=\d)", _POINT, text)
    return re.sub(r"(?<!\w)[-\u2212](?=\d)", _MINUS, text)


def _key(text):
    # Keep two separate numbers apart, such as "2023. 7,4".
    text = re.sub(rf"(?<=\d)[^\w{_POINT}]+(?=\d)", _GAP, text)
    return re.sub(rf"[^\w%$€£¥{_POINT}{_MINUS}{_GAP}]|_", "", text)


def _numbers(text):
    out = set()
    for sign, whole, part in re.findall(rf"({_MINUS}?)(\d+)(?:{_POINT}(\d+))?", text):
        out.add((sign, whole.lstrip("0") or "0", part.rstrip("0")))
    return out


def _words(text):
    return set(re.findall(r"[^\W\d_]{3,}", text)) - _UNITS


def _measures(text):
    """Keep explicit units tied to the number they qualify, even in a short label."""
    out = {}
    for sign, whole, part, unit in _MEASURE.findall(text):
        number = (sign, whole.lstrip("0") or "0", part.rstrip("0"))
        unit = "".join(unit.split())
        if unit in _UNITS:
            unit = "day" if unit.startswith(("day", "jour")) else "month"
        out.setdefault(number, set()).add(unit)
    return out


def _found(key, hay):
    """Find the text without accepting 5% inside 35% or 1.3 inside 11.35."""
    start = hay.find(key)
    for _ in range(MAX_HITS):
        if start < 0:
            return False
        before, after = hay[max(0, start - 1):start], hay[start + len(key):start + len(key) + 1]
        if not (key[0].isdigit() and (before.isdigit() or before in (_POINT, _MINUS) and before)
                or key[-1].isdigit() and (after.isdigit() or after == _POINT)):
            return True
        start = hay.find(key, start + 1)
    return False


def check_exports(visible_texts, exports, interface_labels):
    """Return the position of each visible text that a file lost. Never return the text itself."""
    if (not isinstance(visible_texts, list) or not 0 < len(visible_texts) <= 5000
            or any(not isinstance(t, str) or len(t) > 4000 for t in visible_texts)):
        raise ValueError("expected 1 to 5000 visible texts")
    if (not isinstance(exports, dict) or not 0 < len(exports) <= 10
            or any(not isinstance(k, str) or not re.fullmatch(r"[A-Za-z0-9._-]{1,64}", k) for k in exports)
            or any(not isinstance(v, str) or not v.strip() for v in exports.values())):
        raise ValueError("expected the extracted text of 1 to 10 named files")
    if not isinstance(interface_labels, list) or any(not isinstance(t, str) or t not in visible_texts
                                                     for t in interface_labels):
        raise ValueError("an ignored label must be one of the visible texts")
    if any(_FIGURE.search(" ".join(unicodedata.normalize("NFKC", t).split())) for t in interface_labels):
        raise ValueError("a text with a figure cannot be ignored")
    ignored, rows = set(interface_labels), {}
    for index, text in enumerate(visible_texts):
        if text not in ignored and text not in rows:
            rows[text] = (index, _clean(text))
    missing = []
    for name, content in exports.items():
        plain = _clean(content)
        hay, numbers, words = _key(plain), _numbers(plain), _words(plain)
        # Skip impossible substring searches on large files with thousands of labels.
        alphabet = set(hay)
        measures = None
        for index, text in rows.values():
            key, own = _key(text), _numbers(text)
            if not key or (alphabet.issuperset(key) and _found(key, hay)):
                continue
            source = visible_texts[index].strip()
            if _IDENTIFIER.fullmatch(source) and re.search(rf"(?<!\w){source}(?!\w)", content):
                continue
            # Structured files hold 62.9 where the screen shows "62,9 %". Accept this for short texts only.
            if len(text) <= 60 and own and own <= numbers and _words(text) <= words:
                if measures is None:
                    measures = _measures(plain)
                if all(n not in measures or units <= measures[n] for n, units in _measures(text).items()):
                    continue
            missing.append({"export": name, "index": index})
    return {"complete": not missing, "missing_count": len(missing), "missing": missing[:500],
            "ignored_label_count": len(ignored), "notice": COMPLETENESS_NOTICE}
