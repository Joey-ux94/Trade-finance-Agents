# Documentation — Trade Finance Cockpit Factory

Walkthrough complet en français. Ce document est le point d'entrée pédagogique pour comprendre l'architecture, les flux et les règles du framework.

Pour l'utilisation pratique, voir aussi :
- `prompts/08_RUNBOOK.md` — séquence d'exécution recommandée
- `prompts/09_DEPLOYMENT_HOWTO.md` — déploiement avec Claude
- `prompts/00_USER_ENTRYPOINT.md` — front-door non-technique

---

## 1. Objectif du framework

Produire, à partir de documents publics, un cockpit Trade Finance utilisable en préparation d'un rendez-vous client senior, livré en deux couches issues du même modèle de données : un **Executive Brief** Markdown en langage simple (lisible en moins de 5 minutes) et un **artifact interactif** React / TypeScript / Tailwind.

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
| 12 | Client Workspace Manager | UX repository |
| 13 | Geo-Adaptive Source Routing | Routage sources |
| 14 | Repository Manager | Versioning fichiers |

### Flux principal (création initiale)

```
User → Master Orchestrator → User Entrypoint → Workspace Manager
                                                      ↓
                  Geo-Adaptive Source Routing (réduction du périmètre)
                                                      ↓
                          Data Producer (faits, filings, macro, news)
                                                      ↓
                          Market Research (sector, peers, themes)
                                                      ↓
                          OSINT Discovery (signaux faibles)
                                                      ↓
                          Opportunity Detection (angles trade finance)
                                                      ↓
                          Compliance Pre-Screening (filtre public)
                                                      ↓
                          Consolidation et contrôles (07)
                                                      ↓
                          Executive Brief (synthèse Markdown lisible)
                                                      ↓
                          Artifact Builder (UI React/TS/Tailwind)
                                                      ↓
                          Repository Manager (versioning)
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
- Listes de sanctions (OFAC, EU, UK Sanctions List, UN, SECO, FATF).
- Régulateurs publics, banques centrales, instituts statistiques.
- Organisations internationales (Banque Mondiale, FMI, OCDE, OMC, UNCTAD, Comtrade, FRED, Eurostat, ECB, ADB, AMF, GCC-Stat).
- Données douanières publiques.
- Presse libre et reputable.
- RSS et open data.

### Interdit

- Bloomberg Terminal, Refinitiv / Reuters Eikon.
- FactSet, S&P Capital IQ, PitchBook.
- MSCI propriétaire.
- Moody's / Fitch / S&P paid reports.
- Broker research payant.
- Gartner / IDC / Forrester payants.
- Presse payante. Les titres publics servent uniquement à rechercher une source gratuite.
- Material hacké, doxxing, dark web non corroboré.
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

Le fichier [SKILL.md](SKILL.md) permet à un agent compatible de suivre le processus. Le [contrat technique](INTEGRATION.md) décrit le contrôle des données et ses limites. Le [cas fictif interactif](examples/demo.html) illustre la distinction entre cycle de trésorerie et encours mobilisable. Le [guide créateur](MARKETPLACE.md) détaille les vérifications à effectuer avant une distribution sur Agensi.

Pour chaque période comparable, le délai client, le délai de rotation des stocks et le délai fournisseur utilisent les soldes moyens et le nombre réel de jours. Le chiffre d’affaires et les achats totaux sont des approximations explicites des ventes et achats à crédit. Sans achats appropriés, le délai fournisseur reste inconnu et le cycle aussi. Le BFR commercial de clôture est calculé séparément. Ce solde ne mesure ni les économies ni un montant finançable.

---

## 7. Séparation OSINT (agent 03)

L'OSINT ne contamine jamais silencieusement :

- les datasets factuels ;
- les signaux de risque vérifiés ;
- les entités légales ;
- la base d'évidence d'une opportunité.

Si une opportunité s'appuie sur de l'OSINT, elle doit porter `osint_support_only = true` et la mention `OSINT support only — requires validation`.

Le cockpit doit afficher l'OSINT dans une zone visuellement distincte, avec niveau de warning et question de validation.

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

---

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

Toujours préserver les versions antérieures. Ne jamais écraser.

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
2. Chaque agent dans l'ordre 01 → 14
3. `CONTRIBUTING.md`

---

## 13. Limitations connues

- Le framework dépend du modèle LLM utilisé. La qualité varie avec le modèle.
- Les sources gratuites sont parfois fragiles ou ToS-incertaines.
- Le rendu artifact dépend du client (Claude.ai supporte ; autres clients à vérifier).
- Les sections sectorielles (supply chain, peers) restent génériques tant qu'aucun overlay sectoriel n'est ajouté.
- Le module Iran / Middle East est volontairement scénarisé et conservateur. Il ne remplace pas une revue géopolitique professionnelle.

---

## 14. Évolutions souhaitées (voir Roadmap dans README)

- Overlays sectoriels.
- Multi-langue.
- Exports natifs (Notion, Excel, PowerPoint, PDF).
- Mode API / SaaS personnel.
- Évaluation des réponses produites par différents modèles.
- Agent devil's advocate.
- Cockpit comparatif (deux clients côte à côte).

---

## 15. Licence et contribution

Voir `LICENSE` (PolyForm Noncommercial 1.0.0) et `CONTRIBUTING.md`.
