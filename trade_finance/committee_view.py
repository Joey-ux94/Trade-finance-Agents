"""One self-contained, printable decision brief. No scripts, external resources or alternate audience."""

from datetime import date, timedelta
from fractions import Fraction

from .report import (_LEVERS, _OWNERS, _PRODUCTS, _USES, _date_label, _fingerprint, _number, _table, _text)

_CSS = """
*{box-sizing:border-box;min-width:0}body{margin:0;background:#f2f5f4;color:#163442;
font:16px/1.53 system-ui,sans-serif;font-variant-numeric:tabular-nums;overflow-wrap:anywhere}
main{width:min(94%,1080px);margin:2rem auto}header,article,footer{padding:clamp(16px,3vw,34px);background:white;
border:1px solid #d6e0df;margin-bottom:16px;border-radius:12px}
header{background:#122f40;color:white;border:0;border-top:5px solid #4dd2b5}
header p,.eyebrow{display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap}
.eyebrow{font-size:.77rem;letter-spacing:.09em;font-weight:700;color:#9be9d1;text-transform:uppercase}
h1,h2,h3{line-height:1.2;letter-spacing:-.025em}h1{font:500 clamp(1.8rem,4vw,2.7rem)/1.15 Georgia,serif;
max-width:38ch;text-wrap:balance;margin:.55em 0}h2{font-size:1.3rem;margin:0 0 .65rem}
p{margin:.65rem 0}header p{margin-bottom:0;color:#e4eeef}section{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}
section>div{background:white;border:1px solid #d6e0df;border-radius:10px;padding:1rem;margin-bottom:16px}
strong{font-size:clamp(1.45rem,3vw,2rem);line-height:1.25;color:#006658;display:block;margin:.2rem 0}
small,footer,.note{color:#49616a;font-size:.88rem}.warn{color:#893914;background:#fff2df;padding:.7rem 1rem;border-radius:6px}
table{width:100%;border-collapse:collapse;font-size:.9rem;text-align:left}th,td{border-bottom:1px solid #dae4e2;
padding:10px 6px;vertical-align:top;unicode-bidi:isolate}thead{color:#4b6067;background:#f2f7f5}
summary{cursor:pointer;color:#006658;font-weight:650;padding:.75rem 0}details{margin-top:12px;border-top:1px solid #dae4e2}
summary:focus-visible{outline:2px solid #3676bf}svg{display:block;width:100%;height:auto}.legend{display:flex;gap:14px;flex-wrap:wrap;font-size:.87rem;font-weight:650}
.early{color:#b44c1f}.late{color:#007361}.ref{color:#435390}li{margin:.5em 0}
@media(max-width:750px){section{grid-template-columns:1fr;margin-bottom:1rem}section>div{margin:0;padding:.75rem 1rem}
main{margin:1rem auto}thead{position:absolute;height:1px;width:1px;overflow:hidden;clip-path:inset(50%)}
table,tbody,tr,tbody th{display:block}tr{padding:8px 0;border-bottom:1px solid #d8e3df}
th,td{padding:3px 0;border:0}td{display:grid;grid-template-columns:44% 1fr;gap:8px}td:before{content:attr(data-label);color:#4b6067}
header,.eyebrow{font-size:.84rem}}
@media print{body,main{background:white;font-size:10pt;width:100%;margin:0}header,article,footer{padding:12px}
header,header p,.eyebrow{background:white;color:#163442}tr,section,details,svg{break-inside:avoid}h2{break-after:avoid}
details::details-content{content-visibility:visible;display:block}table{font-size:9pt}}
"""
_STATUS = {"hold": "Suspendue", "monitor": "Surveillance", "drop": "Écartée", "ranked": "Revue interne",
           "below_hurdle": "Seuil non dépassé", "verify": "Justificatif à vérifier", "incomplete": "À chiffrer"}
_DRIVERS = {"receivables": "les créances clients", "inventory": "les stocks", "payables": "les dettes fournisseurs"}
_COST_NAMES = {"funding_cost": "refinancement", "operating_cost": "coût de traitement",
               "revenue": "revenus", "expected_loss": "perte attendue", "allocated_capital": "capital alloué"}


def _cards(*items):
    return "<section>" + "".join(f"<div>{_text(label)}<strong>{value}</strong><small>{_text(hint)}</small></div>"
                                for label, value, hint in items) + "</section>"


