"""Render an exposure map as one static French page. No scripts, no remote content."""

import argparse
import os
import stat
import sys
from base64 import b64encode
from decimal import Decimal, DecimalException
from hashlib import sha256
from html import escape
from math import cos, pi, sin, sqrt
from pathlib import Path

from .exposure import map_exposures
from .exposure_impact import review_impacts
from .exposure_profiles import _site, review_profiles
from .intake import MAX_BYTES, load_json

_MAX_NODES = 16
_UNITS = {"units": "", "thousands": "k ", "millions": "M ", "billions": "Md "}
_STATUS = {"declared": "Déclaré", "calculated": "Calculé", "minimum": "Minimum calculé", "estimated": "Estimation",
           "conditional": "Droit conditionnel", "not_held": "Aucune part", "not_published": "Non publié"}
_KIND = {"guarantee": "Garantie", "capacity_purchase": "Capacité à racheter", "loan": "Prêt",
         "prepayment": "Prépaiement", "purchase_order": "Commande ferme", "equity_commitment": "Capital promis"}
_LINK = {"lease": "bail", "supply": "fourniture", "financing": "financement", "ownership": "capital", "other": "autre lien"}
_PLACE = {"investor_filing": "dépôts de l’investisseur", "ownership_declaration": "déclarations de participation",
          "investee_filing": "dépôts de la société détenue", "public_register": "registre public",
          "joint_release": "communiqué commun", "press": "presse", "ask_company": "question à la société"}
_FIELD = {"identity": "Identité", "stake": "Part détenue", "stake_value": "Valeur de la participation"}
_TONE = {"blue": "#86b1ff", "red": "#ff7a6e", "gold": "#f2bd7d", "ink": "#f4f3f0"}
_AREA = {"receivables": "Créances", "payables": "Fournisseurs", "inventory": "Stocks",
         "advance_guarantee": "Garantie d’acompte", "standby_guarantee": "Garanties et lettres de crédit standby",
         "documentary_credit": "Crédits documentaires", "group_limit": "Limite de groupe"}
_EFFECT = {"reinforces": ("Renforce la piste", "teal"), "limits": ("Limite la piste", "red"), "none": ("Sans effet", "m"),
           "partner_need": ("Besoin d’un partenaire", "gap"), "unknown": ("À clarifier", "gap")}
_CSS = """
:root{color-scheme:dark;--bg:#0b0c0d;--p:#141618;--r:#292d31;--ink:#f4f3f0;--mut:#a3a7ab;--gold:#f2bd7d;--blue:#86b1ff;--red:#ff7a6e;--teal:#62d3b4}
*{box-sizing:border-box;min-width:0}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 system-ui,sans-serif;font-variant-numeric:tabular-nums}
main{max-width:1180px;margin:auto;padding:28px 16px;display:grid;gap:16px}h1{font-size:30px;line-height:1.15;margin:0}h2{font-size:19px;margin:0 0 12px}p{margin:0}
section{background:var(--p);border:1px solid var(--r);border-radius:14px;padding:20px;overflow-x:auto}svg{display:block;width:100%;min-width:620px;height:auto}
.m{color:var(--mut)}.s{font-size:14px}.k{display:flex;flex-wrap:wrap;gap:8px 22px;margin-top:10px}.k i{display:inline-block;width:26px;border-top:3px solid var(--blue);margin-right:8px;vertical-align:middle}
.bar{display:block;width:100%;height:12px;margin:10px 0;accent-color:var(--teal)}
.k i.estimate{border-top-style:dashed}.k i.conditional{border-top-style:dotted}.k i.owed{border-color:var(--red)}.k i.holder{border-color:var(--gold)}
h1,p,td{overflow-wrap:anywhere}td{unicode-bidi:isolate}
table{width:100%;border-collapse:collapse;min-width:620px}th{text-align:left;color:var(--mut);font-weight:500;font-size:14px}th,td{padding:10px 12px 10px 0;border-bottom:1px solid var(--r);vertical-align:top}.n{text-align:right;white-space:nowrap}
.gap{color:var(--gold)}.red{color:var(--red)}.teal{color:var(--teal)}a{color:inherit}a:focus-visible{outline:2px solid var(--gold);outline-offset:3px}.co{text-decoration:underline dotted var(--gold);text-underline-offset:4px}.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(280px,100%),1fr));gap:12px}.card{border:1px solid var(--r);border-radius:12px;padding:16px;scroll-margin:16px;overflow-wrap:anywhere}.card:target{border-color:var(--gold)}.card h3{font-size:16px;margin:0 0 6px}.site{display:inline-flex;flex-wrap:wrap;gap:0 8px;align-items:center;min-height:44px;margin-top:10px;padding:8px 14px;border:1px solid var(--r);border-radius:12px;text-decoration:none}text{text-anchor:middle;font-size:15px}svg{fill:var(--ink)}.halo{stroke:#141618;stroke-width:5px;paint-order:stroke}
"""

