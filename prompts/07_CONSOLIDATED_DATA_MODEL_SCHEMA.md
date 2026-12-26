# CONSOLIDATED COCKPIT DATA MODEL SCHEMA
# Version 4.0.0

This schema is the target data model passed to the Artifact UX/UI Builder Agent.

Use snake_case for JSON agent outputs. The Artifact Builder may convert to camelCase for TypeScript at ingestion.

## 1. TypeScript model

```ts
type EvidenceStatus =
  | "Published"
  | "Filed"
  | "Third-party"
  | "Inference"
  | "Proxy"
  | "Not publicly disclosed"
  | "Not performed — source/tool not available"
  | "Not provided by upstream agents";

type ConfidenceLabel = "High" | "Medium" | "Low";

type ComplianceStatus =
  | "no_public_red_flag_identified"
  | "conditional_routine"
  | "conditional_jurisdiction"
  | "requires_compliance_escalation_before_discussion"
  | "publicly_blocking_or_prohibited_indicator_identified"
  | "manual_review_required"
  | "not_performed_source_or_tool_unavailable";

type SourceItem = {
  id: string;
  originId: string;
  evidenceRole: "target" | "context" | "osint" | "compliance";
  legalStatusEstimate: "Allowed" | "To be checked" | "Restricted" | "Not assessed";
  title: string;
  year?: string;
  publicationDate?: string;
  collectionDate?: string;
  url: string | null;
  publisher?: string;
  sourceType:
    | "Corporate"
    | "Legal filing"
    | "Regulatory"
    | "Press"
    | "Market data"
    | "Public database"
    | "Macro"
    | "Trade data"
    | "Inference";
  evidenceStatus: EvidenceStatus;
  confidence: ConfidenceLabel;
  reliabilityScore?: number;
  freshness?: "Current" | "Recent" | "Stale" | "Historical" | "Not assessed";
  comment: string;
};

type ClientProfile = {
  clientName: string;
  sector: string;
  ownershipType:
    | "Listed"
    | "Private"
    | "Family-owned"
    | "Private Equity-backed"
    | "State-owned"
    | "Subsidiary"
    | "Recent spin-off"
    | "Carve-out"
    | "Other";
  disclosureLevel: "High" | "Medium" | "Low" | "Very Low";
  executionMode: "Live Research Mode" | "Document-Only Mode" | "Hybrid Mode";
  reportingStructure: string[];
  mainGeographies: string[];
  mainBusinessAreas: string[];
  sourceDocuments: SourceItem[];
  keyDisclosureWarning: string;
};

type BusinessAreaItem = {
  id: string;
  name: string;
  category: string;
  type:
    | "Business Area"
    | "Product"
    | "Brand"
    | "Franchise"
    | "Geography"
    | "Manufacturing"
    | "Service Line"
    | "Corporate"
    | "Other";
  description: string;
  materiality: "High" | "Medium" | "Low";
  mainMarkets: string[];
  productionRegions: string[];
  customerTypes: string[];
  distributionChannels: string[];
  financials: {
    revenue?: string;
    growth?: string;
    ebitda?: string;
    ebit?: string;
    operatingMargin?: string;
    capex?: string;
    rdExpenses?: string;
    inventories?: string;
    receivables?: string;
    payables?: string;
    workingCapitalCommentary?: string;
    disclosureLevel: "High" | "Medium" | "Low" | "Very Low";
    evidenceStatus: EvidenceStatus;
    confidence: ConfidenceLabel;
    sourceRefs: string[];
  };
  supplyChain: {
    keyInputs: string[];
    supplierTypes: string[];
    sourcingRegions: string[];
    manufacturingFootprint: string[];
    logisticsModel: string[];
    distributionModel: string[];
    stockSpecificity: string[];
    regulatorySensitivity: "High" | "Medium" | "Low" | "Not assessed";
    qualityRisks: string[];
    esgIssues: string[];
    keyRisks: string[];
  };
  tradeFinance: {
    scfScore: number;
    receivablesFinanceScore: number;
    guaranteesScore: number;
    documentaryTradeScore: number;
    inventoryFinanceScore: number;
    esgLinkedTradeScore: number;
    fxRiskScore: number;
    strategicAccessScore: number;
    overallPotential: "Very High" | "High" | "Medium" | "Low";
    confidenceScore: ConfidenceLabel;
    evidenceBasis: string;
    priorityProducts: string[];
    bankerInsight: string;
    commercialAngles: string[];
    clientQuestions: string[];
    reasonThisMayNotBeBankable: string;
    likelyClientObjection: string;
    internalBankConstraint: string;
    dataNeededBeforePitching: string;
    safestSeniorMeetingWording: string;
    nextBestAction: string;
  };
  sources: SourceItem[];
  missingData: string[];
};

type GeopoliticalRiskItem = {
  id: string;
  riskDriver: string;
  region: string;
  scenarioOrObservedFact: "Observed fact" | "Scenario";
  transmissionChannel: string;
  exposureForTarget: "Direct" | "Indirect" | "Hypothetical" | "Not assessed";
  clientActivitiesExposed: string[];
  probability: "Low" | "Medium" | "High" | "Not assessed";
  severity: number;
  impactOnRevenue: string;
  impactOnMargin: string;
  impactOnWorkingCapital: string;
  impactOnSupplyChain: string;
  tradeFinanceMitigants: string[];
  clientQuestions: string[];
  evidenceStatus: EvidenceStatus;
  confidence: ConfidenceLabel;
  sources: SourceItem[];
  inferenceFlag: boolean;
};

// Iran / Middle East dedicated types

type IranMiddleEastScenario = {
  id: string;
  scenarioName: string;
  scenarioType: "Observed fact" | "Scenario";
  description: string;
  triggerEvent: string;
  region: string;
  affectedCorridors: string[];
  transmissionChannels: string[];
  exposureForTarget: "Direct" | "Indirect" | "Hypothetical" | "Not assessed";
  affectedBusinessAreas: string[];
  probability: "Low" | "Medium" | "High" | "Not assessed";
  severity: number;
  timeHorizon: "Immediate" | "Short term" | "Medium term" | "Long term";
  impactOnRevenue: string;
  impactOnMargin: string;
  impactOnSupplyChain: string;
  impactOnInsuranceAndFreight: string;
  sanctionsImplications: string;
  tradeFinanceMitigants: string[];
  clientQuestions: string[];
  evidenceStatus: EvidenceStatus;
  confidence: ConfidenceLabel;
  sources: SourceItem[];
  warningBadge: "None" | "Caution" | "High caution";
};

type IranMiddleEastHeatmapCell = {
  id: string;
  rowLabel: string;
  columnLabel: string;
  exposureLevel: "None" | "Low" | "Medium" | "High" | "Not assessed";
  exposureType: "Direct" | "Indirect" | "Hypothetical" | "Not assessed";
  rationale: string;
  evidenceStatus: EvidenceStatus;
  confidence: ConfidenceLabel;
  linkedScenarioIds: string[];
};

type OSINTItem = {
  id: string;
  title: string;
  summary: string;
  sourceTitle: string;
  sourceUrl: string;
  sourceType:
    | "Official registry"
    | "Regulator"
    | "Sanctions list"
    | "Procurement portal"
    | "Court notice"
    | "Press"
    | "Corporate"
    | "Job posting"
    | "Trade data"
    | "Other";
  publicationDate?: string;
  collectionDate: string;
  country?: string;
  relatedEntity: string;
  relatedBusinessArea?: string;
  osintStatus:
    | "Observed public signal"
    | "Weak signal"
    | "Unverified third-party claim"
    | "Needs confirmation"
    | "Discarded";
  warningLevel: "Info" | "Caution" | "High caution";
  visibilityInCockpit: "Show" | "Show with warning" | "Hide from executive view" | "Do not use";
  freshness: "Current" | "Recent" | "Stale" | "Historical" | "Not assessed";
  reasonToMonitor: string;
  potentialTradeFinanceRelevance: string;
  riskOfFalsePositive: "High" | "Medium" | "Low";
  clientValidationQuestion: string;
  evidenceStatus: EvidenceStatus;
  confidence: ConfidenceLabel;
  sourceRefs: string[];
};

type LegalEntityItem = {
  id: string;
  legalEntityName: string;
  country: string;
  identifier?: string;
  businessRole:
    | "Holding"
    | "Manufacturing"
    | "R&D"
    | "Distribution"
    | "Commercial"
    | "Services"
    | "IP"
    | "Finance"
    | "Not clear"
    | "Other";
  availableFinancials: string[];
  revenue?: string;
  ebit?: string;
  netIncome?: string;
  inventories?: string;
  receivables?: string;
  payables?: string;
  employees?: string;
  fiscalYear?: string;
  currency?: string;
  filingSource: string;
  filingUrl: string;
  relatedBusinessActivity: string;
  tradeFinanceRelevance: "Very High" | "High" | "Medium" | "Low";
  comparabilityWarning: string;
  evidenceStatus: EvidenceStatus;
  confidence: ConfidenceLabel;
};

// One per company shown in the ownership view, with the investor. See 22, step 6.
type CompanyProfile = {
  name: string;
  purpose: string | null;
  basis: "fact" | "inference" | null;
  question: string | null;
  websiteStatus: "official" | "related" | "none_found" | "withheld" | "not_a_company";
  websiteUrl: string | null;
  websiteNote: string | null;
  sourceRefs: string[];
};

type OpportunityItem = {
  id: string;
  rank: number;
  businessArea: string;
  geography?: string;
  tradeFinanceProduct: string;
  clientBusinessIssue: string;
  cashOrRiskImplication: string;
  rationale: string;
  plainLanguageSummary: string;
  score: number;
  priority: "A" | "B" | "C" | "Drop" | "Blocked";
  isMaterial: boolean;
  independentOrigins: number;
  disposition: "human_review" | "monitor" | "drop" | "hold";
  missingCheck: boolean;
  confidenceLevel: ConfidenceLabel;
  evidenceBasis: Array<{
    sourceId: string;
    locator: string;
    dataPoint: string;
    evidenceStatus: EvidenceStatus;
  }>;
  limitation: string;
  linkedRisk: string;
  linkedWorkingCapitalIssue: string;
  targetStakeholder: string;
  commercialAngle: string;
  reasonThisMayNotBeBankable: string;
  likelyClientObjection: string;
  internalBankConstraint: string;
  dataNeededBeforePitching: string;
  safestSeniorMeetingWording: string;
  nextBestAction: string;
  questionToValidate: string;
  complianceStatus: ComplianceStatus;
  osintSupportOnly: boolean;
};

type DataEvidenceItem = {
  id: string;
  dataPoint: string;
  value: string;
  businessArea?: string;
  geography?: string;
  sourceName: string;
  sourceUrl: string;
  sourceType:
    | "Corporate"
    | "Legal filing"
    | "Regulatory"
    | "Press"
    | "Market data"
    | "Public database"
    | "Macro"
    | "Trade data"
    | "Inference";
  evidenceStatus: EvidenceStatus;
  year: string;
  confidenceLevel: ConfidenceLabel;
  limitation: string;
  manualVerificationLink?: string;
};

type DisclosureGapItem = {
  id: string;
  missingData: string;
  businessArea: string;
  whyItMattersForTradeFinance: string;
  likelyOwnerAtClient:
    | "Group Treasury"
    | "CFO"
    | "Procurement"
    | "Supply Chain"
    | "Industrial Operations"
    | "Quality"
    | "Regulatory Affairs"
    | "Market Access"
    | "Regional CFO"
    | "Tax"
    | "Legal"
    | "ESG"
    | "Sales"
    | "Operations"
    | "Other";
  bestPublicProxy: string;
  questionToAskClient: string;
  priority: "High" | "Medium" | "Low";
};

type InferenceItem = {
  id: string;
  inference: string;
  basisForInference: string;
  supportingSources: SourceItem[];
  commercialRelevance: string;
  riskOfError: "High" | "Medium" | "Low";
  howToValidateWithClient: string;
};

type BankerActionPlan = {
  beforeMeeting: string[];
  duringMeeting: {
    seniorQuestions: string[];
    nonProductLedAngles: string[];
    productLedAnglesIfConfirmed: string[];
  };
  afterMeeting: string[];
};

type ExecutiveBrief = {
  language: string;
  asOfDate: string;
  artifactVersion: string;
  overallReliability: "green" | "amber" | "red";
  tldrBullets: string[];
  recommendedFilename: string;
  markdown: string;
};

type ComplianceFinding = {
  findingId: string;
  opportunityId: string | null;
  checkedOn: string | null;
  scope: string;
  complianceStatus: ComplianceStatus;
  sourceRefs: string[];
  evidenceBasis: string;
  limitation: string;
};

type WorkingCapitalResult = {
  entityId: string;
  scope: "consolidated" | "standalone";
  periodStart: string;
  periodEnd: string;
  periodDays: number;
  currency: string;
  unit: "units" | "thousands" | "millions" | "billions";
  sourceIds: string[];
  dsoDays: string | null;
  dioDays: string | null;
  dpoDays: string | null;
  cccDays: string | null;
  openingTradeWorkingCapital: string | null;
  closingTradeWorkingCapital: string | null;
  changeTradeWorkingCapital: string | null;
  proxies: string[];
  warnings: string[];
};

type CockpitDataModel = {
  asOfDate: string;
  complianceFindings: ComplianceFinding[];
  workingCapital: WorkingCapitalResult[];
  externalActionAuthorized: false;
  clientProfile: ClientProfile;
  sources: SourceItem[];
  businessAreas: BusinessAreaItem[];
  geopoliticalRisks: GeopoliticalRiskItem[];
  iranMiddleEastScenarios: IranMiddleEastScenario[];
  iranMiddleEastHeatmap: IranMiddleEastHeatmapCell[];
  osintItems: OSINTItem[];
  legalEntities: LegalEntityItem[];
  companyProfiles: CompanyProfile[];
  opportunities: OpportunityItem[];
  dataEvidence: DataEvidenceItem[];
  disclosureGaps: DisclosureGapItem[];
  inferenceRegister: InferenceItem[];
  bankerActionPlan: BankerActionPlan;
  executiveBrief: ExecutiveBrief;
  complianceDisclaimer: string;
  osintDisclaimer: string;
};
```

