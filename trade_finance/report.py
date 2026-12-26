"""Render a private V4 assessment as a French, self-contained HTML report."""

from base64 import b64encode
from datetime import date
from decimal import Decimal
from hashlib import sha256
from html import escape
from unicodedata import category


_METRICS = {"dso_days": "Clients", "dio_days": "Stocks", "dpo_days": "Fournisseurs", "ccc_days": "Cycle net"}
_SCENARIOS = {"improvement": "Amélioration", "stress": "Tension", "base": "Référence"}
_CAPS = {"advance_base": "base finançable", "facility_headroom": "ligne de crédit", "debtor_headroom": "limites par débiteur"}
_OWNERS = {"Treasury": "Trésorerie", "Compliance": "Conformité", "Legal": "Juridique", "Analyst": "Analyse", "Export": "Export"}
_CHECKS = {
    "compliance_hold": "Résoudre les réserves de conformité avant tout échange commercial.",
    "controls_missing": "Documenter les flux, conditions de financement et contrats.",
    "unsupported_assumptions": "Justifier l’éligibilité, les montants et le calendrier.",
    "limited_corroboration": "Obtenir une preuve indépendante et examiner le scénario défavorable.",
    "flow_unknown": "Identifier les factures, la livraison ou l’obligation sous-jacente.",
    "overlapping_flow": "Isoler les solutions alternatives sur un même flux et éviter tout cumul.",
    "funding_overlap": "Recenser les financements et garanties déjà en place.",
    "contract_missing": "Retrouver le contrat et les avenants applicables.",
    "manual_instrument": "Faire examiner les conditions propres à cet instrument.",
    "contract_evidence": "Retrouver la clause applicable et ses avenants dans une source à jour.",
    "law_and_forum": "Confirmer le droit applicable et la juridiction compétente.",
    "transfer_review": "Vérifier la cessibilité des créances et les consentements requis.",
    "priority_review": "Contrôler les notifications, l’opposabilité et le rang des droits.",
    "dilution_review": "Chiffrer les litiges et compensations et vérifier les recours.",
    "rules_review": "Vérifier les règles incorporées et leurs exclusions.",
    "place_unverified": "Confirmer le lieu, le canal et l’heure limite de présentation.",
    "dates_missing": "Vérifier les dates de présentation et d’expiration.",
    "expiry_review": "Vérifier l’échéance, les avenants et la date de réception.",
    "expiry_boundary": "Confirmer les heures d’ouverture à la date limite.",
    "documents_incomplete": "Rapprocher les pièces requises des documents disponibles.",
    "discrepancies_open": "Vérifier les écarts documentaires avec la banque.",
    "demand_review": "Vérifier l’indépendance de la garantie et les conditions d’appel.",
    "extension_review": "Examiner la prorogation et le préavis de non-renouvellement.",
    "shipment_terms_missing": "Vérifier les dates d’expédition et le délai de présentation.",
    "late_shipment": "Examiner le dépassement de la date limite d’expédition.",
    "presentation_window": "Recalculer le délai entre expédition et présentation.",
}
_EXCLUSIONS = {
    "accounting_standard": "normes comptables", "peer_group": "groupe de comparaison", "basis": "méthode",
    "scope": "périmètre", "period": "période", "after_cutoff": "publication tardive",
    "metric_missing": "ratio absent", "target_missing": "ratio cible absent", "proxy_mismatch": "bases de calcul différentes",
}
_STATUS = {
    "not_performed_source_or_tool_unavailable": "Pré-contrôle non réalisé",
    "manual_review_required": "Examen manuel requis",
    "requires_compliance_escalation_before_discussion": "Saisir la conformité",
    "publicly_blocking_or_prohibited_indicator_identified": "Indicateur bloquant",
    "conditional_jurisdiction": "Vigilance géographique",
    "conditional_routine": "Contrôles usuels requis",
    "no_public_red_flag_identified": "Aucune alerte dans les sources examinées",
}
_MISSING = "Indisponible"
_INPUTS = {
    "eligibility_pct": "part éligible", "advance_pct": "quotité avancée",
    "annual_rate_pct": "taux annuel", "fee_pct": "commission",
    "tenor_days": "durée", "day_basis": "base annuelle",
    "revenue": "chiffre d’affaires", "cost_of_sales": "coût des ventes",
    "credit_sales": "ventes à crédit", "purchases": "achats", "credit_purchases": "achats à crédit",
    "trade_receivables_open": "créances à l’ouverture", "trade_receivables_close": "créances à la clôture",
    "inventory_open": "stocks à l’ouverture", "inventory_close": "stocks à la clôture",
    "trade_payables_open": "dettes à l’ouverture", "trade_payables_close": "dettes à la clôture",
    **_CAPS,
}


def _text(value):
    if value is None:
        return _MISSING
    # Make invisible controls and direction overrides visible without altering
    # ordinary multilingual text or merging labels that differ by a control.
    visible = "".join(
        f"⟦U+{ord(ch):04X}⟧" if category(ch) in ("Cc", "Cf", "Cs", "Zl", "Zp") else ch
        for ch in str(value)
    )
    return escape(visible)


def _date_label(value):
    return date.fromisoformat(value).strftime("%d/%m/%Y") if value else _MISSING


def _number(value, suffix="", signed=False):
    if value is None:
        return _MISSING
    amount = Decimal(str(value))
    sign = "−" if amount < 0 else "+" if signed and amount else ""
    whole, _, fraction = format(amount.copy_abs(), ",f").partition(".")
    whole = whole.replace(",", "\u202f")
    fraction = fraction.rstrip("0")
    return sign + whole + ("," + fraction if fraction else "") + (" " + suffix if suffix else "")


def _days(value, signed=False):
    return _number(value, "j", signed)


def _list(values):
    return " · ".join(_text(item) for item in values) or "Aucun"


def _table(headers, rows):
    heading = "".join(f'<th scope="col">{h}</th>' for h in headers)
    body = ""
    for first, *cells in rows:
        content = "".join(f'<td data-label="{h}">{_text(cell)}</td>' for h, cell in zip(headers[1:], cells))
        body += f'<tr><th scope="row">{_text(first)}</th>{content}</tr>'
    return f'<table><thead><tr>{heading}</tr></thead><tbody>{body}</tbody></table>'


