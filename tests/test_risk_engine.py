"""Tests for configurable, separated risk scoring."""

import json
from pathlib import Path

import pytest

from app.schemas.assessment import AssessmentCreate
from app.services.risk_engine import (
    DataSensitivity,
    DataVolume,
    GovernmentAccessRisk,
    RiskCategory,
    RiskContext,
    assess_risk,
)
from app.services.safeguards_analyzer import SafeguardFacts
from app.services.transfer_analyzer import TransferContext, analyze_transfer


def assessment(**updates) -> AssessmentCreate:
    data = {
        "title": "Vendor risk assessment",
        "organisation_name": "Example GmbH",
        "organisation_country": "Germany",
        "organisation_role": "controller",
        "exporter_country": "Germany",
        "destination_country": "United States",
        "vendor_name": "Example Vendor Inc.",
        "vendor_role": "processor",
        "processing_purpose": "Provide customer support",
    }
    data.update(updates)
    return AssessmentCreate(**data)


def indicated_transfer(data: AssessmentCreate):
    return analyze_transfer(
        data,
        TransferContext(
            exporter_subject_to_gdpr="yes",
            personal_data_made_available="yes",
            recipient_subject_to_gdpr_article_3="yes",
        ),
    )


def test_unknown_facts_are_separated_from_inherent_and_residual_risk() -> None:
    result = assess_risk(assessment())

    assert result.inherent_risk.score == 0
    assert result.residual_risk.score == 0
    assert result.assessment_uncertainty.score > 0
    assert result.inherent_risk.category is RiskCategory.LOW


def test_special_category_data_increases_inherent_risk() -> None:
    ordinary = assess_risk(
        assessment(special_category_data="no"),
        RiskContext(data_sensitivity=DataSensitivity.LOW, data_volume=DataVolume.LOW),
    )
    special = assess_risk(
        assessment(special_category_data="yes"),
        RiskContext(data_sensitivity=DataSensitivity.LOW, data_volume=DataVolume.LOW),
    )

    assert special.inherent_risk.score > ordinary.inherent_risk.score
    assert any("special-category" in factor.explanation for factor in special.inherent_risk.factors)


def test_data_volume_and_minimisation_opportunity_are_scored() -> None:
    result = assess_risk(
        assessment(),
        RiskContext(
            data_sensitivity=DataSensitivity.MODERATE,
            data_volume=DataVolume.VERY_HIGH,
            data_minimisation_opportunity="yes",
        ),
    )

    assert result.inherent_risk.score == 30
    assert {factor.factor_id for factor in result.inherent_risk.factors} >= {
        "data_sensitivity", "data_volume", "data_minimisation_opportunity"
    }
    assert any("Reduce the data categories" in recommendation for recommendation in result.recommendations)


def test_subprocessor_count_increases_inherent_complexity() -> None:
    no_subprocessors = assess_risk(assessment(vendor_questionnaire={"uses_subprocessors": "no"}))
    many_subprocessors = assess_risk(
        assessment(subprocessors=[f"Subprocessor {index}" for index in range(1, 7)])
    )

    assert many_subprocessors.inherent_risk.score > no_subprocessors.inherent_risk.score
    assert any(factor.factor_id == "subprocessor_complexity" and factor.points == 10 for factor in many_subprocessors.inherent_risk.factors)


def test_known_destination_is_reported_but_country_alone_adds_no_points() -> None:
    us = assessment(destination_country="United States")
    japan = assessment(destination_country="Japan")
    us_result = assess_risk(us, transfer_assessment=indicated_transfer(us))
    japan_result = assess_risk(japan, transfer_assessment=indicated_transfer(japan))

    assert us_result.destination_context.countries_or_locations == ["United States"]
    assert us_result.destination_context.direct_country_points == 0
    assert us_result.inherent_risk.score == japan_result.inherent_risk.score
    assert "not a GDPR violation" in us_result.destination_context.explanation