def _md(r, money):
    ranked, rows = r["ranked_ids"], r["rows"]
    lead = next((row for row in rows if ranked and row["opportunity_id"] == ranked[0]), None)
    if lead:
        title = f'Examiner en priorité {_text(lead["opportunity_id"])} en comité interne.'
    else:
        title = "Aucun dossier ne justifie encore une mobilisation commerciale."
    check = _text(r["diligence_first"])
    if lead:
        sub = "Bénéfice économique positif après rémunération du capital. Revoir le prix et les limites avant tout engagement."
    elif r["diligence_first"]:
        sub = f"Commencer par les vérifications sur {check}. Le classement économique reste vide."
    else:
        sub = "Ne réserver aucune ressource sans dossier à instruire."
    choice = lead["economics"] if lead else {}
    cards = _cards(("Dossiers retenus", str(len(ranked)), "Pour instruction interne"),
                   ("Dossiers suspendus", str(sum(row["status"] == "hold" for row in rows)), "Exclus du classement"),
                   ("Bénéfice économique du premier", money(choice.get("economic_profit")), "Sur l’horizon commun"))
    hurdle = r["hurdle_pct"]
    if hurdle is None:
        intro = "Obtenir les revenus, le coût des fonds, les coûts opérationnels, la perte attendue, le capital moyen et le seuil annuel."
    else:
        intro = (f'Hypothèses internes sur {r["horizon_days"]} jours · Seuil annuel de {_number(hurdle, "%")}. '
                 "Le rang dépend du bénéfice économique positif. Un dossier suspendu reste exclu, quel que soit son rendement.")
    ranked_pos = {key: i for i, key in enumerate(ranked, 1)}
    board, files, pipeline = [], [], []
    for row in sorted(rows, key=lambda x: ranked_pos.get(x["opportunity_id"], len(ranked) + 1)):
        key, status = row["opportunity_id"], row["status"]
        cost = row["economics"] or {}
        rank = ranked_pos.get(key)
        label = f"{rank} · {key}" if rank else key
        board.append((label, _STATUS[status], money(cost.get("net_contribution")), money(cost.get("capital_charge")),
                      money(cost.get("economic_profit"), True), _number(cost.get("annual_return_pct"), "%"),
                      money(cost.get("break_even_revenue"))))
        owner = _OWNERS.get(row["first_owner"], "Direction commerciale et risques")
        pipeline.append((key, _PRODUCTS[row["product"]][0], _STATUS[status], owner,
                         money(row["closing_balance"]), money(row["annual_income_per_10bp"])))
        proof = "".join(f'<li>{_text(e["data_point"])} [{_text(e["source_id"])}] · {_text(e["locator"])}</li>'
                        for e in row["evidence"])
        missing = ", ".join(_COST_NAMES[v] for v in cost.get("missing", []))
        extra = f'<p>À compléter · {missing}.</p>' if missing else ""
        files.append(f"""<details{' open' if row is (lead or rows[0]) else ''}>
        <summary>{_text(key)} · {_PRODUCTS[row["product"]][0]} · {_STATUS[status]}</summary>
        <p><b>Premier responsable</b> · {owner}</p><p><b>Pièces à réunir</b> · {_text(row["required_evidence"])}</p>
        <p><b>Objection à tester</b> · {_text(row["objection"])}</p>{extra}
        <p>Repère annuel pour 0,10 % sur l’encours moyen total · {money(row["annual_income_per_10bp"])}.
        Ce repère ne mesure ni le volume éligible ni un revenu acquis.</p><ul>{proof}</ul></details>""")
    heads = ("Rang · Piste", "Décision", "Contribution nette", "Coût du capital", "Bénéfice économique",
             "Rendement annualisé", "Revenu au seuil")
    if hurdle is None:
        heads = ("Piste", "Instrument", "Décision", "Responsable", "Solde à la clôture", "Repère annuel à 0,10 %")
        board = pipeline
        intro += " Le repère porte sur le solde moyen brut, avant coûts. Les instruments sans solde publié restent non chiffrés."
    body = f"""{cards}<article><h2>Où affecter le temps de l’équipe ?</h2><p>{intro}</p>
    {_table(heads,board) if board else '<p>Aucune piste recensée.</p>'}
    <p class="note">La contribution déduit du revenu le refinancement, le coût de traitement et la perte attendue.
    Le bénéfice déduit ensuite la rémunération du capital moyen au prorata des jours sur 365.
    Le rendement annualisé est calculé avant ce dernier coût. Simulations avant impôt, hors décision de crédit.</p>
    <p class="warn">Arrêter si une réserve subsiste, si les flux se recoupent ou si la contribution ne couvre pas
    le coût du capital. Ne pas additionner des solutions concurrentes.</p></article>
    <article><h2>Préparation du prochain comité</h2>{''.join(files)}</article>"""
    return title, sub, body