def _warning(item):
    code, separator, detail = item.partition(": ")
    label = _METRICS.get(code if code.endswith("_days") else code + "_days")
    if not separator:
        detail = code
    if code == "cash_effect":
        return "Effet total indisponible pour les variations demandées."
    if detail.startswith("missing "):
        names = detail.removeprefix("missing ").split(", ")
        reason = "Données manquantes — " + ", ".join(_INPUTS.get(k, k) for k in names)
    elif detail.startswith("zero "):
        key = detail.removeprefix("zero ")
        reason = "Dénominateur nul — " + _INPUTS.get(key, key)
    elif "in place of" in detail:
        key = detail.removeprefix("proxy using ").split()[0]
        reason = "Estimation à partir du montant total des achats" if key == "purchases" else "Estimation à partir du chiffre d’affaires"
    else:
        reason = {
            "includes proxy inputs": "Inclut des estimations",
            "unavailable baseline": "Référence indisponible",
            "incomplete turnover ratios": "Délais incomplets",
            "incomplete trade working capital balances": "Soldes incomplets à l’ouverture" if code == "open" else "Soldes incomplets à la clôture",
        }.get(detail, item)
    return f"{label} · {reason}" if label else reason


def _messages(items):
    if not items:
        return ""
    return '<ul class="alert">' + "".join(f"<li>{_text(_warning(text))}</li>" for text in items) + "</ul>"


def _selector(name, label, panels):
    # The browser only toggles pre-rendered panels. No input becomes script or a selector.
    options = "".join(f"<option>{_text(title)}</option>" for title, _ in panels)
    content = "".join(f'<section><h3 class="fallback">{_text(title)}</h3>{body}</section>' for title, body in panels)
    return f"""<div class="switch" id="{name}">
      <label hidden>{label}<select>{options}</select></label>
      <div class="panels" aria-live="polite">{content}</div>
    </div>"""


_PRODUCTS = {
    "SCF": ("Paiement anticipé des fournisseurs", "L’acheteur confirme la facture. La banque paie le fournisseur, puis l’acheteur règle à l’échéance.",
            "Écarter toute facture sans rapprochement commande, réception et facture ou sans approbation ferme du solde après acomptes."),
    "Receivables Finance": ("Cession de créances", "Le vendeur cède une facture. Vérifier qui encaisse le règlement du débiteur et qui porte le recours.",
            "Exclure les factures contestées, déjà cédées ou incessibles. Rapprocher les avoirs et les compensations."),
    "Inventory Finance": ("Financement des stocks", "Relier le propriétaire, le dépositaire et le prêteur aux lots que ce dernier pourrait réaliser.",
            "Écarter un lot sans titre vérifiable, rang établi ou débouché licite. Préserver le stock de sécurité."),
    "Guarantees": ("Garanties", "Identifier donneur d’ordre, banque garante et bénéficiaire. Pour une restitution d’acompte, le fournisseur demande la garantie au profit de l’acheteur.",
            "Vérifier le fait générateur, les pièces d’appel et l’extinction. Pour un acompte, isoler le solde versé et remboursable."),
    "Documentary Trade": ("Crédit documentaire", "L’acheteur mandate la banque émettrice au bénéfice du vendeur contre documents conformes.",
            "Suspendre en cas de pièces manquantes, de délai dépassé ou de divergence non levée."),
    "Import / Export Finance": ("Financement import / export", "Relier vendeur, acheteur, expédition et bénéficiaire du paiement.",
            "Écarter les flux sans destination, utilisateur final ou licences établis."),
    "ESG-linked Trade": ("Financement lié à des indicateurs de durabilité", "Identifier le débiteur, les flux et le vérificateur de la performance.",
            "Refuser un ajustement de marge sans indicateur vérifiable ni référence contractuelle."),
    "FX / Risk Management": ("Couverture de change", "Reconstituer les flux nets à payer ou recevoir par entité, devise et échéance.",
            "Écarter une couverture additionnelle si les contrats ou compensations existants neutralisent le risque."),
    "Trade-related Cash Management": ("Gestion des flux commerciaux", "Rapprocher comptes de collecte, payeurs et factures par devise.",
            "Exclure les fonds bloqués ou déjà affectés du solde utilisable."),
    "Other": ("Autre instrument", "Identifier le payeur, le bénéficiaire et le transfert de risque.",
              "Suspendre la structuration sans revue spécialisée de l’instrument."),
}
_DISPOSITION = {"hold": "Suspendue", "human_review": "Revue interne", "monitor": "Surveillance", "drop": "Écartée"}


def _fact(bridge, key, money, signed=False):
    fact = bridge["facts"].get(key)
    if not fact:
        return "non documenté"
    return (money(fact["value"], signed) +
            f' <small>[{_text(fact["source_id"])}, p. {_text(fact["page"])}]</small>')


def _files(result):
    rows = result["workfiles"]
    decisions = {r["opportunity_id"]: r for r in result["decisions"]}
    if len(rows) != len(decisions) or {r["opportunity_id"] for r in rows} != set(decisions):
        raise ValueError("unmatched decision files")
    sources = {r["source_id"] for r in result["sources"]}
    cards = []
    for pos, row in enumerate(rows):
        key = row["opportunity_id"]
        d = decisions[key]
        title, parties, stop = _PRODUCTS[row["product"]]
        facts = []
        for fact in row["evidence"]:
            if fact["source_id"] not in sources:
                raise ValueError("unlisted file evidence")
            facts.append(f'<li>{_text(fact["data_point"])} <small>[{_text(fact["source_id"])}] · {_text(fact["locator"])}</small></li>')
        owners = sorted({_OWNERS.get(f["owner"], f["owner"]) for f in result["controls"]["findings"]
                         if f["opportunity_id"] == key})
        owners = _list(owners) if owners else "Validation humaine requise"
        cards.append(f"""<details class="file" id="file-{pos}">
          <summary>{_text(key)} · {title} · {_DISPOSITION[d["disposition"]]}</summary>
          <div class="filebody">
            <section><h3>Éléments du dossier</h3><ul>{''.join(facts) or '<li>Aucune donnée directement attribuée à la cible.</li>'}</ul>
            <p><b>Objection possible</b> · {_text(row["objection"])}</p>
            <p><b>Contrainte à vérifier</b> · {_text(row["constraint"])}</p></section>
            <section><h3>Structure à vérifier</h3><p>{parties}</p>
            <p><b>Pièces attendues</b> · {_text(row["required_evidence"])}</p>
            <p class="stop">{stop}</p><p><b>Responsables</b> · {owners}</p></section>
          </div></details>""")
    if not cards:
        return ""
    return f"""<article id="files"><h2>Dossiers à instruire</h2>
      <p class="note">Usage interne. Les extraits et objections sont à vérifier. Les schémas de paiement sont indicatifs.
      La conformité, l’éligibilité des actifs et l’accord de crédit restent trois vérifications distinctes.</p>
      {''.join(cards)}</article>"""


