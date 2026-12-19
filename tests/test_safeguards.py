"""Tests for safeguards analysis, including encryption/plaintext distinctions."""

from app.schemas.assessment import AssessmentCreate
from app.services.safeguards_analyzer import (
    SafeguardFacts,
    SafeguardStatus,
    assess_safeguards,
)


def assessment(**updates) -> AssessmentCreate:
    payload = {
        "title": "Vendor safeguard assessment",
        "organisation_name": "Example GmbH",
        "organisation_country": "Germany",
        "organisation_role": "controller",
        "exporter_country": "Germany",
        "destination_country": "United States",
        "vendor_name": "Example Vendor Inc.",
        "vendor_role": "processor",
        "processing_purpose": "Provide customer support",
    }
    payload.update(updates)
    return AssessmentCreate(**payload)


def test_missing_safeguard_information_is_not_a_compliance_finding() -> None:
    result = assess_safeguards(assessment())

    assert result.status is SafeguardStatus.INSUFFICIENT_INFORMATION
    assert result.residual_risks
    assert any("not certify" in item for item in result.limitations)


def test_transit_encryption_does_not_resolve_vendor_plaintext_access() -> None:
    result = assess_safeguards(
        assessment(encryption_in_transit="yes", vendor_can_access_plaintext="yes")
    )

    assert result.status is SafeguardStatus.ELEVATED_RESIDUAL_RISK
    assert any("after it reaches" in risk for risk in result.residual_risks)


def test_at_rest_encryption_does_not_prove_vendor_cannot_access_data() -> None:
    result = assess_safeguards(
        assessment(encryption_at_rest="yes", vendor_can_access_plaintext="yes")
    )

    assert any("does not prevent vendor access" in risk for risk in result.residual_risks)


def test_exporter_controlled_keys_help_when_plaintext_is_not_required() -> None:
    result = assess_safeguards(
        assessment(encryption_at_rest="yes"),
        SafeguardFacts(
            exporter_controls_encryption_keys="yes",
            processing_requires_plaintext="no",
        ),
    )

    assert any("does not need plaintext" in item for item in result.risks_addressed)
    assert not any("processing reportedly requires plaintext" in item for item in result.residual_risks)


def test_exporter_controlled_keys_conflict_with_plaintext_required_service() -> None:
    result = assess_safeguards(
        assessment(encryption_at_rest="yes"),
        SafeguardFacts(
            exporter_controls_encryption_keys="yes",
            processing_requires_plaintext="yes",
        ),
    )

    assert any("requires plaintext" in risk for risk in result.residual_risks)
    assert result.status is SafeguardStatus.ELEVATED_RESIDUAL_RISK


def test_key_ownership_is_not_inferred_from_at_rest_encryption() -> None:
    result = assess_safeguards(assessment(encryption_at_rest="yes"))

    assert any("key ownership and access are unknown" in risk.casefold() for risk in result.residual_risks)


def test_vendor_key_control_does_not_remove_decryption_risk() -> None:
    result = assess_safeguards(
        assessment(
            encryption_at_rest="yes",
            encryption_key_ownership="vendor-controlled key management service",
        )
    )

    assert any("controls encryption keys" in risk for risk in result.residual_risks)


def test_unvalidated_anonymisation_claim_is_not_treated_as_anonymous_data() -> None:
    result = assess_safeguards(
        assessment(), SafeguardFacts(anonymisation_claimed="yes")
    )

    assert any("not independently validated" in risk for risk in result.residual_risks)
    assert any("GDPR on that claim alone" in risk for risk in result.residual_risks)


def test_pseudonymisation_is_a_risk_reduction_not_anonymisation() -> None:
    result = assess_safeguards(assessment(pseudonymisation="yes"))

    assert any("Pseudonymisation is reported" in risk for risk in result.risks_addressed)
    assert any("remains personal data" in risk for risk in result.residual_risks)


def test_access_controls_are_reported_but_not_verified() -> None:
    result = assess_safeguards(assessment(access_controls="Role-based access with quarterly review"))

    assert any("Described access controls may" in risk for risk in result.risks_addressed)
    assert any("not tested" in risk for risk in result.risks_addressed)


def test_retention_and_deletion_claims_need_enforcement_evidence() -> None:
    result = assess_safeguards(
        assessment(retention_period="24 months", data_deletion_capabilities="Deletion on termination")
    )

    assert any("retention period is reported" in risk for risk in result.risks_addressed)
    assert any("does not establish that deletion is triggered" in risk for risk in result.residual_risks)


def test_subprocessor_access_requires_mapping_and_review() -> None:
    result = assess_safeguards(
        assessment(
            vendor_questionnaire={
                "uses_subprocessors": "yes",
                "subprocessors": ["Cloud Provider Ltd."],
            }
        ),
        SafeguardFacts(subprocessor_can_access_plaintext="yes"),
    )

    assert any("Subprocessor access" in risk for risk in result.residual_risks)
    assert any("subprocessor is reported able to access plaintext" in risk for risk in result.residual_risks)


def test_unassessed_government_access_triggers_supplementary_measure_review() -> None:
    result = assess_safeguards(assessment(encryption_in_transit="yes", encryption_at_rest="yes"))

    assert any("government-access risks" in risk for risk in result.residual_risks)
    assert any("transfer-specific assessment" in recommendation for recommendation in result.recommendations)


def test_supplementary_measure_description_is_not_assumed_effective() -> None:
    result = assess_safeguards(
        assessment(),
        SafeguardFacts(supplementary_measures=["Dedicated support access approval"]),
    )

    assert any("Supplementary measures are reported" in risk for risk in result.risks_addressed)
    assert any("not been confirmed as effective" in risk for risk in result.residual_risks)


def test_no_encryption_at_rest_is_risk_not_automatic_legal_conclusion() -> None:
    result = assess_safeguards(assessment(encryption_at_rest="no"))

    assert result.status is SafeguardStatus.ELEVATED_RESIDUAL_RISK
    assert any("Assess whether encryption at rest is appropriate" in item for item in result.recommendations)
    assert all(reference.source_url.startswith("https://") for reference in result.legal_references)