def _chart(plan):
    series = [[Fraction(plan["opening_cash"]), *map(Fraction, plan["paths"][k]["weekly_closing_cash"])]
              for k in ("stress", "stress_proposed", "stress_deferred")]
    floor = Fraction(plan["minimum_cash"])
    points = [v for path in series for v in path] + [floor]
    low, high = min(points), max(points)
    def y(v):
        return 164 - round(140 * (v - low) / (high - low))
    lines = []
    for index, (values, color) in enumerate(zip(series, ("#435390", "#b44c1f", "#007361"))):
        path = " ".join(f"{28+52*i},{y(v)}" for i, v in enumerate(values))
        dash = (' stroke-dasharray="7 6"', '', ' stroke-dasharray="13 4"')[index]
        lines.append(f'<polyline fill="none" stroke="{color}" stroke-width="3"{dash} points="{path}"/>')
    labels = ''.join(f'<text x="{28+52*i}" y="191" text-anchor="middle" fill="#435660">S{i}</text>' for i in range(14))
    return f"""<svg viewBox="0 0 732 202" role="img" aria-label="Soldes sous tension de l’ouverture à la semaine 13. Valeurs dans le tableau.">
    <rect x="28" y="{y(floor)}" width="676" height="{170-y(floor)}" fill="#fff1df"/>
    <path d="M28 {y(floor)}h676" stroke="#483e31" stroke-dasharray="2 3"/>{''.join(lines)}{labels}</svg>"""


def _plan(p, money, cutoff):
    early, late = p["spend_week"], p["deferred_week"]
    titles = {"restore_floor": "Sécuriser le minimum de liquidité avant toute dépense.",
              "consider_deferral": f"Étudier le report de la semaine {early} à la semaine {late}.",
              "resize_or_pause": "Réduire la dépense ou la suspendre. Le report seul ne suffit pas.",
              "within_floor": "La dépense respecte le minimum dans les deux simulations."}
    title = titles[p["decision"]]
    sub = (f'Dépense testée · {money(p["proposed_spend"])}. Trésorerie mobilisable initiale · {money(p["opening_cash"])}. '
           f'Minimum à préserver · {money(p["minimum_cash"])}.')
    paths = p["paths"]
    cards = _cards(("Marge sous tension", money(paths["stress_proposed"]["margin"], True), f"Paiement en semaine {early}"),
                   ("Marge après report", money(paths["stress_deferred"]["margin"], True), f"Paiement en semaine {late}"),
                   ("Plafond au départ", money(p["max_spend"]), f"Dépense maximale en semaine {early} dans les deux cas"))
    timing = [("base", "Référence"), ("base_proposed", f"Paiement S{early}"), ("base_deferred", f"Paiement S{late}"),
              ("stress", "Tension sans dépense"), ("stress_proposed", f"Tension · S{early}"), ("stress_deferred", f"Tension · S{late}")]
    summary = []
    for k, label in timing:
        path = paths[k]
        breach = ", ".join("S" + str(i) for i in path["breach_weeks"]) or "Aucune"
        summary.append((label, money(path["trough_cash"]), "S" + str(path["trough_week"]), money(path["margin"], True), breach))
    starts = date.fromisoformat(cutoff)
    weekly = [(f'S{i+1} · {(starts + timedelta(weeks=i+1)):%d/%m/%Y}',
               *(money(paths[k]["weekly_closing_cash"][i]) for k, _ in timing)) for i in range(13)]
    return title, sub, f"""{cards}<article><h2>Le report protège-t-il la trésorerie ?</h2>
    <p>Plafond après report · {money(p["max_deferred_spend"])}. Les plafonds préservent le minimum aux clôtures
    hebdomadaires dans les deux scénarios. Ils restent inconnus si la situation initiale exige déjà une correction.</p>
    {_table(("Décision", "Solde minimum", "Point bas", "Marge au minimum", "Semaines sous le minimum"), summary)}
    <p class="note">S0 désigne l’ouverture. Aucun tirage automatique. Le stress remplace les flux de référence.
    Les autres simulations de BFR restent séparées.</p></article>
    <article><h2>Trésorerie sous tension · 13 semaines</h2><div class="legend"><span class="ref">Sans dépense</span>
    <span class="early">Paiement S{early}</span><span class="late">Report S{late}</span><span>Zone beige sous le minimum</span></div>
    {_chart(p)}<details><summary>Soldes de fin de semaine et dates</summary>
    {_table(("Semaine", *(label for _,label in timing)), weekly)}</details>
    <p class="warn">La trésorerie doit vérifier les creux en cours de semaine et les fonds bloqués avant paiement.
    La direction générale doit chiffrer le coût commercial du report et vérifier les engagements contractuels.</p></article>"""