_USES = {"capital_expenditure": "Investissements", "acquisitions": "Acquisitions",
         "equity_investments": "Prises de participation", "dividends": "Dividendes", "share_buybacks": "Rachats d’actions"}
_LEVERS = {"dso": ("Un jour gagné chez les clients", "Direction commerciale et finance"),
           "dio": ("Un jour de stock en moins", "Opérations"),
           "dpo": ("Un jour de plus chez les fournisseurs", "Achats, dans la limite des délais légaux")}
_TRADE_OFFS = {
    "uses_above_cash_flow": ("Les emplois dépassent-ils le flux d’exploitation ?", "Ralentir un emploi, ou accepter de puiser dans la trésorerie."),
    "short_debt_above_cash": ("La dette à moins d’un an dépasse-t-elle la trésorerie ?", "Préparer le refinancement avant l’échéance."),
    "modelled_stress": ("Que coûte la tension simulée ?", "Fixer un minimum de trésorerie et le responsable de l’alerte."),
    "hypothetical_draw": ("Avance bancaire ou encaissement plus rapide ?", "Comparer son coût à l’effort commercial. L’avance se rembourse."),
}


def _verdicts(result, money):
    """One sentence per senior reader. A missing fact is named, never replaced by a favourable reading."""
    md, ceo = result["direction"]["managing_director"], result["direction"]["chief_executive"]
    lead = _text(md["lead_opportunity_id"])
    team = {"open_internal_review": f"Ouvrir la revue interne de {lead}.",
            "clear_reservations_first": f"Lever d’abord les réserves de {lead}. Aucune équipe commerciale avant.",
            "commit_no_team": "N’engager aucune équipe sur ce dossier."}[md["decision"]]
    split = ceo["allocation"]
    if split["missing"]:
        names = {"operating_cash_flow": "Flux d’exploitation", **_USES}
        cash = "Allocation impossible à juger. À obtenir · " + ", ".join(names[k].lower() for k in split["missing"]) + "."
    elif Decimal(split["left_after_uses"]) < 0:
        cash = f'Les emplois dépassent le flux d’exploitation de {money(split["left_after_uses"].lstrip("-"))}.'
    else:
        cash = f'Il reste {money(split["left_after_uses"])} après ces emplois, avant dette et loyers.'
    return team, cash


def _direction(result, money, refs):
    """Two decision boards. The banker's board is never a client document."""
    view = result["direction"]
    if view.get("external_action_authorized") is not False:
        raise ValueError("invalid scope for the decision boards")
    if {r["opportunity_id"]: r["disposition"] for r in view["managing_director"]["rows"]} != {
            r["opportunity_id"]: r["disposition"] for r in result["decisions"]}:
        raise ValueError("reconcile the decision board with the held opportunities")
    team, cash = _verdicts(result, money)
    rows, assumed = view["managing_director"]["rows"], False
    ids = " ".join(f"[{key}]" for key in view["source_ids"])

    def figure(value, signed=False):
        return _MISSING if value is None else f"{money(value, signed)} {ids}"

    board = []
    for row in rows:
        assumed |= row["assumed_annual_income"] is not None
        owner = _OWNERS.get(row["first_owner"], "À désigner")
        count = row["blocking_reservations"]
        board.append((
            f'{row["opportunity_id"]} · {_PRODUCTS[row["product"]][0]}', _DISPOSITION[row["disposition"]],
            figure(row["closing_balance"]) if row["flow"] else "Aucun solde publié",
            figure(row["annual_income_per_10bp"]) if row["flow"] else "Non calculable",
            f"{count} à lever, d’abord {owner}" if count else "Aucune bloquante",
            money(row["assumed_annual_income"])))
    heads = ("Piste", "Décision", "Solde concerné", "Revenu annuel pour 0,10 % de marge", "Réserves", "Hypothèse de la banque")
    if not assumed:
        heads, board = heads[:-1], [r[:-1] for r in board]
    facts, ceo = view["facts"], view["chief_executive"]
    split = ceo["allocation"]

    def cited(key):
        row = facts.get(key)
        return ("Non documenté", "À obtenir") if not row else (money(row["value"]), f'[{row["source_id"]}, p. {row["page"]}]')

    uses = [("Flux d’exploitation", *cited("operating_cash_flow")), *((label, *cited(key)) for key, label in _USES.items()),
            ("Reste, avant dette et loyers", money(split["left_after_uses"], True), "Calculé " + ids)]
    share = split["returns_share_of_free_cash_flow_pct"]
    payout = (f'<p>Les actionnaires reçoivent {_number(share, "%")} du flux restant après investissements.{refs}</p>'
              if share is not None else "")
    levers = [(_LEVERS[r["driver"]][0], figure(r["cash_per_day"]) + (" (estimation)" if r["proxy"] else ""),
               _LEVERS[r["driver"]][1]) for r in ceo["levers"]]
    choices = []
    for r in ceo["trade_offs"]:
        question, action = _TRADE_OFFS[r["code"]]
        if r["amount"] is None:
            choices.append((question, _MISSING, _MISSING, "Obtenir les montants manquants."))
        elif Decimal(r["amount"]) == 0:
            choices.append((question, "Aucun écart", "Sans objet", "Rien à décider sur ce point."))
        else:
            choices.append((question, figure(r["amount"]), _days(r["collection_days"]), action))
    after = (f' Après la tension simulée, la trésorerie serait de {money(ceo["cash_after_stress"])}.{refs}'
             if ceo["cash_after_stress"] is not None else "")
    return f"""<article class="board" id="direction"><h2>Décisions de direction</h2>
      <section><h3>Managing Director · Où engager l’équipe ?</h3><strong>{team}</strong>
      {_table(heads, board) if board else "<p>Aucune piste dans ce dossier.</p>"}
      <p class="note">Le solde concerné est le total publié à la clôture, pas un volume gagné. Le revenu applique 0,10 % à l’encours moyen,
      avant risque, capital et coûts.{refs} Vue réservée à la banque, à ne jamais remettre au client.</p>
      <p class="stop"><b>Arrêter si</b> la conformité maintient la suspension, si le client a déjà financé ces flux,
      ou si le revenu ne paie pas le temps d’analyse.</p></section>
      <section><h3>CEO et DG · Où mettre la trésorerie ?</h3><strong>{cash}</strong>{payout}
      {_table(("Emploi du flux", "Montant", "Référence"), uses)}
      {_table(("Arbitrage", "Montant", "En jours d’encaissement", "Décision à prendre"), choices)}
      {_table(("Levier interne", "Effet unique", "Qui agit"), levers)}
      <p class="note">Un jour d’encaissement sert d’unité de mesure, pas d’objectif.{after} Vérifier les fonds bloqués avant de décider.</p></section>
    </article>"""


