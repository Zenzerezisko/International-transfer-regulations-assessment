"""Tests for deterministic Chapter V transfer screening."""

from app.schemas.assessment import AssessmentCreate
from app.schemas.vendor import KnowledgeStatus
from app.services.transfer_analyzer import (
    AdequacyStatus,
    TransferContext,
    TransferStatus,
    analyze_transfer,
)


def assessment(**updates) -> AssessmentCreate:
    data = {
        "title": "Vendor transfer assessment",
        "organisation_name": "Example GmbH",
        "organisation_country": "Germany",
        "organisation_role": "controller",
        "exporter_country": "Germany",
        "destination_country": "United States",
        "vendor_name": "Example Vendor Inc.",
        "vendor_role": "processor",
        "processing_purpose": "Host customer support records",
        "adequacy_framework_coverage": "yes",
    }
    data.update(updates)
    return AssessmentCreate(**data)


def qualifying_context(**updates) -> TransferContext:
    data = {
        "exporter_subject_to_gdpr": "yes",
        "personal_data_made_available": "yes",
        "recipient_subject_to_gdpr_article_3": "yes",
    }
    data.update(updates)
    return TransferContext(**data)


def test_non_eu_vendor_alone_does_not_establish_a_transfer() -> None:
    result = analyze_transfer(assessment(), TransferContext())

    assert result.status is TransferStatus.INDETERMINATE
    assert any("made available" in item for item in result.missing_information)


def test_three_cumulative_criteria_indicate_transfer_even_if_importer_subject_to_gdpr() -> None:
    result = analyze_transfer(assessment(), qualifying_context())

    assert result.status is TransferStatus.TRANSFER_INDICATED
    assert result.recipient_subject_to_gdpr_article_3 is KnowledgeStatus.YES
    assert any("does not by itself remove Chapter V" in item for item in result.reasoning)
    assert result.possible_article_46_mechanisms
    assert {"GDPR Article 44", "GDPR Article 45", "GDPR Article 46"}.issubset(
        {reference.provision for reference in result.relevant_legal_provisions}
    )


def test_no_disclosure_means_no_chapter_v_transfer_on_this_route() -> None:
    result = analyze_transfer(
        assessment(), qualifying_context(personal_data_made_available="no")
    )

    assert result.status is TransferStatus.NO_TRANSFER_INDICATED
    assert result.possible_article_46_mechanisms == []


def test_eea_destination_is_not_a_third_country_for_chapter_v() -> None:
    result = analyze_transfer(
        assessment(destination_country="Norway"), qualifying_context()
    )

    assert result.status is TransferStatus.NO_TRANSFER_INDICATED


def test_article_3_status_does_not_replace_missing_transfer_facts() -> None:
    result = analyze_transfer(
        assessment(),
        TransferContext(recipient_subject_to_gdpr_article_3="yes"),
    )

    assert result.status is TransferStatus.INDETERMINATE
    assert "Whether personal data is disclosed or otherwise made available to a separate recipient is unknown." in result.missing_information


def test_countrywide_adequacy_is_read_from_knowledge_base() -> None:
    result = analyze_transfer(assessment(destination_country="Brazil"), qualifying_context())

    assert result.adequacy_coverage is AdequacyStatus.COUNTRYWIDE_DECISION_IDENTIFIED
    assert result.adequacy_scope == "countrywide"
    assert result.rules_version == "2026-12-17"


def test_conditional_us_adequacy_requires_reported_coverage() -> None:
    result = analyze_transfer(assessment(), qualifying_context())

    assert result.adequacy_coverage is AdequacyStatus.CONDITIONAL_SCOPE_REPORTED_COVERED
    assert any("verify the recipient's eligibility" in item for item in result.reasoning)


def test_unknown_us_coverage_is_not_assumed() -> None:
    result = analyze_transfer(
        assessment(adequacy_framework_coverage="unknown"), qualifying_context()
    )

    assert result.adequacy_coverage is AdequacyStatus.CONDITIONAL_SCOPE_REQUIRES_VERIFICATION


def test_subprocessors_are_reported_as_onward_recipients_without_invented_locations() -> None:
    result = analyze_transfer(
        assessment(subprocessors=["Cloud Services Ltd."]), qualifying_context()
    )

    assert len(result.onward_transfers) == 1
    assert result.onward_transfers[0].recipient == "Cloud Services Ltd."
    assert result.onward_transfers[0].location_status == "unknown"
    assert result.onward_transfers[0].locations == []
    assert result.human_review_issues


def test_vendor_questionnaire_location_and_role_override_legacy_vendor_fields() -> None:
    result = analyze_transfer(
        assessment(
            destination_country="Germany",
            vendor_questionnaire={
                "country_of_establishment": "Japan",
                "gdpr_role": "joint_controller",
            },
        ),
        qualifying_context(),
    )

    assert result.destination_country == "Japan"
    assert result.importer_role.value == "joint_controller"
    assert result.adequacy_coverage is AdequacyStatus.COUNTRYWIDE_DECISION_IDENTIFIED
