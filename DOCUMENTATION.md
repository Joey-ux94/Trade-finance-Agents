# Documentation — Trade Finance Cockpit Factory

Cette documentation explique le parcours de revue documentaire et les analyses facultatives de la version 4. Le contrôle des données de la version 3.2 reste compatible avec les dossiers existants.

Pour démarrer, consulter le [guide utilisateur](prompts/00_USER_ENTRYPOINT.md), le [déroulé des contrôles](prompts/08_RUNBOOK.md) ou le [guide de déploiement](prompts/09_DEPLOYMENT_HOWTO.md).

---

## Revue sur pièces uniquement

Quand le mandat se limite aux rapports fournis, activer `document_only` dans le fichier de la carte. Pour chaque lacune, inscrire uniquement `investor_filing` dans la liste des recherches effectuées, puis une autre étape à mener, une question et un responsable. La carte porte la mention provisoire et désactive les liens externes. Le mode normal exige toujours deux recherches distinctes. Les suspensions restent en vigueur.

Les délais reposent sur la durée réelle du semestre ou de l’exercice. Sans achats comparables, laisser le délai fournisseur et le cycle complet indisponibles. Distinguer une variation de bilan d’un flux encaissé. Les sensibilités du tableau de bord sont affichées au millième de l’unité choisie, avec davantage de décimales pour les très faibles montants. Conserver le JSON pour les calculs.

## 1. Objectif du framework

À partir de documents publics, préparer un entretien de financement du commerce international. La synthèse Markdown et le cockpit interactif React / TypeScript / Tailwind exploitent les mêmes données contrôlées. Sur demande, la V4 permet aussi de simuler les besoins de trésorerie, d’examiner les conditions juridiques et documentaires ou de produire des supports de décision internes.

Le cockpit doit :

- séparer les faits, les inférences, les signaux OSINT, les données manquantes ;
- afficher les sources avec niveau de confiance et de fraîcheur ;
- proposer des angles commerciaux raisonnés et contraints par des contrôles anti-survente ;
- offrir un pré-screening compliance public-source (sans jamais se substituer à une clearance interne) ;
- rester gratuit en sources (aucune dépendance payante).

---

## 2. Architecture en agents

Le framework est une chaîne d'agents spécialisés, chacun avec une responsabilité unique.

### Agents principaux

| # | Agent | Rôle |
|---|---|---|
| 00a | Master Orchestrator | Contrôle global, séquençage |
| 00b | User Entrypoint | Front-door non-technique |
| 01 | Data Producer | Couche données factuelles |
| 02 | Market Research | Contexte sectoriel et peers |
| 03 | OSINT Discovery & Warning | Signaux faibles publics |
| 04 | Compliance Pre-Screening | Pré-screening public-source |
| 05 | Trade Finance Opportunity Detection | Angles commerciaux |
| 06 | Artifact UX/UI Builder | Génération artifact |
| 06B | Executive Brief | Synthèse Markdown lisible (langage simple) |
| 07 | Consolidated Data Model Schema | Schéma cible |
| 08 | Runbook | Manuel d'exécution |
| 09 | Deployment How-To | Setup Claude |
| 10 | Update On-Demand | Mise à jour ciblée |
| 11 | Update Quarterly | Mise à jour trimestrielle |
| 12 | Client Workspace Manager | Séparation des dossiers privés |
| 13 | Geo-Adaptive Source Routing | Routage sources |
| 14 | Repository Manager | Plan de versionnement des fichiers |

### Modules facultatifs de la V4