def _roles(result, money, refs):
    profiles = result["profiles"]
    bridge = result["decision_bridge"]
    if bridge.get("external_action_authorized") is not False:
        raise ValueError("invalid scope for financial evidence")
    finance, treasury, cfo = (profiles[k] for k in ("finance", "treasurer", "cfo"))
    analyst, associate, director = (profiles[k] for k in ("analyst", "associate_director", "director"))
    md, dg, ceo, export = (profiles[k] for k in ("md", "dg", "ceo", "export"))
    vp, supply = profiles["vp"], profiles["supply_chain"]
    rows = result["analysis"]["scenarios"]
    base = result["analysis"]["baseline"]
    adverse = next((s for s in rows if s["scenario_id"] == ceo["adverse_scenario"]), None)
    if ceo["incomplete_scenarios"]:
        downside = "Pire effet indéterminé. Au moins une simulation ne peut pas être chiffrée."
    elif not adverse:
        downside = "Aucun décaissement net simulé. La résistance à un choc reste à tester."
    else:
        downside = f'Tension la plus forte · {_text(_SCENARIOS.get(adverse["scenario_id"], adverse["scenario_id"]))} · {money(adverse["cash_effect"], True)}{refs}'
        share = ceo["adverse_share_of_operating_cash_pct"]
        if share is not None:
            downside += f' · {_number(share, "%")} du flux d’exploitation de la période de {_fact(bridge, "operating_cash_flow", money)}.'
    limits = []
    if not bridge["cycle_available"]:
        limits.append("Cycle complet inconnu.")
    if base["dpo_days"] is None:
        limits.append("Délai fournisseur inconnu.")
    if rows and all(s["dpo_change_days"] == 0 for s in rows):
        limits.append("Délais fournisseurs inchangés par hypothèse.")
    limits.extend(_text(_warning(s)) + "." for s in base["proxies"] if not s.startswith("ccc_days"))
    scope = " ".join(limits) or "Comparer les dates et les périmètres avant toute extrapolation."
    team, allocation = _verdicts(result, money)
    top = next(iter(result["direction"]["managing_director"]["rows"]), None)
    size = ""
    if top and top["flow"]:
        size = (f' Première piste · {_text(top["opportunity_id"])}, solde concerné {money(top["closing_balance"])}{refs}, '
                f'soit {money(top["annual_income_per_10bp"])} par an pour 0,10 % de marge{refs}.')
    lever = [r for r in result["direction"]["chief_executive"]["levers"] if r["cash_per_day"] is not None]
    gains = " · ".join(f'{_LEVERS[r["driver"]][0]} {money(r["cash_per_day"])}' for r in lever)
    gains = f" {gains}{refs}." if gains else " Leviers internes non calculables."
    amounts = " · ".join(f'{_text(_SCENARIOS.get(k, k))} {money(v, True)}' for k,v in treasury["cash_by_scenario"].items())
    cash = _fact(bridge, "cash_equivalents", money)
    debt = _fact(bridge, "debt_due_one_year", money)
    lines = _fact(bridge, "committed_undrawn", money)
    movement = bridge["balances_change"]
    reported = _fact(bridge, "reported_wc_cash_effect", money, True)
    gap = money(bridge["unreconciled_difference"], True)
    comparison = f'Effet mécanique du BFR commercial {money(bridge["implied_trade_cash_effect"], True)}{refs} · Effet de BFR publié {reported}.'
    cashflow = _fact(bridge, "operating_cash_flow", money, True)
    sources = _list(f"{key} ({count})" for key, count in analyst["origins"].items())
    coverage = _list(f"{_METRICS[k]} ({count})" for k, count in associate["coverage"].items())
    owners = _list(_OWNERS.get(o, o) for o in dg["owners"])
    queue = " · ".join(f"{_text(_OWNERS.get(k, k))} — {_list(ids)}" for k, ids in director["owner_queue"].items())
    products = lambda groups: " · ".join(f"{_PRODUCTS[k][0]} ({_list(v)})" for k, v in groups.items())
    items = products(vp["products"]) or "Aucune piste à structurer."
    draw = result["analysis"]["receivables_finance"]
    if draw is not None:
        cfo_card = ("Comparer le produit net au coût du financement existant",
                    f'Avance simulée · Brut {money(cfo["gross_advance"])} · Coût {money(cfo["cost"])} · Net {money(cfo["net_proceeds"])}{refs}',
                    "Écarter le tirage si recours, coûts non modélisés ou plafonds résiduels restent indéterminés.", "draw")
    else:
        cfo_card = ("Quel montant retenir dans le budget de trésorerie ?",
                    f"{comparison} Flux d’exploitation {cashflow}.",
                    "Aucune avance chiffrée. Isoler change, cessions et reclassements avant de reconduire un gain de trésorerie.", "cash")
    stock = money(movement["inventory"], True)
    # Illustrate the next check with an excerpt, never promote a held item.
    def example(*preferred, candidates=None):
        rank = {key: index for index, key in enumerate(preferred)}
        available = (r for r in result["workfiles"] if r["evidence"]
                     and (not rank or r["product"] in rank)
                     and (candidates is None or r["opportunity_id"] in candidates))
        file = min(available, key=lambda r: rank.get(r["product"], 0), default=None)
        if not file:
            return ""
        f = file["evidence"][0]
        if len(f["data_point"]) > 300:
            return f' Vérifier le dossier {_text(file["opportunity_id"])} · {_text(f["locator"])}.'
        return (f' Point à vérifier · {_text(file["opportunity_id"])} · {_text(f["data_point"])}'
                f' <small>[{_text(f["source_id"])}] · {_text(f["locator"])}</small>')
    sample = example()
    md_sample = example(candidates=set(md["internal_review"]))
    structure = example("Guarantees", "Documentary Trade", "SCF", "Receivables Finance", "Inventory Finance")
    operations = example("SCF", "Inventory Finance", "Import / Export Finance", "Receivables Finance")
    ceo_limit = "Ne pas engager de capital sans tester les échéances et le minimum de liquidité approuvé."
    target = "files" if result["workfiles"] else "controls"
    panels = [
        ("Trésorerie", "Quand le solde risque-t-il de passer sous le minimum ?",
         (amounts + refs if amounts else "Aucun scénario de délais.") + f" Trésorerie et équivalents à la clôture · {cash}.",
         "Établir le point bas sur treize semaines, par entité et devise. Retirer les fonds bloqués et les lignes déjà affectées.", "scenarios" if rows else "cash"),
        ("Spécialiste finance", "Expliquer le mouvement du BFR commercial",
         f'Ouverture {money(finance["opening"])} · Clôture {money(finance["closing"])} · Variation {money(finance["change"], True)}{refs}',
         "Rapprocher les flux clients, stocks et fournisseurs à périmètre et change constants.", "cash"),
        ("Direction financière · CFO", *cfo_card),
        ("Analyst · Trade finance", "Quelles preuves justifient chaque piste ?",
         f'Origines indépendantes par piste · {sources}. Sources du BFR · {_list(analyst["source_ids"])}.' + sample,
         "Reprendre les pages du dossier et distinguer montants publiés, déductions et hypothèses. Une republication ne corrobore pas un fait.", target),
        ("Associate · Analyse", "Rapprocher le bilan du tableau de flux", comparison + f" Écart à expliquer (publié moins mécanique) · {gap}{refs}.",
         "Vérifier périmètre, change et variations sans encaissement. Un écart ne prouve pas une erreur comptable.", "cash"),
        ("VP · Structuration", "Qui paie qui et quel risque est transféré ?", items + structure,
         ("Double financement à exclure · " + _list(vp["overlap_ids"]) + ". " if vp["overlap_ids"] else "") +
         "Vérifier les parties, l’échéance, le recours et la preuve de livraison.", target),
        ("Associate Director", "La comparaison avec les pairs est-elle défendable ?",
         (f'Écart de cycle à la médiane · {_days(associate["cycle_gap_days"], True)}. Échantillons · {coverage}.'
          if associate["coverage"] else "Aucun panel comparable. Classement et médiane indisponibles."),
         "Exiger au moins trois pairs admissibles par ratio et une base de calcul comparable.", "cash"),
        ("Director", "À qui confier la levée de chaque réserve ?", queue or "Aucune réserve remontée. Examen humain requis.",
         f'Pré-contrôles incomplets · {_list(director["unresolved_checks"])}. Désigner un responsable par pièce et fixer une date de revue.', "controls"),
        ("Managing Director", "Où engager l’équipe, et pour quel enjeu ?",
         f'<b>{team}</b>' + size + f' Suspensions · {md["held_count"]} sur {md["total_count"]}.' + md_sample,
         "Ne déduire aucun revenu bancaire des gains de BFR. Arrêter si le revenu possible ne paie pas le temps d’analyse.", "direction"),
        ("Banquier d’affaires", "Faut-il refinancer ou sécuriser un flux ?",
         f"Trésorerie et équivalents · {cash}. Dette à moins d’un an · {debt}. Lignes confirmées non tirées · {lines}.",
         "Comparer l’échéancier aux ressources mobilisables, aux sûretés et au coût complet. Tester d’abord le maintien des financements actuels.", target),
        ("Expert supply chain", "Quel flux reste éligible après contrôle des pièces ?",
         f'Variation des stocks · {stock}{refs}. ' + (products(supply["products"]) or "Aucun instrument de chaîne d’approvisionnement identifié.") + operations,
         "Rapprocher commande, réception, facture approuvée et acompte résiduel. Retirer les lots gagés et les créances déjà cédées.", target),
        ("Direction générale · DG", "Quels arbitrages traiter en comité ?",
         f'<b>{allocation}</b>{gains} Points à traiter · {dg["findings"]}. Équipes concernées · {owners}.',
         "Nommer un responsable et une date par levier et par réserve. Un gain de délai ne se produit qu’une fois.", "direction"),
        ("Présidence · CEO", "Le flux finance-t-il les investissements et les actionnaires ?", f"<b>{allocation}</b> " + downside + sample,
         ceo_limit + " Le flux d’exploitation sert de repère historique, sans garantie de liquidité disponible.", "direction"),
        ("Responsable export", "Le dossier permet-il de lancer l’expédition ?",
         f'Pistes suspendues · {_list(export["holds"])}. Contrôles juridiques et export · {len(export["checks"])}.',
         "Vérifier les contreparties, la destination, l’utilisateur final, les licences et les dates de présentation avant tout engagement.", "controls"),
    ]
    links = {"controls": "Voir les réserves", "files": "Examiner les dossiers", "cash": "Vérifier les calculs",
             "scenarios": "Comparer les scénarios", "draw": "Vérifier le tirage", "direction": "Voir le tableau de décision"}
    return _selector("roles", "Lecture par métier", [
        (role, f'<h3>{title}</h3><p>{value}</p><p class="note">{action}</p><p class="scope">{scope}</p>'
               f'<a href="#{dest}">{links[dest]} →</a>') for role, title, value, action, dest in panels
    ])