## 2. Geo-adaptive source routing addendum

This schema must integrate `geo_source_routing_plan` from `13_GEO_ADAPTIVE_SOURCE_ROUTING_AGENT.md` when available.

Rules:

1. Use only activated sources relevant to the reduced perimeter.
2. Do not add other countries or regions unless newly evidenced.
3. Preserve each source access profile.
4. If a source is fragile, paywalled or ToS-unclear, do not scrape it automatically.
5. Make source warnings visible downstream.
6. If browsing/tools are unavailable, mark checks as `Not performed — source/tool not available`.

Additional fields where applicable:

```json
{
  "geo_source_routing_refs": ["source_id"],
  "access_warning": "None | Automation caution | Fragile source | Use headlines only | Manual review required | Avoid",
  "reduced_perimeter_reason": "string"
}
```

## 3. Case convention

- Agents 01–05, 13: produce JSON in `snake_case`.
- This schema (07): uses `camelCase` TypeScript types.
- The Artifact Builder (06): converts `snake_case` keys to `camelCase` at ingestion. Enum values are preserved exactly.

## 4. Reconciliation before either view

1. Merge permitted source registries by stable `source_id`, checking duplicates for conflicts. Preserve `origin_id` across mirrors. Map `source_registry` to `sources`, `source_id` to `id` on a source, `osint_id` to `id` on an OSINT item and `confidence_label` to `confidence` there. Map `opportunity_pipeline` to `opportunities` and `opportunity_id` to `id` on an opportunity. Preserve references in nested records. Keep absent URLs null. Resolve aliases before converting other keys.
2. Keep the complete private evidence record. If running the optional checker, use the full agent envelope described in `INTEGRATION.md` or construct the smaller projection specified by `schemas/review.schema.json` and `INTEGRATION.md` from 01, 04 and 05. Exclude preliminary compliance statuses from the opportunity projection. Retain all findings, including hidden review gaps, in the private record. Never claim the checker ran without its result.
3. Attach each decision by opportunity ID. Without automation apply 05's preliminary priority and 04's strongest-status rule manually. Missing coverage sets `missingCheck`. A blocking indicator sets `Blocked`. Escalation caps A at B. The four hold statuses override all dispositions. Otherwise A/B → `human_review`, C → `monitor`, Drop → `drop`. Replace held wording, draft questions and client actions with internal hold instructions in every view. A rank never overrides a hold. Never expose raw private findings in external content.
4. Calculate working capital under 01 from original comparable inputs. Preserve warnings, nulls and proxy flags. Apply any requested V4 checks below before freezing one reconciled snapshot for 06B, 06 and 20. Exclude invalid records and show affected gaps. Never use an older favourable decision or a model-supplied override.