| N° | Module | Question traitée |
|---|---|---|
| 15 | [Montant et coût du financement](prompts/15_FINANCIAL_OPPORTUNITY_SIZING.md) | Quelle avance sur créances pourrait-on simuler après plafonds, intérêts et commissions ? |
| 16 | [Simulation du BFR](prompts/16_WORKING_CAPITAL_SIMULATOR.md) | Quel serait l’effet ponctuel d’une variation des délais clients, stocks ou fournisseurs ? |
| 17 | [Comparaison sectorielle](prompts/17_PEER_BENCHMARK.md) | Quels groupes sont comparables pour chaque ratio et lesquels faut-il exclure ? |
| 18 | [Revue juridique et documentaire](prompts/18_LEGAL_CONTRACT_REVIEW.md) | Quelles clauses, pièces ou dates restent à vérifier ? |
| 19 | [Examen contradictoire](prompts/19_RED_TEAM_REVIEW.md) | Quelles hypothèses ou utilisations multiples du même flux imposent une suspension ? |
| 20 | [Supports de décision](prompts/20_EXECUTIVE_EXPORT.md) | Quelles décisions préparer pour chacun des quatorze profils ? Où le Managing Director engage-t-il l’équipe, et où le CEO ou le DG met-il la trésorerie ? |
| 21 | [Import de données financières](prompts/21_FINANCIAL_DATA_CONNECTOR.md) | Quelles données d’un fichier public SEC Company Facts peut-on rapprocher du rapport annuel ? |
| 22 | [Toile des participations](prompts/22_EXPOSURE_NETWORK_AGENT.md) | Que risque le groupe si un partenaire détenu, garanti ou préfinancé ne paie plus ? Quelles holdings le contrôlent, à quoi sert chaque société, et qu’est-ce que cela change pour le trade finance ? |

### Flux principal (création initiale)

```
User → Master Orchestrator → User Entrypoint → Workspace Manager
                                                      ↓
                  Geo-Adaptive Source Routing (réduction du périmètre)
                                                      ↓
                          Import SEC facultatif (21) puis vérification
                                                      ↓
                          Data Producer (faits, dépôts, indicateurs)
                                                      ↓
                          Market Research (sector, peers, themes)
                                                      ↓
                          OSINT Discovery (signaux faibles)
                                                      ↓
                          Toile des participations (22, si publiée)
                                                      ↓
                          Opportunity Detection (angles trade finance)
                                                      ↓
                          Compliance Pre-Screening (filtre public)
                                                      ↓
                          Consolidation et contrôles (07)
                                                      ↓
                          Analyse V4 facultative (15–19)
                          et intégration des suspensions (07)
                                                      ↓
                          Executive Brief (synthèse Markdown lisible)
                                                      ↓
                          Artifact Builder (UI React/TS/Tailwind)
                                                      ↓
                          Exports internes demandés (20)
                                                      ↓
                          Plan de versionnement (14)
```

---

## 3. Conventions de données

### Casse JSON / TypeScript

- **Agents 01 à 05, 13** : produisent du JSON en **snake_case**.
- **Schéma consolidé (07)** : utilise du **camelCase TypeScript**.
- **Artifact Builder (06)** : convertit snake_case → camelCase à l'ingestion.

### Statuts d'évidence (publics)

- `Published` : publié officiellement par l'entité.
- `Filed` : déposé auprès d'un registre officiel.
- `Third-party` : rapporté par une source tierce réputée.
- `Inference` : déduction explicite, basée sur des indices.
- `Proxy` : indicateur de substitution.
- `Not publicly disclosed` : absent des sources publiques.
- `Not performed — source/tool not available` : non vérifié.
- `Not provided by upstream agents` : non transmis par l'amont.

### Statuts de confiance

`High` | `Medium` | `Low`

### Statuts compliance (public-source pre-screening)

- `no_public_red_flag_identified`
- `conditional_routine`
- `conditional_jurisdiction`
- `requires_compliance_escalation_before_discussion`
- `publicly_blocking_or_prohibited_indicator_identified`
- `manual_review_required`
- `not_performed_source_or_tool_unavailable`

Aucun statut n'équivaut à une clearance. Le mot `clear` est interdit.

### Statuts OSINT

- `Observed public signal`
- `Weak signal`
- `Unverified third-party claim`
- `Needs confirmation`
- `Discarded`

Niveau de warning : `Info` | `Caution` | `High caution`.

---

## 4. Politique de sources

`source_policy = free_only_strict`

### Autorisé

- Rapports annuels, URD, integrated reports, rapports de durabilité.
- Présentations investisseurs, communiqués de presse, pages IR.
- Registres légaux publics, gazettes officielles.
- Listes et règlements de sanctions des autorités compétentes (OFAC, UE, Royaume-Uni, ONU, SECO).
- Déclarations du GAFI relatives aux juridictions sous surveillance ou faisant l’objet d’un appel à l’action. Une surveillance renforcée ne suffit pas à établir une interdiction.
- Régulateurs publics, banques centrales, instituts statistiques.
- Organisations internationales (Banque Mondiale, FMI, OCDE, OMC, UNCTAD, Comtrade, FRED, Eurostat, ECB, ADB, AMF, GCC-Stat).
- Données douanières publiques.
- Presse accessible gratuitement et de réputation établie.
- RSS et open data.

