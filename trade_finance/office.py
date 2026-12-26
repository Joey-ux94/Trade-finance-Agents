"""Bind a validated V4 snapshot to the bundled, editable Office templates."""

import re
from datetime import date
from decimal import Decimal
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from .report import _OWNERS, _SCENARIOS


_TEMPLATES = Path(__file__).resolve().parents[1] / "templates"
# Only the reviewed, bundled archives may be copied into an export. Verify
# the exact bytes that will be opened, before reading any ZIP metadata or XML.
_APPROVED = {
    "treasury.xlsx": "cdaecd52c071510bde64920bf02ecda22f5c4f7cad0e18c07c1eea6023fd4a4d",
    "brief.pptx": "0417261055e125820bb8cb14a3153713b0c489f96eb090e3fd8d3d96140ad988",
}
_SHEET = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_LEGS = (("ar", "trade_receivables"), ("inv", "inventory"), ("ap", "trade_payables"))
_DAYS = ("dso", "dio", "dpo", "ccc")
_UNITS = {"units": "", "thousands": "k", "millions": "M", "billions": "Md "}


def _show(value):
    if value is None:
        return "n.d."
    number = Decimal(str(value))
    if abs(number) > 999_999_999 or 0 < abs(number) < Decimal("0.01"):
        return f"{number:.3E}".replace(".", ",")
    return f"{number:,.2f}".replace(",", " ").replace(".", ",")


def _labels(result, record, synthetic):
    analysis = result["analysis"]
    base = analysis["baseline"]
    cases = analysis["scenarios"]
    terms, draw = result["terms"] or {}, analysis["receivables_finance"] or {}
    metrics = (result["benchmark"] or {}).get("metrics", {})
    dg = result["profiles"]["dg"]
    held = result["profiles"]["md"]["held_count"]
    unit = _UNITS[base["unit"]] + base["currency"]
    scope = "Consolidé" if base["scope"] == "consolidated" else "Comptes sociaux"
    entity = "Ateliers Boréal" if synthetic else base["entity_id"]
    flag = "Cas fictif" if synthetic else "Usage interne"
    sources = ", ".join(base["source_ids"])
    if len(sources) > 65:
        sources = f'{len(base["source_ids"])} références dans le dossier JSON'
    sales = "ventes à crédit" if record.get("credit_sales") is not None else "CA (approximation)"
    purchases = "achats à crédit" if record.get("credit_purchases") is not None else "achats (approximation)"
    if record.get("purchases") is None and record.get("credit_purchases") is None:
        purchases = "achats indisponibles"
    if record.get("credit_sales") is None and record.get("revenue") is None:
        sales = "ventes indisponibles"
    names = [_SCENARIOS.get(v["scenario_id"], v["scenario_id"]) for v in cases[:2]]
    first = names[0] if cases else "non fourni"
    checks = dg["findings"]
    labels = {
        "title": f"Trésorerie en {unit}   /   {flag}   /   {entity}",
        "context": f"{flag}    /    {entity}    /    {unit}    /    {base['period_end']}",
        "scope": f"{scope}    /    Du {base['period_start']} au {base['period_end']}    /    Montants en {unit}",
        "sources": f"Sources du BFR  ·  {sources}    /    Données arrêtées au {result['as_of_date']}",
        "hold": (f"{held} piste{'s' if held > 1 else ''} en attente   ·   "
                 f"{checks} point{'s' if checks > 1 else ''} à vérifier   ·   Aucune action externe autorisée"),
        "flows": f"Flux de référence du cycle    /    {sales}, coût des ventes et {purchases}.",
        "case": f"Sensibilité des délais   /   Scénario 1   /   {first}",
        "cases": "   ·   ".join(f"{i}. {v}" for i, v in enumerate(names, 1))
                 or "Aucun scénario opérationnel fourni.",
        "open": _show(base["opening_trade_working_capital"]),
        "close": _show(base["closing_trade_working_capital"]),
        "delta": _show(base["change_trade_working_capital"]),
        "terms": (f"Taux annuel de {_show(terms.get('annual_rate_pct'))} % sur {terms.get('tenor_days') or 'n.d.'} j"
                  f" / {terms.get('day_basis') or 'n.d.'} j    ·    Commission de {_show(terms.get('fee_pct'))} %"
                  if terms else "Aucune hypothèse de financement fournie."),
        "eligible": f"{_show(terms.get('eligibility_pct'))} % éligibles",
        "pool": _show(draw.get("eligible_receivables")),
        "caps": (f"{_show(terms.get('advance_pct'))} %   /   Ligne {_show(terms.get('facility_headroom'))}"
                 f"   /   Débiteur {_show(terms.get('debtor_headroom'))}"),
        "gross": _show(draw.get("gross_advance")),
        "costs": f"Intérêts {_show(draw.get('interest_cost'))}   /   Commission {_show(draw.get('fee_cost'))}",
        "cost": _show(draw.get("total_cost")), "net": _show(draw.get("net_proceeds")),
        "peers": (f"Médiane calculée à partir de {result['benchmark']['minimum_peers']} pairs comparables par indicateur."
                  if metrics else "Aucun groupe de comparaison fourni."),
        "actions": ("Équipes à mobiliser   /   " + ", ".join(_OWNERS[o] for o in dg["owners"])
                    if dg["owners"] else "Soumettre les hypothèses et les pièces à une revue humaine."),
    }
    if len(labels["cases"]) > 80:
        labels["cases"] = "Les numéros correspondent à l’ordre des scénarios dans le dossier JSON."
    if len(cases) > 2:
        labels["cases"] = f"Deux premiers scénarios sur {len(cases)}. Voir le dossier JSON pour la série complète."
    for token, key in _LEGS:
        a, b = record[key + "_open"], record[key + "_close"]
        labels[token + "0"], labels[token + "1"] = _show(a), _show(b)
        labels[token + "d"] = _show(None if a is None or b is None else Decimal(str(b)) - Decimal(str(a)))
    for i, key in enumerate(_DAYS):
        field = key + "_days"
        metric = metrics.get(field, {})
        labels[f"b{i}"] = _show(base[field])
        labels[f"m{i}"] = _show(metric.get("median"))
        labels[f"g{i}"] = _show(metric.get("gap"))
        labels[f"n{i}"] = str(metric.get("count", "n.d."))
    for i, prefix in enumerate(("s", "t")):
        row = cases[i] if i < len(cases) else {}
        for j, field in enumerate([k + "_days" for k in _DAYS] + ["cash_effect"]):
            labels[f"{prefix}{j}"] = _show(row.get(field)) if row else "—"
    return labels