def _ceo(r, money):
    downside, plan = r["downside"], r["plan"]
    if plan:
        title, sub, body = _plan(plan, money, r["perimeter"]["as_of_date"])
    else:
        title = "Fixer un plancher et dater les flux avant d’engager le capital."
        sub = "Point bas inconnu. Obtenir deux échéanciers de treize semaines, la trésorerie mobilisable et le montant à engager."
        if downside:
            title = f'Tester en priorité {_DRIVERS[downside["driver"]]} sous tension.'
        body = ""
    if downside:
        stress = (f'La variation simulée sur {_DRIVERS[downside["driver"]]} représente {money(downside["amount"], True)} '
                  f'pour un effet total de {money(downside["total"], True)}. Les effets ne sont pas cumulables entre scénarios.')
    else:
        stress = "Tension indéterminée faute de données." if r["incomplete_scenarios"] else "Aucun choc défavorable chiffré."
    split = r["allocation"]
    names = {"operating_cash_flow": "Flux d’exploitation", **_USES}
    missing = ", ".join(names[k].lower() for k in split["missing"])
    if missing:
        detail = f"Solde après emplois indéterminé. À documenter · {missing}."
    else:
        detail = f'Solde après emplois avant dette et loyers · {money(split["left_after_uses"], True)}.'
    if split["free_cash_flow"] is not None:
        detail += f' Flux d’exploitation après investissements · {money(split["free_cash_flow"], True)}, avant les autres emplois.'
    levers = [(_LEVERS[x["driver"]][0], money(x["cash_per_day"]) + (" (estimation)" if x["proxy"] else ""),
               _LEVERS[x["driver"]][1]) for x in r["levers"]]
    fact_rows = []
    for k, label in names.items():
        f = r["facts"].get(k)
        fact_rows.append((label, money(f["value"]) if f else "À obtenir",
                          f'[{f["source_id"]}, p. {f["page"]}]' if f else "Non documenté"))
    body += f"""<article><h2>Décisions opérationnelles du DG</h2><p>{stress}</p>
    {_table(("Levier à examiner", "Effet ponctuel", "Responsable"), levers)}
    <p class="note">{'' if r["cycle_available"] else 'Cycle complet inconnu. '}Les estimations utilisent les flux totaux à défaut de flux à crédit.
    Confirmer les échéances, le stock de sécurité et les obligations envers les fournisseurs.</p></article>
    <article><h2>Allocation historique du capital</h2><p>{detail}</p>
    {_table(("Poste", "Montant", "Référence"), fact_rows)}
    <p class="note">Ces montants historiques ne constituent pas une prévision.</p></article>"""
    return title, sub, body


def render_brief(report, synthetic=False):
    if report.get("external_action_authorized") is not False or report.get("requires_review") is not True:
        raise ValueError("invalid committee scope")
    scope = report["perimeter"]
    unit = {"units": "", "thousands": "k", "millions": "M", "billions": "Md"}[scope["unit"]]
    unit += "€" if scope["currency"] == "EUR" else " " + scope["currency"]

    def money(value, signed=False):
        return _number(value, unit, signed)

    if report["audience"] == "md":
        label = "Managing Director · Banque uniquement"
        headline, sub, content = _md(report, money)
    elif report["audience"] == "ceo":
        label = "CEO et direction générale"
        headline, sub, content = _ceo(report, money)
    else:
        raise ValueError("unknown audience")
    flag = "Démonstration fictive" if synthetic else "Usage interne"
    name = "Ateliers Boréal" if synthetic else _text(scope["entity_id"])
    refs = "".join(f'<li>[{_text(s["source_id"])}] {_text(s["title"])}</li>' for s in report["sources"])
    kind = "Consolidé" if scope["scope"] == "consolidated" else "Comptes individuels"
    return f"""<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
    <meta name="referrer" content="no-referrer"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src {_fingerprint(_CSS)}; base-uri 'none'; form-action 'none'">
    <title>{label} · {name}</title><style>{_CSS}</style></head><body><main>
    <header><div class="eyebrow"><span>{label}</span><span>{flag} · {_date_label(scope["as_of_date"])}</span></div>
    <h1>{headline}</h1><p>{sub}</p><p>{name} · {kind} · {_date_label(scope["period_start"])} – {_date_label(scope["period_end"])} · {unit}</p></header>
    {content}<footer><b>Sources des données historiques</b><ul>{refs}</ul>
    Les projections et seuils sont des hypothèses à valider. Aucune action externe autorisée. Aucune suspension levée.</footer>
    </main></body></html>"""