### Interdit

- Bloomberg Terminal, Refinitiv / Reuters Eikon.
- FactSet, S&P Capital IQ, PitchBook.
- MSCI propriétaire.
- Moody's / Fitch / S&P paid reports.
- Broker research payant.
- Gartner / IDC / Forrester payants.
- Presse payante. Les titres publics servent uniquement à rechercher une source gratuite.
- Données volées, divulgation d’informations personnelles, contenus issus du dark web.
- Profilage personnel privé.

Si une donnée n'est accessible que via une source payante, employer `Not performed — source/tool not available` et la note `paid_source_required_not_used`.

---

## 5. Routage géo-adaptatif (agent 13)

Principe : ne pas activer toutes les sources de la planète. Réduire le périmètre aux pays / corridors / marchés effectivement pertinents pour l'entité ciblée.

### Critères d'activation d'une source

Une source n'est activée que si elle couvre :

- un pays où l'entité a une entité légale publique ;
- un pays où l'entité a un site, un sourcing, une fabrication, une distribution disclosés ;
- un pays matériellement exposé via la chaîne de valeur (marqué `Inference` ou `Proxy`) ;
- un marché de cotation ;
- un corridor commercial évidencé.

### Classes de sources

`Macro` | `Trade data` | `News` | `Corporate` | `Legal registry` | `Market data` | `Supplier risk` | `Political risk` | `Regulatory` | `Customs` | `Other`

### Profil d'accès

Chaque source porte :

- `api_friendly`, `rss_friendly`, `open_data_friendly`, `scrape_friendly` ;
- `fragile` ;
- `avoid` (avec raison) ;
- `legal_status_estimate` : Allowed / To be checked / Restricted / Not assessed.

---

## 6. Discipline anti-survente (agent 05)

Toute opportunité doit porter :

- l'enjeu business du client (pas le produit) ;
- l'implication cash / risque / résilience ;
- la base d'évidence ;
- la limitation ;
- l'objection client probable ;
- la contrainte interne banque ;
- les données à valider avant tout pitch ;
- la formulation la plus prudente en meeting senior ;
- une question de validation.

La seule échelle de pertinence va de 1 à 5. À partir de 4, il faut une preuve directe sur la cible, récente et localisable. Une note de 5 exige en plus un enjeu significatif et deux origines indépendantes. Les reprises du même document comptent une seule fois.

| Priorité commerciale | Critère avant contrôle |
|---|---|
| A | 4 ou 5, enjeu significatif, deux origines indépendantes et confiance moyenne ou élevée |
| B | Autres notes de 3 à 5 |
| C | 2, à surveiller |
| Drop | 1, à écarter |

La priorité et le droit de discuter d’une piste sont deux décisions distinctes. L’agent 04 retient le statut le plus restrictif entre les constats globaux et ceux de la piste. Une escalade plafonne A à B. Un indicateur bloquant impose `Blocked`. Ces deux cas, la revue manuelle et l’absence de contrôle imposent `hold`. La piste reste dans la revue interne. Seules les pistes A ou B classées `human_review` alimentent les questions à valider par un professionnel. Aucune action externe n’est autorisée.

### Contrôle local et intégration à un agent

Consulter le [guide de sécurité](SECURITY.md) avant de connecter un agent. Le calcul local doit fonctionner sans accès réseau ni secrets. Séparer chaque dossier, conserver les exports dans un répertoire privé et réserver toute dépense à un accord explicite sur un devis vérifié. Les consignes adressées au modèle ne suffisent pas à imposer ces restrictions dans l’hôte.

Le fichier [SKILL.md](SKILL.md) permet à un agent compatible de suivre le processus. Le [contrat technique](INTEGRATION.md) décrit le contrôle des données et ses limites. Le [cas fictif interactif](examples/demo.html) illustre la distinction entre cycle de trésorerie et encours mobilisable. Le [guide créateur](MARKETPLACE.md) détaille les vérifications à effectuer avant une distribution sur Agensi.

