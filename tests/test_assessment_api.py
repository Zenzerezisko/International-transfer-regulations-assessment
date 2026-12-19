"""Integration tests for complete assessment API routes."""

from fastapi.testclient import TestClient
from app.database.db import Base
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
import pytest
from uuid import UUID

from app.api.assessments import _assessment_store
from app.main import app

@pytest.fixture()
def client(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'assessments-test.db'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    test_sessions = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_get_db():
        session = test_sessions()
        try:
            yield session
        finally:
            session.close()

    from app.database.db import get_db
    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)
    engine.dispose()


def valid_assessment(**updates) -> dict:
    payload = {
        "title": "EU support data",
        "organisation_name": "Example GmbH",
        "organisation_country": "Germany",
        "organisation_role": "controller",
        "exporter_country": "Germany",
        "destination_country": "United States",
        "vendor_name": "Example Vendor Inc.",
        "vendor_role": "processor",
        "processing_purpose": "Provide customer support",
        "vendor_questionnaire": {
            "legal_entity": "Example Vendor LLC",
            "country_of_establishment": "United States",
            "gdpr_role": "processor",
            "service_description": "Hosted ticketing",
            "uses_subprocessors": "yes",
            "subprocessors": ["Cloud Provider Ltd."],
        },
        "transfer_context": {
            "exporter_subject_to_gdpr": "yes",
            "personal_data_made_available": "yes",
            "recipient_subject_to_gdpr_article_3": "yes",
        },
        "transfer_mechanism": "standard_contractual_clauses",
        "scc_status": "available",
        "transfer_impact_assessment_status": "available",
        "evidence": {
            "dpa": "available",
            "scc_documentation": "available",
            "vendor_privacy_policy": "available",
            "subprocessor_list": "available",
            "security_documentation": "available",
        },
        "encryption_in_transit": "yes",
        "encryption_at_rest": "yes",
        "vendor_can_access_plaintext": "yes",
        "access_controls": "Role-based access with quarterly review",
        "retention_period": "24 months",
        "data_deletion_capabilities": "Deletion on termination",
        "safeguard_facts": {
            "third_country_government_access_assessed": "yes",
            "supplementary_measures": ["Restricted support access"],
            "supplementary_measures_reviewed": "yes",
        },
    }
    payload.update(updates)
    return payload


def setup_function() -> None:
    _assessment_store.clear()


def test_post_runs_full_analysis_and_returns_structured_result(client) -> None:
    response = client.post("/api/assessments", json=valid_assessment())

    assert response.status_code == 201
    body = response.json()
    assert body["assessment_id"]
    assert body["vendor_details"]["legal_entity"] == "Example Vendor LLC"
    assert body["transfer_status"] == "transfer_indicated"
    assert body["transfer_analysis"]["status"] == "transfer_indicated"
    assert body["legal_findings"]
    assert set(body["risk_categories"]) == {
        "inherent", "residual", "legal_uncertainty", "assessment_uncertainty"
    }
    assert "score" in body["inherent_risk"]
    assert "score" in body["residual_risk"]
    assert body["safeguards"]["status"]
    assert body["missing_evidence"]
    assert body["recommendations"]
    assert body["legal_references"]
    assert body["human_review_indicators"]


def test_get_returns_completed_assessment_by_id(client) -> None:
    created = client.post("/api/assessments", json=valid_assessment()).json()

    response = client.get(f"/api/assessments/{created['assessment_id']}")

    assert response.status_code == 200
    assert response.json()["assessment_id"] == created["assessment_id"]
    assert response.json()["vendor_details"]["name"] == "Example Vendor Inc."
    assert response.json()["questionnaire"]["transfer_context"]["exporter_subject_to_gdpr"] == "yes"


def test_get_unknown_assessment_returns_404(client) -> None:
    response = client.get("/api/assessments/00000000-0000-0000-0000-000000000001")

    assert response.status_code == 404


def test_invalid_questionnaire_is_rejected_before_analysis(client) -> None:
    payload = valid_assessment()
    del payload["destination_country"]

    response = client.post("/api/assessments", json=payload)

    assert response.status_code == 422


def test_missing_transfer_facts_remain_indeterminate_in_result(client) -> None:
    payload = valid_assessment()
    payload.pop("transfer_context")

    response = client.post("/api/assessments", json=payload)

    assert response.status_code == 201
    assert response.json()["transfer_analysis"]["status"] == "indeterminate"


def test_legacy_versioned_post_route_remains_available(client) -> None:
    response = client.post("/api/v1/assessments", json=valid_assessment())

    assert response.status_code == 201
    assert response.json()["assessment_id"]


def test_list_assessments_is_paginated_and_display_ready(client) -> None:
    first = client.post("/api/assessments", json=valid_assessment()).json()
    client.post("/api/assessments", json=valid_assessment(title="Second"))

    page = client.get("/api/assessments?skip=1&limit=1")

    assert page.status_code == 200
    assert page.json()["total"] == 2
    assert page.json()["skip"] == 1
    assert page.json()["limit"] == 1
    assert len(page.json()["items"]) == 1
    assert page.json()["items"][0]["assessment_id"] == first["assessment_id"]
    assert "risk_categories" in page.json()["items"][0]


def test_database_relationships_and_questionnaire_snapshot_are_persisted(client, tmp_path) -> None:
    created = client.post("/api/assessments", json=valid_assessment()).json()

    from app.database.models import AssessmentRecord
    from app.database.db import get_db
    session = next(app.dependency_overrides[get_db]())
    try:
        stored = session.get(AssessmentRecord, UUID(created["assessment_id"]))
        assert stored is not None
        assert stored.organisation.name == "Example GmbH"
        assert stored.vendor.name == "Example Vendor Inc."
        assert stored.vendor.subprocessors_json == ["Cloud Provider Ltd."]
        assert stored.questionnaire_json["processing_purpose"] == "Provide customer support"
        assert stored.knowledge_base_versions_json
    finally:
        session.close()


def test_unknown_optional_information_survives_round_trip(client) -> None:
    payload = valid_assessment()
    payload["vendor_questionnaire"]["country_of_establishment"] = None
    payload["encryption_key_ownership"] = None
    created = client.post("/api/assessments", json=payload).json()

    saved = client.get(f"/api/assessments/{created['assessment_id']}").json()

    # The display model falls back to the separately supplied importer country.
    assert saved["vendor_details"]["country_of_establishment"] == "United States"
    assert saved["transfer_analysis"]["destination_country"] == "United States"
    assert saved["questionnaire"]["vendor_questionnaire"]["country_of_establishment"] is None
    assert saved["questionnaire"]["encryption_key_ownership"] is None


def test_database_write_failure_returns_server_error(client, monkeypatch) -> None:
    from sqlalchemy.exc import SQLAlchemyError
    import app.api.assessments as assessments_api

    def fail_write(*args, **kwargs):
        raise SQLAlchemyError("simulated database failure")

    monkeypatch.setattr(assessments_api, "store_assessment", fail_write)
    response = client.post("/api/assessments", json=valid_assessment())

    assert response.status_code == 500
    assert response.json()["detail"] == "Assessment could not be saved."


def test_frontend_development_origin_is_allowed_by_cors(client) -> None:
    response = client.options(
        "/api/assessments",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
