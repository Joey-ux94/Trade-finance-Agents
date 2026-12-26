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


def _decision_slides(result, labels):
    """Keep the approved slide geometry. Replace only the text runs of empty panels."""
    slides = {}
    bridge = result["decision_bridge"]
    facts = bridge["facts"]
    ceo = result["profiles"]["ceo"]

    def slide(number, title, subtitle, rows, action, note):
        cells = [cell for row in rows for cell in row]
        slides[f"ppt/slides/slide{number}.xml"] = (
            labels["context"], f"0{number} / 04", title, subtitle, *cells,
            action, note, labels["hold"], labels["sources"])

    def fact(key, missing):
        row = facts.get(key)
        if not row:
            return "À obtenir", missing
        sources = result["analysis"]["baseline"]["source_ids"]
        # The narrow reference column fits a page or an ordinal in the source list.
        prefix = "" if len(sources) == 1 else f"#{sources.index(row['source_id']) + 1} "
        return _show(row["value"]), f"{prefix}p. {row['page']}"

    if result["analysis"]["receivables_finance"] is None:
        changes = bridge["balances_change"]
        implied = _show(bridge["implied_trade_cash_effect"])
        if "reported_wc_cash_effect" in facts:
            cash, ref = fact("reported_wc_cash_effect", "Tableau des flux")
            operating, page = fact("operating_cash_flow", "Tableau des flux")
            rows = [
                ("Effet théorique", "Variation du BFR commercial, signe inversé", implied),
                ("Flux de BFR publié", ref, cash),
                ("Écart à expliquer", "Flux publié moins effet théorique", _show(bridge["unreconciled_difference"])),
                ("Flux d’exploitation", page, operating),
            ]
            note = "L’écart peut inclure des différences de périmètre, de change ou de classement. Le BFR entre déjà dans le flux d’exploitation."
        else:
            rows = [
                ("Créances clients", "Une hausse mobilise des fonds", _show(changes["trade_receivables"])),
                ("Stocks", "Une hausse mobilise des fonds", _show(changes["inventory"])),
                ("Dettes fournisseurs", "Une hausse dégage des fonds", _show(changes["trade_payables"])),
                ("Effet théorique", "Variation du BFR, signe inversé", implied),
            ]
            note = "Les trois premières lignes montrent les variations de soldes. Le flux de BFR publié reste à documenter."
        slide(3, "BFR et trésorerie", "Aucune avance simulée. Les variations du bilan donnent un effet indicatif.",
              [("Poste", "Méthode ou source", "Montant"), *rows],
              "La direction financière doit rapprocher ces soldes du tableau des flux avant de fixer un objectif de trésorerie.",
              note)

    metrics = (result["benchmark"] or {}).get("metrics", {})
    if not any(m["median"] is not None for m in metrics.values()):
        low = ceo["worst_modelled_cash"]
        stress = ("Effet simulé le plus bas", _show(low), "Simulation", "Hypothèses", "Direction")
        if not result["analysis"]["scenarios"]:
            stress = ("Flux d’exploitation", *fact("operating_cash_flow", "Comptes"), "Périmètre", "Finance")
        cycle = "Cycle calculable" if bridge["cycle_available"] else "Cycle incomplet"
        basis = "avec approximation" if bridge["proxies"] else "sans approximation identifiée"
        slide(4, "Contrôles de liquidité", f"{cycle}, {basis}. Aucune médiane comparable.",
              [("Poste", "Montant", "Référence", "À vérifier", "Responsable"),
               ("Trésorerie et équivalents", *fact("cash_equivalents", "Relevés"), "Restrictions", "Trésorerie"),
               ("Dette à moins d’un an", *fact("debt_due_one_year", "Emprunts"), "Échéances", "Trésorerie"),
               ("Lignes non tirées", *fact("committed_undrawn", "Contrats"), "Conditions", "Juridique"),
               stress],
              "La trésorerie doit vérifier les fonds mobilisables à chaque échéance avant de conclure à un besoin de financement.",
              "Les lignes confirmées ne sont pas des liquidités en caisse. Les simulations mesurent un décalage ponctuel.")
    return slides


def _replace_runs(xml, texts):
    # One substitution pass, so a value can never become another template token.
    pattern = rb"<a:t>[^<]*</a:t>"
    if len(re.findall(pattern, xml)) != len(texts):
        raise ValueError("unexpected slide template")
    values = iter(texts)
    return re.sub(pattern, lambda _: b"<a:t>" + escape(next(values)).encode() + b"</a:t>", xml)


def _bind(filename, labels, inputs=None, slides=None):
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
            if slides and name in slides:
                data = _replace_runs(data, slides[name])
            elif name.endswith(".xml") and b"{{" in data:
                data = re.sub(rb"\{\{([a-z0-9_]+)\}\}", lambda m: escape(labels[m[1].decode()]).encode(), data)
            dst.writestr(ZipInfo(name), data, compress_type=ZIP_DEFLATED)
    return out.getvalue()


def documents(result, record, *, synthetic=False):
    """Bind the matching inputs selected by v4.export."""
    labels = _labels(result, record, synthetic)
    return {"tresorerie.xlsx": _bind("treasury.xlsx", labels, _inputs(result, record)),
            "comite.pptx": _bind("brief.pptx", labels, slides=_decision_slides(result, labels))}