Pour chaque période comparable, le délai client, le délai de rotation des stocks et le délai fournisseur utilisent les soldes moyens et le nombre réel de jours. Le chiffre d’affaires et les achats totaux sont des approximations explicites des ventes et achats à crédit. Sans achats appropriés, le délai fournisseur reste inconnu et le cycle aussi. Le BFR commercial de clôture est calculé séparément. Ce solde ne mesure ni les économies ni un montant finançable.

### Contrôles supplémentaires de la V4

Le module 18 examine les conditions déclarées des cessions de créances, crédits documentaires et garanties indépendantes. Il relève notamment les écarts de dates, les pièces manquantes et les incertitudes sur la cessibilité. Les autres instruments demandent un examen juridique spécifique. L’outil ne peut établir ni l’authenticité d’une pièce ni la validité d’une clause.

Le module 19 vérifie si plusieurs pistes reposent sur le même flux et si celui-ci fait déjà l’objet d’un financement. Toute suspension supplémentaire impose `hold` à la piste concernée, même si sa priorité est A. Le statut de conformité initial reste visible. Les contrôles incomplets et les suspensions antérieures restent à traiter à chaque mise à jour. Seul un professionnel habilité peut examiner les justificatifs et décider de la suite.

---

## 7. Séparation OSINT (agent 03)

L'OSINT ne contamine jamais silencieusement :

- les datasets factuels ;
- les signaux de risque vérifiés ;
- les entités légales ;
- la base d'évidence d'une opportunité.

Si une opportunité s'appuie sur de l'OSINT, elle doit porter `osint_support_only = true` et la mention `OSINT support only — requires validation`.

Le cockpit présente les seuls signaux autorisés dans une zone distincte, avec un niveau d’alerte. Les éléments à examiner en interne restent exclus des supports de réunion et des données embarquées. Une vérification interne remplace toute question client sur une piste suspendue.

---

## 8. Modes d'exécution

### Modes par défaut

- **Live Research Mode** : navigation et outils disponibles.
- **Document-Only Mode** : pas de navigation, uniquement les documents uploadés.
- **Hybrid Mode** : mix.

Si un check n'a pas pu être réalisé : `Not performed — source/tool not available`. Ne jamais déduire l'absence de risque d'une absence de check.

### Profondeur

- **LIGHT** : premier passage, peu de documents, time-boxed.
- **STANDARD** : recommandé par défaut.
- **DEEP** : préparation RFP, account planning, sector head meeting.

### Essai local reproductible

Pour obtenir le tableau de bord, les résultats JSON, le modèle Excel et la présentation PowerPoint en une seule exécution, installer les dépendances indiquées dans `requirements.txt` puis lancer la commande suivante depuis la racine du dépôt.

```sh
python3 -m trade_finance.v4 --demo --output bundle --directory ../essai-v4
```

Ouvrir `cockpit.html` dans le nouveau répertoire. Sélectionner la vue de la trésorerie, puis celle du CFO. Passer au scénario de tension, vérifier le plafond débiteur dans le détail de l’avance et retrouver les contrôles qui suspendent la piste. Le mode `bundle` exige un dossier inexistant pour préserver les analyses précédentes.

Pour tester les formats séparément, le premier appel ci-dessous vérifie le dossier brut de la version 3.2. Les trois suivants utilisent les mêmes données fictives et les hypothèses de la V4.

```sh
python3 -m trade_finance < examples/review.json
python3 -m trade_finance.v4 --demo --output json
python3 -m trade_finance.v4 --demo --output html
python3 -m trade_finance.v4 --demo --output office --directory ../nouvel-export-prive
```

Les formats JSON et HTML sont transmis sur la sortie standard. Pour les documents Office, choisir un nouveau répertoire privé en dehors du dépôt. Le classeur `tresorerie.xlsx` reprend le premier scénario opérationnel. La présentation `comite.pptx` en compare au maximum deux, dans l’ordre fourni. Conserver le JSON pour consulter toutes les hypothèses, les contrôles et les autres scénarios. Aucune de ces commandes ne publie les résultats.

Dans le cas fictif, le BFR commercial passe de 57 à 65 M€ en 2025. Une réduction de dix jours des délais clients et de stockage libérerait ponctuellement **16 M€**. Le scénario de tension absorberait **15,5 M€**. L’avance sur créances, étudiée séparément, donnerait **23,7 M€ nets** après 0,3 M€ de coûts. Ces montants ne se cumulent pas. Le financement reste hypothétique et la piste suspendue.

