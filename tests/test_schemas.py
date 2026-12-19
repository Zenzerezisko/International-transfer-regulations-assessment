"""Validation tests for assessment and vendor questionnaire schemas."""

import pytest
from pydantic import ValidationError

from app.schemas.assessment import (
    AssessmentCreate,
    DocumentStatus,
    KnowledgeStatus,
    TransferMechanism,
)
from app.schemas.vendor import GDPRRole, VendorQuestionnaire


def minimal_assessment(**overrides) -> AssessmentCreate:
    payload = {
        "title": "Support service assessment",
        "organisation_name": "Example GmbH",
        "exporter_country": "Germany",
        "destination_country": "United States",
        "vendor_name": "Example Vendor",
        "vendor_role": "processor",
        "processing_purpose": "Provide customer support",
    }
    payload.update(overrides)
    return AssessmentCreate(**payload)


def test_unknown_answers_are_distinct_from_no() -> None:
    assessment = minimal_assessment()

    assert assessment.special_category_data is KnowledgeStatus.UNKNOWN
    assert assessment.vendor_can_access_plaintext is KnowledgeStatus.UNKNOWN
    assert assessment.evidence.dpa is DocumentStatus.UNKNOWN
    assert assessment.special_category_data is not KnowledgeStatus.NO


def test_assessment_accepts_transfer_and_processing_questionnaire() -> None:
    assessment = minimal_assessment(
        data_exporter_country="Germany",
        importer_country="United States",
        transfer_mechanism="standard_contractual_clauses",
        storage_locations=["United States"],
        remote_access_locations=["India"],
        adequacy_framework_coverage="unknown",
        lawful_basis="contract",
        encryption_in_transit="yes",
        vendor_questionnaire={
            "name": "Example Vendor",
            "legal_entity": "Example Vendor LLC",
            "country_of_establishment": "United States",
            "gdpr_role": "processor",
            "uses_subprocessors": "yes",
            "subprocessors": ["Cloud Provider Ltd."],
        },
    )

    assert assessment.transfer_mechanism is TransferMechanism.STANDARD_CONTRACTUAL_CLAUSES
    assert assessment.vendor_questionnaire.gdpr_role is GDPRRole.PROCESSOR
    assert assessment.vendor_questionnaire.subprocessors == ["Cloud Provider Ltd."]


def test_vendor_fields_can_be_omitted_when_unknown() -> None:
    vendor = VendorQuestionnaire()

    assert vendor.name is None
    assert vendor.gdpr_role is GDPRRole.UNKNOWN
    assert vendor.uses_subprocessors is KnowledgeStatus.UNKNOWN


@pytest.mark.parametrize("field", ["storage_locations", "security_certifications"])
def test_assessment_rejects_blank_list_entries(field: str) -> None:
    with pytest.raises(ValidationError):
        minimal_assessment(**{field: ["   "]})


def test_vendor_rejects_blank_subprocessor_name() -> None:
    with pytest.raises(ValidationError):
        VendorQuestionnaire(subprocessors=["  "])


def test_invalid_enum_value_is_rejected() -> None:
    with pytest.raises(ValidationError):
        minimal_assessment(transfer_mechanism="guaranteed_compliant")