def _baseline(base, money, refs):
    metrics = list(_METRICS.items())[:3]
    longest = max([Decimal(1)] + [Decimal(base[k]) for k, _ in metrics if base[k] is not None])
    bars = ""
    for key, title in metrics:
        value = base[key]
        track = "<span></span>"
        if value is not None:
            width = Decimal(value) * 100 / longest
            track = (f'<svg aria-hidden="true"><rect width="{width:.3f}%" '
                     'height="100%" rx="6"></rect></svg>')
        bars += f'<div class="bar"><span>{title}</span>{track}<b>{_days(value)}</b></div>'
    return f"""<article class="dark">
      <div class="row">
        <div><h2>Cycle de trésorerie</h2><strong>{_days(base["ccc_days"])}</strong></div>
        <div><p>Besoin en fonds de roulement<br>commercial à la clôture</p>
             <b>{money(base["closing_trade_working_capital"])}</b>{refs}</div>
      </div>
      <div class="chart">{bars}</div>
      <p class="note">Cycle net = délai client + durée de stockage − délai fournisseur.</p>
      {_messages(base["proxies"] + base["warnings"])}
    </article>"""


def _operating(rows, money, refs):
    panels = []
    for row in rows:
        cash = row["cash_effect"]
        down = "down" if cash is not None and Decimal(cash) < 0 else ""
        cells = ""
        for driver, label, field in (("dso", "Clients", "receivables"), ("dio", "Stocks", "inventory"),
                                     ("dpo", "Fournisseurs", "payables")):
            cells += f"""<div><span>{label}</span><b>{money(row[field + "_cash_effect"], True)}</b>{refs}
              <span>{_days(row[driver + "_change_days"], True)} → {_days(row[driver + "_days"])}</span></div>"""
        title = _SCENARIOS.get(row["scenario_id"], row["scenario_id"])
        panels.append((title, f"""<div class="row">
            <div><strong class="{down}">{money(cash, True)}</strong>{refs}</div>
            <div><p>Cycle simulé</p><b>{_days(row["ccc_days"])}</b></div>
          </div><div class="strip">{cells}</div>{_messages(row["warnings"])}"""))
    if not panels:
        return "<p>Aucun scénario d’exploitation fourni.</p>"
    return _selector("scenarios", "Scénario", panels)


