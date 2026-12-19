# Backend data gaps for the frontend

This document tracks fields or endpoints not currently exposed by FastAPI. The UI shows an unavailable state for these items and does not infer a legal result.

| Screen / widget | Available data | Gap | Proposed additive API |
|---|---|---|---|
| International transfer results: EDPB criteria 1–3 | Overall transfer status, roles, Article 3 answer, reasoning, missing information; questionnaire exporter and disclosure answers | No criterion-by-criterion result, and criterion 3 is not a standalone backend result | Add `criteria` with three status values and per-criterion fact/reasoning in `TransferAssessmentResult` |
| World map / country panel | Assessment countries on questionnaire and result records | No ISO country identifiers, country classification, adequacy lookup endpoint, or coverage scope catalog | Add a versioned read-only knowledge-base endpoint returning country identifiers and source/version/scope; never have the frontend classify |
| Global map routes | Paginated list summary and full assessment detail | List summaries omit exporter/importer countries and transfer mechanism; route view must load detail records individually | Add optional exporter/importer/mechanism fields to list summaries |
| Legal Framework reference library | Legal references attached to saved assessment results | No general legal knowledge-base endpoint | Add a versioned, source-cited read-only endpoint for configured legal articles and guidance |
| Vendor Intelligence | Vendor details and subprocessor names per assessment | No vendor entity/deduplication endpoint; no dedicated vendor risk profile | Add a read-only vendor aggregation endpoint keyed by stable vendor identifier |
| Overview: evidence completion / open review counts | Complete assessment findings and evidence gaps through detail endpoint | List summary has no evidence/review counts | Add display-only counts to list summaries |
| Results: risk-score methodology | Score, category and per-score contributing factors | Assessment response omits scoring model methodology/threshold details beyond knowledge-base version | Add risk methodology, threshold explanations and model version in assessment output |
| Risk Analysis: risk by transfer mechanism and GDPR article | Categories on list summaries; mechanism and findings are in the full detail response | No aggregate endpoint or list summary dimensions for these charts | Add read-only aggregation or optional summary counts by mechanism/article, with pagination metadata |
| Settings: API health and workspace/user | OpenAPI document only; no workspace or identity service | No health route, workspace or user data | Add `/health` and workspace identity endpoints when product identity is defined |
| Draft management | Browser may store a local draft | No server-side drafts | Add authenticated draft endpoints only if server-side draft persistence is required |

## Available API contract

- `POST /api/assessments`: request `AssessmentSubmission`; success 201, validation error 422; response `AssessmentResponse`.
- `GET /api/assessments/{assessment_id}`: UUID path; 200, 404, or 422; response `AssessmentResponse`.
- `GET /api/assessments?skip=0&limit=20`: `skip >= 0`, `1 <= limit <= 100`; 200 or 422; response `AssessmentListResponse` with `items`, `total`, `skip`, `limit`.
- Timestamps are ISO 8601 date-time strings. Enum definitions are generated from live OpenAPI into `src/types/api.generated.ts`.

No adequacy, EU/EEA, or transfer classification is hardcoded in the frontend. The geographic package supplies geometry only.
