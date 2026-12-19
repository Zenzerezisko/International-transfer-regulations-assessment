# Cross-Border Data Transfer Assessment Tool

Decision-support software for documenting GDPR, international transfer, vendor safeguards, and risk-screening facts. It is not legal advice or an automated compliance certification system.

## Assessment API

- `app/api/assessments.py` validates requests, runs the assessment service, persists results, and handles HTTP errors.
- `app/database/db.py` configures the SQLAlchemy engine and session dependency; `app/database/models.py` stores assessment, organisation, and vendor records; `app/database/repository.py` maps persisted records to API responses.
- `app/services/assessment_service.py` orchestrates transfer analysis, GDPR rule screening, safeguards analysis, risk scoring, and recommendations.
- `app/schemas/assessment_result.py` defines the structured API result.
- `app/main.py` configures the FastAPI application. Root `main.py` supports `uvicorn main:app`.

### Endpoints

- `POST /api/assessments` validates the questionnaire and runs all assessment modules. Optional `transfer_context`, `legal_facts`, `safeguard_facts`, and `risk_context` fields provide facts not captured in the base questionnaire. Unknowns default to unknown and remain visible in the analysis.
- `GET /api/assessments/{assessment_id}` returns the saved questionnaire and complete analysis result.
- `GET /api/assessments?skip=0&limit=20` lists assessments newest first, with a total count. `limit` is capped at 100.
- The previous `/api/v1/assessments` POST path remains as a compatibility alias.

Results are persisted in a local SQLite database by default and survive service restarts. Set `DATABASE_URL` to use PostgreSQL, for example `postgresql+psycopg://user:password@localhost:5432/assessments`. SQLAlchemy creates missing tables on first database use; production schema changes should be managed with migrations.

### Run

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn main:app --reload
```

Open `http://127.0.0.1:8000/docs` to try the endpoints. Run tests with `pytest`.

For temporary local data storage, set `DATABASE_URL=sqlite:///./assessments.db` (the default).

## Website frontend

The React + TypeScript frontend lives in `frontend/`. It uses the assessment API as the source of truth. The world atlas uses bundled geographic geometry; legal country classifications are not hardcoded and remain unavailable until the backend exposes them. `BACKEND_GAPS.md` records additional data needed for richer map and vendor intelligence.

```powershell
# Terminal 1: backend API
uvicorn app.main:app --reload --port 8000

# Terminal 2: frontend
cd frontend
npm install
npm run gen:api
npm run dev
```

Open `http://127.0.0.1:5173`. Configure the frontend API URL with `VITE_API_BASE_URL` (see `frontend/.env.example`). Backend database and allowed frontend origins are shown in the root `.env.example`; override origins with a comma-separated explicit allowlist. No wildcard origins or credentials are enabled.

Frontend verification commands from `frontend/`:

```powershell
npm run typecheck
npm test
npm run build
npx playwright install chromium   # one-time browser installation
npm run e2e
```

Playwright starts FastAPI with an isolated `frontend-e2e.db` SQLite file. The report UI is displayed directly on the website; no PDF generation is implemented.

### Example request

```json
{
  "title": "EU customer support data",
  "organisation_name": "Example GmbH",
  "organisation_country": "Germany",
  "organisation_role": "controller",
  "exporter_country": "Germany",
  "destination_country": "United States",
  "processing_purpose": "Provide customer support",
  "vendor_name": "Example Vendor Inc.",
  "vendor_role": "processor",
  "vendor_questionnaire": {
    "legal_entity": "Example Vendor LLC",
    "country_of_establishment": "United States",
    "gdpr_role": "processor",
    "service_description": "Hosted customer support platform",
    "uses_subprocessors": "yes",
    "subprocessors": ["Example Cloud Ltd."]
  },
  "transfer_mechanism": "standard_contractual_clauses",
  "scc_status": "available",
  "transfer_impact_assessment_status": "available",
  "evidence": {
    "dpa": "available",
    "scc_documentation": "available",
    "vendor_privacy_policy": "available",
    "subprocessor_list": "available",
    "security_documentation": "available"
  },
  "encryption_in_transit": "yes",
  "encryption_at_rest": "yes",
  "vendor_can_access_plaintext": "yes",
  "access_controls": "Role-based access with quarterly review",
  "retention_period": "24 months",
  "data_deletion_capabilities": "Deletion on termination",
  "transfer_context": {
    "exporter_subject_to_gdpr": "yes",
    "personal_data_made_available": "yes",
    "recipient_subject_to_gdpr_article_3": "yes"
  },
  "safeguard_facts": {
    "third_country_government_access_assessed": "yes",
    "supplementary_measures": ["Restricted support access"],
    "supplementary_measures_reviewed": "yes"
  }
}
```

### Example response excerpt

```json
{
  "assessment_id": "a47dc18b-ed4d-45da-a2ba-70ceb14a0366",
  "created_at": "2026-12-18T10:00:00Z",
  "status": "completed",
  "vendor_details": {
    "name": "Example Vendor Inc.",
    "legal_entity": "Example Vendor LLC",
    "country_of_establishment": "United States",
    "gdpr_role": "processor",
    "service_description": "Hosted customer support platform",
    "uses_subprocessors": "yes",
    "subprocessors": ["Example Cloud Ltd."]
  },
  "transfer_status": "transfer_indicated",
  "transfer_analysis": {"status": "transfer_indicated"},
  "risk_categories": {
    "inherent": "low",
    "residual": "low",
    "legal_uncertainty": "medium",
    "assessment_uncertainty": "low"
  },
  "inherent_risk": {"score": 7, "category": "low"},
  "residual_risk": {"score": 12, "category": "low"},
  "missing_evidence": [
    "Evidence of purpose-specific data minimisation and accuracy controls.",
    "Privacy information and accountability records."
  ],
  "recommendations": [
    {"action": "Document purpose compatibility and minimise the processing", "priority": "low"}
  ],
  "human_review_indicators": [
    {"category": "transfer", "issue": "Map each subprocessor to its legal entity, processing role, locations, remote access, and onward transfer mechanism."}
  ]
}
```

The actual response includes the submitted questionnaire, full legal findings, risk factor explanations, safeguard assessment, recommendations, references, missing evidence, and human-review indicators. Submit the returned ID to `GET /api/assessments/{assessment_id}` to retrieve that complete result later.

## Dependencies and persistence

Python 3.10+, FastAPI, Pydantic 2, SQLAlchemy 2, Uvicorn, pytest, and HTTPX are used. The psycopg 3 driver is installed for PostgreSQL configuration; SQLite needs no separate driver.