def test_mechanism_uncertainty_is_separate_from_technical_security_risk() -> None:
    unresolved = assessment(transfer_mechanism="none_identified")
    documented = assessment(
        transfer_mechanism="standard_contractual_clauses",
        scc_status="available",
        transfer_impact_assessment_status="available",
        evidence={"dpa": "available", "vendor_privacy_policy": "available", "subprocessor_list": "available"},
    )
    unresolved_result = assess_risk(unresolved, transfer_assessment=indicated_transfer(unresolved))
    documented_result = assess_risk(documented, transfer_assessment=indicated_transfer(documented))

    assert unresolved_result.legal_uncertainty.score > documented_result.legal_uncertainty.score
    assert unresolved_result.residual_risk.score == documented_result.residual_risk.score


def test_encryption_changes_residual_risk_not_legal_uncertainty() -> None:
    exposed = assessment(transfer_mechanism="none_identified")
    encrypted = assessment(
        transfer_mechanism="none_identified",
        encryption_in_transit="yes",
        encryption_at_rest="yes",
        pseudonymisation="yes",
    )
    exposed_result = assess_risk(exposed, transfer_assessment=indicated_transfer(exposed))
    encrypted_result = assess_risk(encrypted, transfer_assessment=indicated_transfer(encrypted))

    assert encrypted_result.residual_risk.score < exposed_result.residual_risk.score
    assert encrypted_result.legal_uncertainty.score == exposed_result.legal_uncertainty.score


def test_plaintext_and_government_access_exposure_raise_residual_risk() -> None:
    baseline = assess_risk(assessment())
    exposed = assess_risk(
        assessment(vendor_can_access_plaintext="yes"),
        RiskContext(government_access_risk=GovernmentAccessRisk.HIGH),
    )

    assert exposed.residual_risk.score > baseline.residual_risk.score
    assert any(factor.factor_id == "government_access_risk" and factor.points > 0 for factor in exposed.residual_risk.factors)


def test_missing_documents_increase_legal_uncertainty_not_confirmed_violation() -> None:
    data = assessment()
    result = assess_risk(data, transfer_assessment=indicated_transfer(data))

    assert result.legal_uncertainty.score > 0
    assert result.assessment_limitations
    assert "violation" in " ".join(result.assessment_limitations)


def test_retention_profile_affects_residual_risk_and_unknown_is_uncertainty() -> None:
    defined = assess_risk(assessment(retention_period="24 months"), RiskContext(retention_profile="justified"))
    indefinite = assess_risk(assessment(retention_period="until further notice"), RiskContext(retention_profile="indefinite_or_unbounded"))

    assert indefinite.residual_risk.score > defined.residual_risk.score
    unknown = assess_risk(assessment())
    assert unknown.residual_risk.score == 0
    assert unknown.assessment_uncertainty.score > 0


@pytest.mark.parametrize(
    ("points", "expected"),
    [(0, RiskCategory.LOW), (25, RiskCategory.MEDIUM), (45, RiskCategory.HIGH), (75, RiskCategory.CRITICAL)],
)
def test_score_bands_are_configurable(tmp_path: Path, points: int, expected: RiskCategory) -> None:
    source = Path("app/knowledge_base/risk_factors.json")
    config = json.loads(source.read_text(encoding="utf-8"))
    config["inherent"]["data_volume"]["low"] = points
    destination = tmp_path / "risk_factors.json"
    destination.write_text(json.dumps(config), encoding="utf-8")

    result = assess_risk(
        assessment(vendor_questionnaire={"uses_subprocessors": "no"}),
        RiskContext(
            data_sensitivity=DataSensitivity.LOW,
            data_volume=DataVolume.LOW,
            data_minimisation_opportunity="no",
        ),
        risk_factors_path=destination,
    )

    assert result.inherent_risk.category is expected


def test_exporter_key_control_only_reduces_score_when_plaintext_is_not_required() -> None:
    no_plaintext = assess_risk(
        assessment(encryption_at_rest="yes"),
        context=RiskContext(data_sensitivity=DataSensitivity.SENSITIVE),
        safeguard_facts=SafeguardFacts(
            exporter_controls_encryption_keys="yes",
            processing_requires_plaintext="no",
        ),
    )
    plaintext_required = assess_risk(
        assessment(encryption_at_rest="yes"),
        context=RiskContext(data_sensitivity=DataSensitivity.SENSITIVE),
        safeguard_facts=SafeguardFacts(
            exporter_controls_encryption_keys="yes",
            processing_requires_plaintext="yes",
        ),
    )

    assert no_plaintext.residual_risk.score < plaintext_required.residual_risk.score