def _financing(result, money):
    draw = result["analysis"]["receivables_finance"]
    if not draw:
        return "<p>Aucune avance simulée.</p>"
    terms = result.get("terms") or {}
    values = [
        ("Créances éligibles", money(draw["eligible_receivables"])),
        ("Avance brute", money(draw["gross_advance"])),
        ("Intérêts", money(draw["interest_cost"])),
        ("Commission", money(draw["fee_cost"])),
        ("Coût total", money(draw["total_cost"])),
        ("Part éligible", _number(terms.get("eligibility_pct"), "%")),
        ("Quotité avancée", _number(terms.get("advance_pct"), "%")),
        ("Ligne résiduelle", money(terms.get("facility_headroom"))),
        ("Plafond débiteurs résiduel", money(terms.get("debtor_headroom"))),
        ("Taux annuel simple", _number(terms.get("annual_rate_pct"), "%")),
        ("Commission sur le brut", _number(terms.get("fee_pct"), "%")),
        ("Durée", _days(terms.get("tenor_days"))),
        ("Base annuelle", _days(terms.get("day_basis"))),
    ]
    caps = _list(_CAPS.get(k, k) for k in draw["binding_constraints"]) if draw["binding_constraints"] else _MISSING
    cost = ("Montant net inconnu tant que les hypothèses restent incomplètes."
            if draw["total_cost"] is None else f'Net hypothétique après déduction de {money(draw["total_cost"])} de frais et d’intérêts.')
    return f"""<strong>{money(draw["net_proceeds"])}</strong>
      <p>{cost}</p>
      <p class="note">Limite déterminante — {caps}. Vérifier les factures déjà financées et les recours.</p>
      <details><summary>Calcul et hypothèses de tirage</summary>
        {_table(("Paramètre", "Valeur"), values)}</details>{_messages(draw["warnings"])}"""


def _benchmark(peer):
    if not peer:
        return "<p>Aucun échantillon fourni.</p>"
    rows, details = [], ""
    for field, label in _METRICS.items():
        item = peer["metrics"][field]
        rows.append((label + (" (estimation)" if item["proxy"] else ""), _days(item["target"]),
                     _days(item["median"]), _days(item["gap"], True), item["count"]))
        members = _list(f"{name} {_days(v)}" for name, v in item["peer_values"].items())
        excluded = _list(f'{r["entity_id"]} ({_EXCLUSIONS.get(r["reason"], r["reason"])})' for r in item["excluded"])
        details += f"<p><b>{label}</b> — {members}. Exclusions — {excluded}.</p>"
    return f"""{_table(("Indicateur", "Cible", "Médiane", "Écart", "Pairs"), rows)}
      <p class="note">Minimum de {_text(peer["minimum_peers"])} pairs par médiane. Un écart n’établit aucun gain réalisable.</p>
      <details><summary>Entreprises retenues et exclusions</summary>{details}</details>"""


def _control_rows(result):
    status = _DISPOSITION
    rows = [
        (r["opportunity_id"], status[r["disposition"]], _STATUS.get(r["compliance_status"], r["compliance_status"]),
         "Incomplet" if r["missing_check"] else "À confirmer", r["independent_origins"])
        for r in result["decisions"]
    ]
    findings = [
        (f["opportunity_id"], _OWNERS.get(f["owner"], f["owner"]),
         "Suspension" if f["severity"] == "hold" else "Revue", _CHECKS.get(f["code"], f["message"]))
        for f in result["controls"]["findings"]
    ]
    content = _table(("Piste", "Décision", "Conformité", "Pré-contrôle", "Origines"), rows) if rows else "<p>Aucune piste.</p>"
    if findings:
        content += _table(("Piste", "Responsable", "Priorité", "Point à examiner"), findings)
    return content