# No active content. Permit only the bundled stylesheet.
_POLICY = ("default-src 'none'; base-uri 'none'; form-action 'none'; "
           f"style-src 'sha256-{b64encode(sha256(_CSS.encode()).digest()).decode()}'; "
           "style-src-attr 'none'; object-src 'none'; connect-src 'none'; frame-src 'none'")


def _number(value, places=2):
    text = f"{Decimal(value):,.{places}f}".replace(",", "\u202f").replace(".", ",")
    if Decimal(value) and not round(Decimal(value), places):
        return format(Decimal(value), "f").rstrip("0").replace(".", ",")
    return text.rstrip("0").rstrip(",") if places else text


def _money(value, result):
    if value is None:
        return "Non chiffré"
    symbol = {"EUR": "€", "USD": "$", "GBP": "£"}.get(result["currency"], result["currency"])
    return f"{_number(value)}\u00a0{_UNITS[result['unit']]}{symbol}"


def _share(stake):
    status, low, high = stake["status"], stake["low"], stake["high"]
    if status == "conditional":
        return "Pas encore détenu"
    if status == "not_held":
        return "Aucune"
    if status == "not_published":
        return "Non publié"
    if status == "estimated":
        return f"{_number(low)} à {_number(high)}\u00a0%"
    return ("≥\u00a0" if status == "minimum" else "") + _number(low) + "\u00a0%"


def _refs(ids):
    return f' <span class="m s">[{escape(", ".join(ids))}]</span>' if ids else ""


def _size(entity):
    amounts = [entity["stake_value"], *(c["amount"] for c in entity["commitments"])]
    return sum((Decimal(a) for a in amounts if a is not None), Decimal(0))


def _node(entity, x, y, radius, result, anchor):
    """Draw one company. Holdings are squares, partners are circles, an unknown exposure is a question mark."""
    stake, holding = entity["stake"], entity["role"] == "holding"
    owed = [c for c in entity["commitments"] if c["kind"] not in ("prepayment", "loan")]
    tone = "gold" if holding else "red" if owed else "blue"
    known, colour = holding or _size(entity) > 0, _TONE[tone]
    name = entity["name"] if len(entity["name"]) <= 24 else entity["name"][:23] + "…"
    if holding:
        shape = (f'<rect x="{x - 21:.0f}" y="{y - 21:.0f}" width="42" height="42" rx="11" fill="#141618" '
                 f'stroke="{colour}" stroke-width="2"/>')
        text = "Holding"
    else:
        fill = f'url(#{tone})' if known else "#141618"
        dash = "" if known else ' stroke-dasharray="3 6"'
        shape = (f'<circle cx="{x:.0f}" cy="{y:.0f}" r="{radius * 1.9:.0f}" fill="url(#{tone}-halo)"/>'
                 f'<circle cx="{x:.0f}" cy="{y:.0f}" r="{radius:.0f}" fill="{fill}" stroke="{colour}" stroke-width="2"{dash}/>')
        amounts = [Decimal(c["amount"]) for c in owed if c["amount"] is not None]
        text = (_money(max(amounts), result) if amounts else "Non chiffré") if owed else _share(stake)
    initials = "?" if not known else "".join(w[0] for w in entity["name"].split()[:2]).upper()
    ink = "#111" if known and not holding else colour
    base = y + (21 if holding else radius) + 20
    return (f'<a href="#{anchor}"><title>{escape(entity["name"])}</title>{shape}<text x="{x:.0f}" y="{y + 5:.0f}" font-weight="700" '
            f'fill="{ink}">{escape(initials)}</text><text x="{x:.0f}" y="{base:.0f}" class="halo" font-weight="600">'
            f'{escape(name)}</text><text x="{x:.0f}" y="{base + 19:.0f}" class="halo" fill="{colour}">{escape(text)}</text></a>')