def _inputs(result, record):
    cases = result["analysis"]["scenarios"]
    terms = result["terms"] or {}
    values = {}
    for i, (_, key) in enumerate(_LEGS, 7):
        values[f"C{i}"], values[f"D{i}"] = record[key + "_open"], record[key + "_close"]
    for cell, field, fallback in (("G7", "credit_sales", "revenue"), ("G9", "credit_purchases", "purchases")):
        values[cell] = record[field] if record.get(field) is not None else record[fallback]
    values["G8"] = record["cost_of_sales"]
    for cell, field in (("E12", "period_start"), ("G12", "period_end")):
        day = date.fromisoformat(record[field])
        if day < date(1900, 3, 1):
            raise ValueError("Office export requires dates from March 1900")
        values[cell] = (day - date(1899, 12, 30)).days
    for i, key in enumerate(_DAYS[:3], 16):
        values[f"D{i}"] = cases[0][key + "_change_days"] if cases else None
    for cell, field in (("C23", "eligibility_pct"), ("E23", "advance_pct"), ("G23", "facility_headroom"),
                        ("C24", "annual_rate_pct"), ("E24", "fee_pct"), ("G24", "debtor_headroom"),
                        ("C25", "tenor_days"), ("E25", "day_basis")):
        value = terms.get(field)
        values[cell] = (Decimal(str(value)) / 100 if field.endswith("_pct") and value is not None else value)
    return values


def _fill_sheet(xml, values):
    """Write only fixed numeric inputs. Drop sample formula caches on any change."""
    sheet = ET.fromstring(xml)
    cells = {c.attrib["r"]: c for c in sheet.iter(_SHEET + "c")}
    changed = False
    for ref, amount in values.items():
        cell = cells[ref]
        node = cell.find(_SHEET + "v")
        if node is None or cell.get("t") != "n" or cell.find(_SHEET + "f") is not None:
            raise ValueError("unexpected spreadsheet template")
        if amount is None:
            cell.remove(node)
            changed = True
        else:
            value = Decimal(str(amount))
            if not value.is_finite() or len(value.normalize().as_tuple().digits) > 15:
                raise ValueError("Excel precision exceeded. Use the JSON result or rescale the source data.")
            changed |= Decimal(node.text) != value
            node.text = str(value)
    if changed:
        for cell in cells.values():
            cache = cell.find(_SHEET + "v")
            if cache is not None and cell.find(_SHEET + "f") is not None:
                cell.remove(cache)
    # Set at export so that the approved template bytes stay unchanged.
    ET.SubElement(sheet.find(_SHEET + "sheetPr"), _SHEET + "pageSetUpPr", {"fitToPage": "1"})
    margins = list(sheet).index(sheet.find(_SHEET + "pageMargins"))
    sheet.insert(margins + 1, ET.Element(_SHEET + "pageSetup", {
        "paperSize": "9", "orientation": "portrait", "fitToWidth": "1", "fitToHeight": "1"}))
    return ET.tostring(sheet, encoding="utf-8", xml_declaration=True)


def _bind(filename, labels, inputs=None):
    if filename not in _APPROVED:
        raise ValueError("unknown Office template")
    template = _TEMPLATES / filename
    if template.resolve() != template or not template.is_file():
        raise ValueError("expected a bundled Office template")
    with template.open("rb") as handle:
        content = handle.read(1_000_001)
    if len(content) > 1_000_000 or sha256(content).hexdigest() != _APPROVED[filename]:
        raise ValueError("Office template integrity check failed")
    out = BytesIO()
    with ZipFile(BytesIO(content)) as src, ZipFile(out, "w") as dst:
        for name in src.namelist():
            data = src.read(name)
            if name == "xl/worksheets/sheet1.xml":
                data = _fill_sheet(data, inputs)
            if name == "xl/workbook.xml":
                data = data.replace(b"</x:workbook>", b'<x:calcPr calcMode="auto" fullCalcOnLoad="1"/></x:workbook>')
            if name.endswith(".xml") and b"{{" in data:
                data = re.sub(rb"\{\{([a-z0-9_]+)\}\}", lambda m: escape(labels[m[1].decode()]).encode(), data)
            dst.writestr(ZipInfo(name), data, compress_type=ZIP_DEFLATED)
    return out.getvalue()


def documents(result, record, *, synthetic=False):
    """Bind the matching inputs selected by v4.export."""
    labels = _labels(result, record, synthetic)
    return {"tresorerie.xlsx": _bind("treasury.xlsx", labels, _inputs(result, record)),
            "comite.pptx": _bind("brief.pptx", labels)}
