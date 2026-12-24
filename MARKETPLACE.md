# Préparer une première mise en vente sur Agensi

Guide du créateur pour `trade-finance-cockpit`. Seule la section en anglais ci-dessous est destinée à la fiche. Conserver ce guide hors du ZIP.

## Proposition de fiche en anglais

**Title**

Trade Finance Cockpit for Annual Report Review

**Summary**

Turn a public annual report into a sourced treasury brief. Review working capital, challenge trade finance ideas and identify what still needs human review. Outputs are available in English or French.

**Description**

For treasury teams, financial analysts and trade bankers preparing an internal review. Start with a public report and a reporting date. Follow the evidence from the figures to the questions a reviewer should resolve. If the evidence is weak, the brief can explain why no opportunity qualifies.

**Three capabilities**

1. Trace financial figures to their source and distinguish reported facts, assumptions and missing information.
2. Assess collection, inventory and payment days, flag proxy inputs and leave unsupported ratios unavailable.
3. Rank trade finance ideas by evidence and fit, explain why they may fail and hold sensitive cases for internal review.

**Example questions**

- Which working capital indicators can we calculate from this report, and which inputs are missing?
- The group already offers supplier finance. What evidence would support expanding it?
- Can you prepare a French brief that separates internal review items from proposed treasury questions?

**Requirements and limits**

Use an agent connected to Agensi and provide public documents it can read. The prompt workflow works without Python. Optional automated checks require a compatible execution environment with Python 3.10+, jsonschema and referencing. An optional, separately billed comparison with standardised US public company statements requires explicit approval. The main review works without it.

Qualified human review is required. The skill provides research support only. It cannot grant compliance clearance, approve credit, contact clients or provide legal or investment advice.

## Vérifications du créateur

- **Droits.** La version publique sur GitHub reste sous [PolyForm Noncommercial](LICENSE). Avant toute vente, confirmer que le titulaire dispose des droits sur chaque contribution et peut accorder à la plateforme les droits de diffusion nécessaires. L’achat sur Agensi donne un droit d’utilisation personnel et non transférable via l’agent. Ne promettre ni téléchargement ni licence d’entreprise.
- **Offre.** Tester d’abord l’achat unique dans la catégorie Finance & Accounting. La valeur à démontrer est la possibilité de remonter d’une question de trésorerie à la donnée publiée, puis de voir pourquoi une piste a été écartée. Choisir le prix dans le formulaire. Le créateur reçoit 70 % du prix payé hors taxes après remises. La plateforme conserve 30 %, frais de paiement compris. Les frais des outils reviennent à la plateforme. Un remboursement ou une rétrofacturation peut annuler la part du créateur.
- **Paquet.** Depuis la racine du dépôt, vérifier les dépendances de `requirements.txt`, puis lancer `python3 scripts/build_skill.py`. Inspecter `dist/trade-finance-cockpit.zip`. Contrôler la présence d’un seul `SKILL.md`, des références nécessaires et l’absence de données client, de secrets et de fichiers de travail. Tester chaque script isolément comme le fera l’agent.
- **Essai.** Rejouer les trois questions sur des données fictives. Vérifier les références, le maintien d’un délai fournisseur inconnu en l’absence d’achats et la mise en attente des pistes sans contrôle de conformité. Refaire le test sans Python ni navigation. N’annoncer un contrôle automatique que si l’agent peut réellement l’exécuter.
- **Outil facultatif.** Vérifier avec `find_tools` le schéma de `financialdatasets.financials` et limiter la liste à ce seul outil. En cas de demande explicite, vérifier le symbole public, la période et le devis, puis attendre l’accord sur le coût avant exécution. Garder la comparaison en annexe, hors des scores. En cas de refus ou d’échec, livrer l’analyse principale sans surcoût.
- **Soumission.** Activer le mode créateur et configurer les versements. Vérifier la disponibilité du titre, les prérequis, les trois fonctionnalités et l’aperçu. Retirer tout lien externe et toute promesse de remboursement propre au vendeur. Après confirmation, suivre le contrôle de sécurité puis la revue humaine.
- **Après lancement.** Comparer les visites, les achats, les retours sur les analyses incomplètes et les remboursements. Corriger d’abord les écarts entre la fiche et le résultat. Tester ensuite une seule modification à la fois, par exemple le titre ou le prix.

### Références à revérifier avant soumission

[Conditions, sections 4 à 8](https://www.agensi.io/terms) · [Rémunération](https://www.agensi.io/docs/earnings-and-payouts) · [Format du ZIP](https://www.agensi.io/docs/packaging) · [Outils facultatifs](https://www.agensi.io/docs/tools-in-skills) · [Soumission](https://www.agensi.io/docs/submit-from-your-agent) · [Revue](https://www.agensi.io/docs/review-and-approval)