_STYLES = """
:root{--ink:#142f37;--muted:#4c626a;--accent:#016455;--line:#d3e0dc;--tint:#e8f6ef;--rust:#903914}
*{box-sizing:border-box;min-width:0}
body{margin:0;background:#f2f6f4;color:var(--ink);font:16px/1.45 system-ui,sans-serif;
     font-variant-numeric:tabular-nums;overflow-wrap:anywhere}
.wrap{width:min(93%,1170px);margin:auto}
header{background:white;border-bottom:1px solid var(--line)}
header .wrap,.row,nav,.brand{display:flex;align-items:center;gap:16px;justify-content:space-between}
header .wrap{min-height:66px;padding-block:10px}
.brand{letter-spacing:-.4px;gap:10px;font-size:17px}
.logo{font-size:21px;padding:2px 9px;border-radius:10px;background:#11383d;color:#8defc9}
a{color:var(--accent);text-decoration-thickness:1px;text-underline-offset:.25em}
nav{font-weight:600;flex-wrap:wrap;font-size:.9rem}
a:focus-visible,select:focus-visible,summary:focus-visible{outline:3px solid #2364ba;outline-offset:4px}
h1,h2,h3,p{margin:0}
h1,h2,h3{line-height:1.24;letter-spacing:-.032em}
h1{font-size:clamp(2.1rem,4vw,2.9rem);margin:4px 0;letter-spacing:-.055em}
h2{font-size:1.28rem;margin-bottom:14px}
h3{font-size:1.08rem}
p+p,h3+p{margin-top:5px}
.intro{margin-block:28px 20px;align-items:center;flex-wrap:wrap}
.tag,label,.kicker{font-weight:700;font-size:.72rem;letter-spacing:.09em;text-transform:uppercase;color:var(--accent)}
.tag{background:#e2f3e9;border-radius:8px;padding:5px 10px;letter-spacing:.04em;white-space:normal}
.note,footer,.row p{color:var(--muted);font-size:.9rem}
.notice{color:#7a360c;background:#fff4e4;border:1px solid #eccda5;border-radius:12px;padding:13px 16px;
       font-size:.91rem;max-width:25rem}
.notice b{display:block;font-size:1rem}
.notice a{color:inherit}
article,#roles{background:white;border-radius:18px;border:1px solid var(--line);padding:clamp(18px,2.2vw,28px)}
#roles{display:grid;grid-template-columns:minmax(210px,25%) 1fr;gap:28px;padding-block:19px;align-items:center}
#roles .scope{background:var(--tint);font-size:.87rem;padding:8px 10px;border-radius:8px;margin:10px 0}
#roles a{font-size:.9rem;font-weight:650}
#files{margin-bottom:16px}
.board{margin-top:16px}
.board>section+section{margin-top:26px;padding-top:22px;border-top:1px solid var(--line)}
.board strong{font-size:clamp(1.25rem,2.2vw,1.6rem);letter-spacing:-.03em;margin:4px 0 12px}
.board td{overflow-wrap:break-word}
.board .stop{color:var(--rust);font-size:.92rem;margin-top:8px}
.file{border-top:1px solid var(--line);padding-top:6px}
.filebody{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(320px,100%),1fr));gap:16px;padding:12px 0}
.filebody section{background:#f4f8f7;padding:15px;border-radius:10px}
.filebody ul{padding-left:18px;font-size:.92rem}
.filebody li{margin-bottom:8px}
.filebody .stop{color:var(--rust)}
label{display:grid;gap:6px}
[hidden]{display:none!important}
select{background:white;color:var(--ink);border:1px solid #8fa9a3;border-radius:8px;font:600 .95rem system-ui;
       display:block;cursor:pointer;min-height:43px;padding:7px;max-width:100%;width:100%}
.cards{display:grid;grid-template-columns:1fr 1fr;gap:16px;margin-block:16px}
.dark{background:#10383d;color:white;border-color:#10383d}
.dark p,.dark .note{color:#c9dedc}
strong{display:block;font-size:clamp(2.1rem,4vw,3.1rem);letter-spacing:-.05em;color:var(--accent);line-height:1.12}
.dark strong{color:white}
strong.down{color:var(--rust)}
.row>div+div,.row>strong+div{text-align:right}
.row b{font-size:1.34rem}
.chart{display:grid;gap:14px;margin:24px 0}
.bar{display:grid;grid-template-columns:98px 1fr auto;align-items:center;gap:10px;font-size:.93rem}
.bar svg{width:100%;height:12px;background:#34565a;border-radius:6px;fill:#90e3bf}
.bar:nth-child(2) svg{fill:#a1ceff}
.bar:nth-child(3) svg{fill:#ffcb91}
#scenarios label{grid-template-columns:auto 1fr;align-items:center;gap:18px;margin-bottom:15px}
.strip{display:grid;grid-template-columns:repeat(3,1fr);background:var(--tint);padding:12px;gap:7px;
       margin-block:14px;border-radius:12px}
.strip span,.strip b{display:block}
.strip span{font-size:.83rem;color:var(--muted)}
.strip b{font-size:1.08rem;margin-block:3px}
article>.note,details,article>strong+p{margin-top:12px}
summary{cursor:pointer;font-weight:650;color:var(--accent);padding:8px 0}
details p{font-size:.89rem}
table{width:100%;border-collapse:collapse;font-size:.9rem;text-align:left;table-layout:auto}
th,td{padding:10px 8px;border-bottom:1px solid var(--line);vertical-align:top;overflow-wrap:anywhere;unicode-bidi:isolate}
th{font-weight:630}
th:first-child{padding-left:0}
thead{color:var(--muted);font-size:.82rem}
td:last-child{padding-right:0}
table+table,#sources{margin-top:16px}
.alert{padding:12px 12px 12px 28px;color:var(--rust);background:#fff4e4;border-radius:8px;font-size:.9rem}
footer{padding:22px 0 35px}
html{scroll-padding-top:16px}
@media(max-width:930px){
  .cards{grid-template-columns:1fr}
  .intro{align-items:stretch}
  .notice{max-width:none;flex:1 1 18rem}
  header .wrap{flex-wrap:wrap;gap:10px}
  nav{order:3;width:100%;justify-content:flex-start}
}
@media(max-width:660px){
  #roles{grid-template-columns:1fr;gap:14px}
  header .wrap{align-items:flex-start;flex-direction:column}
  nav{font-size:.85rem}
  .strip{padding:10px}
  .strip span{font-size:.75rem}
  .strip b{font-size:.92rem}
  .row{align-items:start}
  .row p,.note{font-size:.84rem}
  .row b{font-size:1rem}
  .bar{grid-template-columns:85px 1fr auto;font-size:.83rem}
  .intro{margin-top:20px}
  thead{position:absolute;height:1px;width:1px;overflow:hidden;clip-path:inset(50%)}
  table,tbody,tr,tbody th{display:block}
  tr{padding:9px 0;border-bottom:1px solid var(--line)}
  th,td{padding:2px 0;border:0}
  td{display:grid;grid-template-columns:35% 1fr;gap:8px}
  td::before{content:attr(data-label);color:var(--muted)}
}
@media print{
  body{background:white;font-size:11pt}
  .wrap{width:100%}
  .dark,.dark p,.dark .note,.dark strong{background:white;color:var(--ink)}
  article,.switch{break-inside:avoid}
  nav,.notice a{display:none}
}
"""
_SCRIPT = """
for (const block of document.querySelectorAll('.switch')) {
  const select = block.querySelector('select');
  const panels = block.querySelectorAll('.panels > section');
  const refresh = () => panels.forEach((panel, index) => panel.hidden = index !== select.selectedIndex);
  refresh();
  select.addEventListener('change', refresh);
  block.querySelector('label').hidden = false;
  block.querySelectorAll('.fallback').forEach(title => title.hidden = true);
}
"""