def _curve(a, b, colour, width, dash="", label=""):
    bend = .12
    mx, my = (a[0] + b[0]) / 2 - (b[1] - a[1]) * bend, (a[1] + b[1]) / 2 + (b[0] - a[0]) * bend
    return (f'<path d="M{a[0]:.0f} {a[1]:.0f}Q{mx:.0f} {my:.0f} {b[0]:.0f} {b[1]:.0f}" fill="none" stroke="{colour}" '
            f'stroke-width="{width:.1f}" stroke-linecap="round" stroke-opacity=".75"{dash}><title>{escape(label)}</title></path>')


def _web(result, anchors):
    holdings = [e for e in result["entities"] if e["role"] == "holding"][:6]
    ranked = sorted((e for e in result["entities"] if e["role"] != "holding"),
                    key=lambda e: (-_size(e), e["entity_id"]))[:_MAX_NODES]
    top = max((_size(e) for e in ranked), default=Decimal(0)) or Decimal(1)
    # Partners sit on the side of the first holding that owns them, so that lines rarely cross.
    side = {}
    for i, holding in enumerate(holdings):
        for link in result["links"]:
            if link["from_id"] == holding["entity_id"]:
                side.setdefault(link["to_id"], i)
    right, left = ([e for e in ranked if side.get(e["entity_id"], -1) >= 0 and side[e["entity_id"]] % 2 == k] for k in (0, 1))
    order = right + [e for e in ranked if e["entity_id"] not in side] + left[::-1]
    centre, spots, parts = (500, 330), {"investor": (500, 330)}, []
    for i, entity in enumerate(order):
        angle = pi * (-8 + 196 * (i / (len(order) - 1) if len(order) > 1 else .5)) / 180
        spots[entity["entity_id"]] = (500 + 375 * cos(angle), 330 + 250 * sin(angle))
    wanted = []
    for entity in holdings:
        owned = [spots[k["to_id"]][0] for k in result["links"]
                 if k["from_id"] == entity["entity_id"] and k["to_id"] in spots]
        wanted.append((sum(owned) / len(owned) if owned else 500, entity["entity_id"]))
    for i, (x, name) in enumerate(sorted(wanted)):
        slot = 1000 * (i + .5) / len(wanted)
        spots[name] = (max(slot - 400 / len(wanted), min(slot + 400 / len(wanted), x)), 60)
    for entity in order:
        red = any(c["kind"] not in ("prepayment", "loan") for c in entity["commitments"])
        dash = {"solid": "", "dashed": ' stroke-dasharray="14 9"', "dotted": ' stroke-dasharray="1 10"'}[entity["stake"]["line"]]
        parts.append(_curve(centre, spots[entity["entity_id"]], _TONE["red" if red else "blue"],
                            2.5 + 6 * float(_size(entity) / top), dash, entity["name"]))
    for link in result["links"]:
        if link["from_id"] in spots and link["to_id"] in spots:
            text = "contrôle" if link["control"] else _LINK[link["kind"]]
            if link["percent"] is not None:
                text += f' {_number(link["percent"])}\u00a0%'
            a, b = spots[link["from_id"]], spots[link["to_id"]]
            owned = link["kind"] == "ownership"
            parts.append(_curve(a, b, _TONE["gold"] if owned else "#a3a7ab", 2.5 if link["control"] else 1.5,
                                "" if owned else ' stroke-dasharray="3 7"', text))
            if owned:
                parts.append(f'<text x="{a[0] + (b[0] - a[0]) * .5:.0f}" y="{a[1] + (b[1] - a[1]) * .5:.0f}" class="halo s" '
                             f'fill="{_TONE["gold"]}">{escape(text)}</text>')
    nodes = [_node(e, *spots[e["entity_id"]], 18 + 26 * sqrt(float(_size(e) / top)), result, anchors[e["name"]]) for e in order + holdings]
    shades = "".join(
        f'<radialGradient id="{k}" cx=".35" cy=".3"><stop stop-color="#fff" stop-opacity=".9"/><stop offset=".45" '
        f'stop-color="{v}"/><stop offset="1" stop-color="{v}"/></radialGradient><radialGradient id="{k}-halo"><stop '
        f'stop-color="{v}" stop-opacity=".4"/><stop offset="1" stop-color="{v}" stop-opacity="0"/></radialGradient>'
        for k, v in _TONE.items())
    left_out = len(result["entities"]) - len(order) - len(holdings)
    more = f'<p class="m s">{left_out} autres sociétés figurent dans le tableau.</p>' if left_out > 0 else ""
    return (f'<svg viewBox="0 0 1000 690" role="img" aria-label="Toile des participations, engagements et holdings">'
            f'<defs>{shades}</defs>{"".join(parts)}<a href="#{anchors[result["investor"]["name"]]}"><circle cx="500" cy="330" r="120" fill="url(#ink-halo)"/>'
            f'<circle cx="500" cy="330" r="50" fill="url(#ink)"/><text x="500" y="336" font-size="17" font-weight="700" '
            f'fill="#111">Groupe</text></a>{"".join(nodes)}</svg>{more}')