## 5. Optional V4 assessment and additional holds

The 3.2 review input retains `schema_version = "1.0"`. Keep the original agent envelope or raw projection, the review result, the display model above and the V4 assessment distinct. Never append V4 fields to the closed projection. Agent 21 can stage public filing inputs upstream of 01 after human verification.

The V4 input is an object with exactly four keys.

| Key | Input |
|---|---|
| `review` | Original projection or agent envelope, including the raw 01 observations |
| `scenarios` | Agent 16 configuration with the six matching perimeter fields and Agent 15 financing terms or null in `receivables_finance` |
| `peers` | Agent 17 configuration with the same cut-off, or null to skip comparison |
| `controls` | Agent 19 positions with Agent 18 contract terms. An empty object leaves all opportunities on hold. |

Reconcile the returned `decisions` by `opportunity_id`. Preserve `priority`, `independent_origins`, `compliance_status` and `missing_check` from the core review. Require the same IDs and cut-off. If either review holds an ID or it appears in `controls.held_opportunity_ids`, apply `disposition = "hold"` to that opportunity and remove its meeting language, questions and client actions. Keep `controls.additional_held_opportunity_ids` for explaining changes. A legal hold does not change the public compliance status. Treat inconsistencies or missing results as unresolved and withhold affected outputs.

Retain `analysis`, `benchmark`, `controls.findings` and `profiles` as a separate private assessment. Label assumptions, excluded peers, gaps and simulated amounts in any rendered view. Never count derived values as independent evidence. Preserve `external_action_authorized = false` throughout. A valid result requires human review.

# END OF SCHEMA
