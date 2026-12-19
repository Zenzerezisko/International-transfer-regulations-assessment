"""Tests for the assessment intake API."""

from fastapi.testclient import TestClient

from app.main import app
from app.schemas.assessment import AssessmentCreate, KnowledgeStatus

client = TestClient(app)


def valid_assessment() -> dict:
    return {
        "title": "EU customer support data",
        "organisation_name": "Example GmbH",
        "exporter_country": "Germany",
        "destination_country": "United States",
        "processing_purpose": "Provide customer support",
        "vendor_name": "Example Vendor Inc.",
        "vendor_role": "processor",
    }


def test_create_assessment_returns_intake_receipt_not_legal_finding() -> None:
    response = client.post("/api/v1/assessments", json=valid_assessment())

    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "received"
    assert body["assessment_id"]
    assert "No GDPR compliance" in body["message"]
    assert "findings" not in body


def test_unknown_is_default_for_unprovided_safeguard_facts() -> None:
    payload = AssessmentCreate(**valid_assessment())

    assert payload.encryption_at_rest is KnowledgeStatus.UNKNOWN
    assert payload.third_country_access is KnowledgeStatus.UNKNOWN


def test_invalid_missing_required_fact_is_rejected() -> None:
    payload = valid_assessment()
    del payload["destination_country"]

    response = client.post("/api/v1/assessments", json=payload)

    assert response.status_code == 422