def _fingerprint(content):
    """CSP sources cover exactly the static UTF-8 blocks shipped with this module."""
    return "'sha256-" + b64encode(sha256(content.encode("utf-8")).digest()).decode("ascii") + "'"


_POLICY = (
    "default-src 'none'; base-uri 'none'; form-action 'none'; object-src 'none'; "
    "connect-src 'none'; frame-src 'none'; worker-src 'none'; "
    "script-src-attr 'none'; style-src-attr 'none'; "
    f"script-src {_fingerprint(_SCRIPT)}; style-src {_fingerprint(_STYLES)}"
)


def render(result, synthetic=False):
    """Present a validated V4 result without copying raw input or permitting outreach."""
    if (result.get("valid") is not True or result.get("external_action_authorized") is not False
            or result["controls"].get("external_action_authorized") is not False):
        raise ValueError("expected a validated, internal-only assessment")
    holds = {r["opportunity_id"] for r in result["decisions"] if r["disposition"] == "hold"}
    if holds != set(result["controls"]["held_opportunity_ids"]):
        raise ValueError("reconcile held opportunities before rendering")

    analysis = result["analysis"]
    base = analysis["baseline"]
    scale = {"units": "", "thousands": "k", "millions": "M", "billions": "Md"}[base["unit"]]
    unit = scale + ("€" if base["currency"] == "EUR" else (" " if scale else "") + _text(base["currency"]))

    def money(value, signed=False):
        if value is not None and abs(Decimal(value)) >= Decimal("0.001"):
            value = round(Decimal(value), 3)
        return _number(value, unit, signed)

    company = "Ateliers Boréal" if synthetic else _text(base["entity_id"])
    label = "Démonstration · Données fictives" if synthetic else "Dossier interne"
    scope = "Groupe consolidé" if base["scope"] == "consolidated" else "Comptes individuels"
    warning = ("1 piste suspendue" if len(holds) == 1 else f"{len(holds)} pistes suspendues") if holds else "Revue interne requise"
    sources = [(s["source_id"], s["title"], _date_label(s["publication_date"])) for s in result.get("sources", [])]
    if not set(base["source_ids"]) <= {s[0] for s in sources}:
        raise ValueError("unlisted financial source")
    if any(f["source_id"] not in base["source_ids"] for f in result["decision_bridge"]["facts"].values()):
        raise ValueError("unlisted cash flow source")
    refs = ' <small>' + " ".join(f"[{_text(key)}]" for key in base["source_ids"]) + "</small>"
    registers = _table(("Référence", "Publication", "Date"), sources) if sources else ""
    locked = result["profiles"]["cfo"].get("held_receivables_ids", [])
    lock_note = f'<p class="alert">Examen interne uniquement. Pistes suspendues — {_list(locked)}.</p>' if locked else ""
    return f"""<!doctype html>
<html lang="fr">
<head>
  <meta charset="utf-8">
  <meta name="referrer" content="no-referrer">
  <meta http-equiv="Content-Security-Policy" content="{_POLICY}">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{company} · Trade Finance · {label}</title>
  <style>{_STYLES}</style>
</head>
<body>
  <header><div class="wrap">
    <div class="brand"><b class="logo" aria-hidden="true">⇄</b><span><b>Trade Finance</b> Cockpit</span></div>
    <nav aria-label="Accès rapide">
      <a href="#direction">Direction</a><a href="#cash">Trésorerie</a><a href="#draw">Financement</a>
      <a href="#controls">Contrôles</a><a href="#sources">Sources</a>
    </nav>
    <span class="tag">{label}</span>
  </div></header>
  <main class="wrap">
    <div class="intro row">
      <div><span class="kicker">{scope} · {_date_label(base["period_start"])} – {_date_label(base["period_end"])}</span>
        <h1>{company}</h1>
        <p>Analyse au {_date_label(result["as_of_date"])} · Montants en {unit} · Durées en jours</p>
      </div>
      <aside class="notice"><b>{warning}</b>Aucune action externe autorisée.
        <a href="#controls">Voir les contrôles</a></aside>
    </div>
    {_roles(result, money, refs)}
    {_direction(result, money, refs)}
    <div class="cards" id="cash">
      {_baseline(base, money, refs)}
      <article>
        <h2>Effet sur la trésorerie</h2>
        {_operating(analysis["scenarios"], money, refs)}
        <p class="note">Variation du délai → durée simulée. Un effet positif libère de la trésorerie, un effet négatif en absorbe.</p>
      </article>
      <article id="draw">
        <h2>Avance sur créances · Simulation</h2>
        <p class="note">Montant purement théorique, sans offre ni recommandation. Ne jamais l’ajouter à l’effet d’exploitation.</p>
        {lock_note}{_financing(result, money)}
      </article>
      <article>
        <h2>Entreprises comparables</h2>
        {_benchmark(result.get("benchmark"))}
      </article>
    </div>
    {_files(result)}
    <article id="controls">
      <h2>Contrôles avant toute discussion commerciale</h2>
      <p class="note">La priorité commerciale ne lève aucune suspension. Les dossiers restent soumis aux validations internes.</p>
      {_control_rows(result)}
    </article>
    <article id="sources">
      <h2>Sources et limites</h2>
      <p>Période de {_text(base["period_days"])} jours.{refs} Les références des simulations désignent les données de départ. Les variations de délais sont des hypothèses internes.</p>
      {registers}
      <p class="note">Les scénarios reposent sur des volumes constants. Les effets ponctuels ne constituent ni un bénéfice ni une économie annuelle. Ne pas cumuler les scénarios.</p>
      <p class="note">Vérifier les pièces d’origine, les termes juridiques et le traitement comptable. Les montants indisponibles restent inconnus.</p>
    </article>
  </main>
  <footer class="wrap">
    <p>Usage interne · Version {_text(result["version"])} · Aucun accord de crédit ou de conformité.</p>
    <p lang="en">{_text(result["compliance_disclaimer"])}</p>
  </footer>
  <script>{_SCRIPT}</script>
</body>
</html>"""