def _cards(profiles, anchors, provisional):
    """One card per company. The link text shows the real host, so that nobody clicks blind."""
    cards = []
    for row in profiles:
        site, gap = row["website"], row["gap"]
        role = (f'{escape(row["purpose"])}{_refs(row["source_ids"])}' if gap is None else
                f'<span class="gap">Rôle non trouvé. {escape(gap["question"])}</span>')
        if row["basis"] == "inference":
            role += ' <span class="gap s">Déduction</span>'
        if site["url"] and not provisional:
            if _site(site["url"])[1] != site["host"]:
                raise ValueError("website host mismatch")
            label = "Site officiel" if site["owner"] is None else f'Site de {escape(site["owner"])}'
            link = (f'<a class="site" href="{escape(site["url"])}" target="_blank" rel="noopener noreferrer"><b>{label}</b>'
                    f'<span class="gap">{escape(site["host"])}</span></a>{_refs([site["source_id"]])}')
            link += "" if site["opened"] else '<p class="m s">Adresse vérifiée, contenu non relu.</p>'
        elif site["url"]:
            link = '<p class="m s">Lien désactivé en mode documentaire.</p>'
        else:
            reason = {"not_a_company": "Pas une société, donc pas de site.", "none_found": "Aucun site officiel trouvé. ",
                      "withheld": "Lien non proposé. "}[site["status"]]
            link = f'<p class="m s">{reason}{escape(site["reason"] or "")}</p>'
        cards.append(f'<div class="card" id="{anchors[row["name"]]}"><h3>{escape(row["name"])}</h3><p>{role}</p>{link}</div>')
    return "".join(cards)


def _anchors(result, profiles):
    """Refuse a page on which a company would stay unexplained."""
    shown = {result["investor"]["name"], *(e["name"] for e in result["entities"])}
    if not profiles["complete"] or {p["name"] for p in profiles["profiles"]} != shown:
        raise ValueError("every displayed company needs one profile")
    used = {s for p in profiles["profiles"] for s in (*p["source_ids"], p["website"]["source_id"]) if s is not None}
    if used - set(result["sources"]):
        raise ValueError("unknown source in a profile")
    return {p["name"]: f"c{i}" for i, p in enumerate(profiles["profiles"], 1)}