### Dossier réel

Retirer `--demo` et transmettre sur l’entrée standard un objet JSON privé avec quatre clés obligatoires et deux clés facultatives, par exemple via `python3 -m trade_finance.v4 < ../prive/analyse.json`.

| Clé | Contenu attendu |
|---|---|
| `review` | Entrée brute de la revue 3.2, au format `schema_version = "1.0"`, avec les observations financières d’origine |
| `scenarios` | Périmètre, période, devise, unité et au moins une simulation de délais ou de financement |
| `peers` | Échantillon de comparaison à la même date d’analyse, ou `null`. La médiane exige au moins trois comparables par indicateur. |
| `controls` | Positions, flux, éléments contractuels et hypothèses à examiner. Un objet vide suspend toutes les pistes. |
| `decision_inputs` | Facultatif. Reprendre le périmètre exact de l’observation financière et ajouter les flux, soldes et lignes confirmées justifiés, avec une source et une page par montant. Voir [le contrat et l’exemple](INTEGRATION.md#v4-in-a-local-checkout). |
| `bank_terms` | Facultatif et confidentiel. Part du solde et marge supposées par la banque, par piste. Sans ces données, l’outil montre seulement le revenu annuel pour 0,10 % de marge sur l’encours moyen. |

L’Analyst contrôle les pièces, l’Associate rapproche le bilan des flux et le VP vérifie la structure de paiement. L’Associate Director teste les comparables. Le Director répartit les réserves et le MD décide des travaux internes à engager. Le banquier d’affaires compare les ressources existantes. L’expert supply chain vérifie les justificatifs du flux. Une objection chiffrée doit porter sa propre référence, même si le montant est déjà cité ailleurs.

Pour le CFO, l’effet mécanique correspond à l’opposé de la variation du BFR commercial. L’écart à expliquer est le flux de BFR publié diminué de cet effet. Il peut inclure change, périmètre et mouvements sans effet de trésorerie. La vue CEO rapporte le scénario le plus défavorable au flux d’exploitation positif de la même période uniquement si toutes les simulations sont chiffrées et qu’une sortie nette est simulée. La trésorerie doit encore établir le point bas hebdomadaire et vérifier la disponibilité des fonds.

Utiliser les références de dépôt et les hypothèses propres au dossier. Les chiffres fictifs ne complètent jamais des données manquantes. Si un contrôle échoue, écarter les résultats concernés jusqu’à correction. Sans outil d’exécution, préciser les vérifications effectuées manuellement et celles restant à faire. Ne jamais présenter une simulation comme une liquidité disponible.

---

### Notes distinctes du comité de direction

La version 4.1.0 ajoute les sorties HTML `--output md` pour la banque et `--output ceo` pour la direction générale. Les variantes `md-json` et `ceo-json` reprennent chacune le même périmètre que leur note. Les fichiers complets du cockpit et du comité demeurent réservés à la banque.

Dans la démonstration fictive, la piste O1 reste suspendue malgré un bénéfice économique supérieur. O2 dépasse le seuil interne. O3 reste en dessous. Côté entreprise, décaler de la deuxième à la huitième semaine une dépense de 7 M€ fait évoluer la marge minimale sous tension de −2 à +3 M€. Le coût du report et le risque en cours de semaine doivent encore être instruits.

Ces sorties acceptent un dossier V4 sans `bank_terms` et, si disponibles, les hypothèses du champ `plan`. Le [contrat des notes](INTEGRATION.md#committee-briefs) précise les justificatifs et le périmètre. Sans hypothèses chiffrées, les calculs concernés restent indisponibles.

## 9. Versioning et workspace

### Workspace privé par client

En dehors du dépôt public uniquement. En l’absence de stockage privé autorisé, travailler en mémoire sans annoncer de sauvegarde. Contrôler l’identité, les droits et la durée de conservation avant toute réutilisation.

```
clients/{client_slug}/
  README.md
  source_documents/
  cockpit_exports/
  update_inputs/
  agent_outputs/
  osint_warnings/
  compliance_notes/
  archive/
```

### Slug

Lowercase ASCII hyphen-separated, dérivé du nom client.

### Convention de versioning (artifact et brief)

| Mode | Nom de fichier |
|---|---|
| Initial | `{slug}_cockpit_v001_initial_YYYY-MM-DD.tsx` |
| On-demand update | `{slug}_cockpit_v00X_on_demand_YYYY-MM-DD.tsx` |
| Quarterly update | `{slug}_cockpit_v00X_quarterly_QX_YYYY.tsx` |
| Executive Brief | `{slug}_executive_brief_v00X_YYYY-MM-DD.md` (même version que l'artifact) |

Ne jamais écraser une version antérieure. Appliquer les règles de conservation et de suppression du stockage privé aux archives comme aux exports.

---

## 10. Sections obligatoires du cockpit

L'artifact final doit inclure au minimum :

1. Executive Dashboard
2. Business Areas
3. Trade Finance Heatmap
4. Iran / Middle East Cockpit
5. Geopolitical & Regulatory
6. OSINT Discovery & Warnings
7. Supply Chain Map
8. Opportunity Pipeline
9. Legal Entities
10. Data Quality Cockpit
11. Source Library
12. Missing Data Tracker
13. Inference Register
14. Banker Action Plan
15. Compliance Pre-Screening

Et trois bannières obligatoires :

- Bannière de mode d'exécution.
- Bannière de disclosure (listed / private / spin-off / carve-out / statutory caveat).
- Disclaimer compliance + disclaimer OSINT.

En complément de l'artifact, chaque création ou mise à jour normale produit un **Executive Brief** Markdown (voir `prompts/06B_EXECUTIVE_BRIEF_AGENT.md`) : l'essentiel en 30 secondes, top opportunités (scores toujours accompagnés de leur libellé et de la confiance), risques clés 🔴🟠🟢, qualité des données, questions client et légende complète — en langage simple, sans JSON.

---

## 11. Règles d'or

1. Ne jamais inventer une donnée manquante.
2. Ne jamais traiter des comptes statutaires d'une filiale comme des données groupe consolidées.
3. Ne jamais sommer mécaniquement les revenus de filiales.
4. Ne jamais convertir un signal OSINT faible en opportunité sans corroboration.
5. Ne jamais affirmer une exposition Iran / Russie / dual-use / PEP sans évidence publique forte.
6. Ne jamais présenter le pré-screening compliance comme une clearance.
7. Toujours afficher les sources et la confiance.
8. Toujours laisser au reviewer humain la décision finale.

---

## 12. Lecture conseillée par profil

### Banquier qui veut juste lancer un cockpit

1. `prompts/00_USER_ENTRYPOINT.md`
2. `prompts/09_DEPLOYMENT_HOWTO.md`

### Praticien qui veut comprendre la mécanique

1. Cette documentation
2. `prompts/08_RUNBOOK.md`
3. `prompts/00_MASTER_ORCHESTRATOR.md`

### Contributeur ou développeur prompt

1. `prompts/07_CONSOLIDATED_DATA_MODEL_SCHEMA.md`
2. Les agents dans l’ordre du [déroulé](prompts/08_RUNBOOK.md) et les modules V4 pertinents
3. `CONTRIBUTING.md`

---

## 13. Limitations connues

- Le framework dépend du modèle LLM utilisé. La qualité varie avec le modèle.
- Les sources gratuites sont parfois fragiles ou ToS-incertaines.
- Le rendu React dépend de l’hôte. Le rapport HTML local est disponible pour l’évaluation V4.
- Les comparaisons reposent sur les données fournies. L’outil vérifie les codes et les périodes. La pertinence économique de l’échantillon relève de l’analyste.
- Le connecteur 21 exploite hors ligne un fichier public SEC Company Facts compatible. Il faut vérifier les concepts comptables, les montants et les éventuels amendements dans le dépôt d’origine.
- Le module Iran / Middle East est volontairement scénarisé et conservateur. Il ne remplace pas une revue géopolitique professionnelle.

---

## 14. Évolutions souhaitées (voir Roadmap dans README)

- Overlays sectoriels.
- Multi-langue.
- Exports complémentaires vers Notion et PDF.
- Mode API / SaaS personnel.
- Évaluation des réponses produites par différents modèles.
- Cockpit comparatif (deux clients côte à côte).

---

## 15. Licence et contribution

Voir `LICENSE` (PolyForm Noncommercial 1.0.0) et `CONTRIBUTING.md`.