def render(result, review, profiles):
    """Escape every supplied string. The inputs must come from map_exposures, review_impacts and review_profiles."""
    anchors = _anchors(result, profiles)
    if result.get("external_action_authorized") is not False or review.get("score_change") is not None:
        raise ValueError("expected an internal review")
    ids = {e["entity_id"] for e in result["entities"]}
    for row in review["impacts"]:
        if set(row["entity_ids"]) - ids or set(row["source_ids"]) - result["sources"].keys():
            raise ValueError("impact refers to a different exposure map")
    provisional = result["document_only"]
    banner = ('<p class="gap">Carte provisoire sur pièces fournies. Vérifications externes non réalisées. '
              'Aucune action externe autorisée.</p>' if provisional else "")

    def link(name):
        return f'<a class="co" href="#{anchors[name]}">{escape(name)}</a>'
    coverage = result["coverage"]
    if coverage["percent"] is None:
        share = {"declared_total_unknown": "Le total des participations n’est pas publié. La couverture est inconnue.",
                 "mapped_exceeds_declared": "Le total identifié dépasse le total déclaré. Dates ou méthodes différentes à "
                                            "rapprocher."}[coverage["reason"]]
        bar = ""
    else:
        share = (f"{_number(coverage['percent'], 1)}\u00a0% des participations déclarées sont identifiées : "
                 f"{_money(coverage['mapped'], result)} sur {_money(coverage['declared'], result)}.")
        bar = f'<progress class="bar" aria-label="Couverture" max="100" value="{Decimal(coverage["percent"])}"></progress>'
    rows, gaps = [], []
    for entity in sorted(result["entities"], key=lambda e: (-_size(e), e["entity_id"])):
        stake = entity["stake"]
        owed = "<br>".join(
            f'{_KIND[c["kind"]]} : {_money(c["amount"], result)}{" (conditionnel)" if c["timing"] == "conditional" else ""}'
            f'{" (double compte possible)" if c["may_overlap_with"] else ""}{_refs(c["source_ids"])}'
            for c in entity["commitments"]) or "Aucun identifié"
        note = f'<br><span class="m s">{escape(stake["note"])}</span>' if stake["note"] else ""
        if "share_dates_apart" in entity["warnings"]:
            note += '<br><span class="gap s">Nombres d’actions à des dates éloignées</span>'
        rows.append(f'<tr><td><b>{link(entity["name"])}</b></td><td>{_share(stake)}{_refs(stake["source_ids"])}{note}</td>'
                    f'<td>{_STATUS[stake["status"]]}</td><td class="n">{"Sans objet" if stake["status"] == "not_held" else _money(entity["stake_value"], result)}'
                    f'{_refs(entity["value_source_ids"])}</td><td>{owed}</td></tr>')
        for gap in entity["gaps"]:
            gaps.append(f'<tr><td><b>{link(entity["name"])}</b><br>{_FIELD.get(gap["field"], "Montant d’un engagement")}</td>'
                        f'<td>{", ".join(_PLACE[p] for p in gap["searched"])}</td><td>{_PLACE[gap["next_step"]]}</td>'
                        f'<td class="gap">{escape(gap["question"])}</td><td>{escape(gap["owner"])}</td></tr>')
    names = {e["entity_id"]: e["name"] for e in result["entities"]}
    cases = []
    groups = [{**g, "scenario_id": f"Groupe contrôlé par {names[g['scenario_id']]}"} for g in result["groups"]]
    for case in groups + result["scenarios"]:
        ratio = case["cash_to_liquidity"]
        notes = []
        if case["unquantified"]:
            notes.append(f'Non chiffré : {len(case["unquantified"])} élément(s). Le total est un minimum.')
        if case["linked_outside"]:
            notes.append("Partenaires liés non inclus : " + ", ".join(names[i] for i in case["linked_outside"]) + ".")
        if case["excluded_overlaps"]:
            notes.append("Montant écarté pour éviter un double compte.")
        cases.append(f'<tr><td><b>{escape(case["scenario_id"])}</b><br><span class="gap s">{escape(" ".join(notes))}</span></td>'
                     f'<td class="n red">{_money(case["cash_effective"], result)}</td>'
                     f'<td class="n red">{_money(case["cash_conditional"], result)}</td>'
                     f'<td class="n">{_money(case["stake_loss"], result)}</td>'
                     f'<td class="n">{"Non chiffré" if ratio is None else _number(ratio, 2) + " fois"}</td></tr>')
    owners = "".join(
        f'<tr><td><b>{link(names[k["from_id"]])}</b></td><td>{link(names.get(k["to_id"], result["investor"]["name"]))}</td>'
        f'<td class="n">{"Non publié" if k["percent"] is None else _number(k["percent"]) + "\u00a0%"}{_refs(k["source_ids"])}</td>'
        f'<td>{"Oui" if k["control"] else "Non"}</td></tr>' for k in result["links"] if k["kind"] == "ownership")
    impacts = "".join(
        f'<tr><td><b>{_AREA[k["area"]]}</b></td><td class="{_EFFECT[k["effect"]][1]}">{_EFFECT[k["effect"]][0]}</td>'
        f'<td>{escape(k["reason"])}{_refs(k["source_ids"])}<br><span class="m s">{"Fait" if k["basis"] == "fact" else "Déduction"}'
        f'</span></td><td>{escape(k["question"])}</td></tr>' for k in review["impacts"])
    sources = "".join(f"<li>[{escape(k)}] {escape(v)}</li>" for k, v in result["sources"].items())
    head = "<thead><tr>" + "{}" + "</tr></thead>"
    th = lambda *names: head.format("".join(f"<th>{n}</th>" for n in names))
    return f"""<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="referrer" content="no-referrer"><meta http-equiv="Content-Security-Policy" content="{_POLICY}">
<title>Toile des participations</title><style>{_CSS}</style></head><body><main>
<h1>Participations et engagements · {escape(result["investor"]["name"])}</h1>{banner}
<p class="m">Au {escape(result["as_of_date"])}. Usage interne. Cas extrêmes, pas des prévisions. Cette carte ne modifie aucune note et ne lève aucune suspension.</p>
<section><h2>Ce que la carte couvre</h2><p>{share}</p>{bar}<p class="m s">{result["gap_count"]} information(s) manquante(s), détaillée(s) plus bas.</p></section>
<section><h2>Toile</h2><p class="m s">Un clic sur un nom montre à quoi sert la société.</p>{_web(result, anchors)}<p class="k s"><span><i></i>Déclaré ou calculé</span><span><i class="estimate"></i>Estimation</span><span><i class="conditional"></i>Conditionnel ou non publié</span><span><i class="owed"></i>Engagement à payer</span><span><i class="holder"></i>Holding</span><span class="gap">? Aucun montant connu</span></p></section>
<section><h2>Et si un partenaire ne paie plus ?</h2><table>{th("Cas extrême", "À payer, en vigueur", "À payer, conditionnel", "Valeur perdue", "À payer / liquidités")}<tbody>{"".join(cases)}</tbody></table><p class="m s">Liquidités : {_money(result["investor"]["liquidity"], result)}{_refs(result["investor"]["source_ids"])}</p></section>
<section><h2>Ce que cela change pour le trade finance</h2><table>{th("Domaine", "Effet", "Pourquoi", "Question à poser")}<tbody>{impacts}</tbody></table><p class="m s">Aucune note ne change. Le besoin d’un partenaire exige un dossier et des contrôles séparés.</p></section>
<section><h2>Holdings et contrôle</h2><table>{th("Détenteur", "Société détenue", "Part", "Contrôle")}<tbody>{owners}</tbody></table></section>
<section><h2>Détail par société</h2><table>{th("Société", "Part", "Statut", "Valeur", "Engagements")}<tbody>{"".join(rows)}</tbody></table></section>
<section><h2>À quoi sert chaque société</h2><div class="cards">{_cards(profiles["profiles"], anchors, provisional)}</div></section>
<section><h2>Informations manquantes</h2><table>{th("Élément", "Déjà cherché dans", "Prochaine étape", "Question à poser", "Responsable")}<tbody>{"".join(gaps)}</tbody></table></section>
<section><h2>Sources</h2><ul>{sources}</ul></section>
</main></body></html>
"""


def _read_input(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError("expected a regular JSON file")

    def opener(name, flags):
        return os.open(name, flags | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))

    with open(path, "rb", opener=opener) as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError("expected a regular JSON file")
        return load_json(stream.read(MAX_BYTES + 1))


def main():
    parser = argparse.ArgumentParser(description="Render a reviewed exposure map and its trade finance reading.")
    parser.add_argument("exposure", type=Path)
    parser.add_argument("impact", type=Path)
    parser.add_argument("profiles", type=Path)
    args = parser.parse_args()
    try:
        config, impact, profiles = map(_read_input, (args.exposure, args.impact, args.profiles))
        page = render(map_exposures(config), review_impacts(impact), review_profiles(profiles))
    except (ValueError, OSError, DecimalException, OverflowError, RecursionError):
        parser.exit(2, "Check the three local inputs and their references. No map generated.\n")
    sys.stdout.write(page)


if __name__ == "__main__":
    main()
