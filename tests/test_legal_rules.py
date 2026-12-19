"""Tests for the structured and evidence-aware GDPR rules engine."""

from app.schemas.assessment import AssessmentCreate, DocumentStatus
from app.schemas.vendor import KnowledgeStatus
from app.services.legal_rules import (
    FindingStatus,
    LegalFacts,
    evaluate_legal_rules,
)
from app.services.transfer_analyzer import TransferContext, analyze_transfer


def assessment(**updates) -> AssessmentCreate:
    data = {
        "title": "Vendor assessment",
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


def transfer_for(data: AssessmentCreate, mechanism: str = "standard_contractual_clauses"):
    if mechanism != data.transfer_mechanism.value:
        values = data.model_dump()
        values["transfer_mechanism"] = mechanism
        data = AssessmentCreate(**values)
    return analyze_transfer(
        data,
        TransferContext(
            exporter_subject_to_gdpr="yes",
            personal_data_made_available="yes",
            recipient_subject_to_gdpr_article_3="yes",
        ),
    )


def by_id(result, rule_id: str):
    return next(finding for finding in result.findings if finding.rule_id == rule_id)


def test_result_includes_each_supported_rule_and_source_version() -> None:
    result = evaluate_legal_rules(assessment())

    assert {finding.rule_id for finding in result.findings} == {
        "article_5", "article_6", "article_9", "article_28", "article_32", "article_35",
        "article_44", "article_45", "article_46", "article_47", "article_48", "article_49",
    }
    assert all(finding.source_url.startswith("https://") for finding in result.findings)
    assert all(finding.rule_version == result.rules_version for finding in result.findings)


def test_article_5_flags_secondary_purpose_for_review_without_concluding_violation() -> None:
    result = evaluate_legal_rules(assessment(model_training="yes"))
    finding = by_id(result, "article_5")

    assert finding.status is FindingStatus.POTENTIAL_RISK
    assert any("secondary use" in fact for fact in finding.triggering_facts)
    assert "does not establish incompatibility" in finding.reasoning


def test_article_6_missing_basis_is_unknown_not_confirmed_issue() -> None:
    finding = by_id(evaluate_legal_rules(assessment()), "article_6")

    assert finding.status is FindingStatus.UNKNOWN
    assert "not proof" in finding.reasoning
    assert finding.missing_evidence


def test_article_9_special_category_without_known_exception_is_unknown() -> None:
    finding = by_id(
        evaluate_legal_rules(assessment(special_category_data="yes")), "article_9"
    )

    assert finding.status is FindingStatus.UNKNOWN
    assert any("Article 9(2)" in item for item in finding.missing_evidence)


def test_article_9_explicitly_absent_condition_is_reported_issue() -> None:
    finding = by_id(
        evaluate_legal_rules(
            assessment(special_category_data="yes"),
            LegalFacts(article_9_exception_applies="no"),
        ),
        "article_9",
    )

    assert finding.status is FindingStatus.CONFIRMED_ISSUE
    assert "supplied legal-facts answer" in finding.reasoning


def test_article_28_missing_dpa_is_potential_evidence_risk_not_confirmed_violation() -> None:
    finding = by_id(
        evaluate_legal_rules(
            assessment(evidence={"dpa": DocumentStatus.NOT_AVAILABLE.value})
        ),
        "article_28",
    )

    assert finding.status is FindingStatus.POTENTIAL_RISK
    assert "not proof" in finding.reasoning


def test_article_28_reported_absence_of_contract_is_confirmed_reported_issue() -> None:
    finding = by_id(
        evaluate_legal_rules(
            assessment(),
            LegalFacts(article_28_contract_or_legal_act_in_place="no"),
        ),
        "article_28",
    )

    assert finding.status is FindingStatus.CONFIRMED_ISSUE


def test_article_32_individual_missing_encryption_is_not_automatically_violation() -> None:
    finding = by_id(
        evaluate_legal_rules(assessment(encryption_at_rest="no")), "article_32"
    )

    assert finding.status is FindingStatus.POTENTIAL_RISK
    assert "does not make each individual measure universally mandatory" in finding.reasoning


def test_article_32_explicitly_reported_inadequate_measures_is_confirmed_issue() -> None:
    finding = by_id(
        evaluate_legal_rules(
            assessment(), LegalFacts(article_32_appropriate_measures_in_place="no")
        ),
        "article_32",
    )

    assert finding.status is FindingStatus.CONFIRMED_ISSUE


def test_article_35_required_but_not_completed_is_confirmed_reported_issue() -> None:
    finding = by_id(
        evaluate_legal_rules(
            assessment(),
            LegalFacts(article_35_dpia_required="yes", article_35_dpia_completed="no"),
        ),
        "article_35",
    )

    assert finding.status is FindingStatus.CONFIRMED_ISSUE


def test_article_44_flags_unidentified_route_only_as_potential_risk() -> None:
    data = assessment(transfer_mechanism="none_identified")
    finding = by_id(evaluate_legal_rules(data, transfer_assessment=transfer_for(data, "none_identified")), "article_44")

    assert finding.status is FindingStatus.POTENTIAL_RISK
    assert "do not prove" in finding.reasoning


def test_article_45_requires_verification_of_scope_limited_coverage() -> None:
    data = assessment(adequacy_framework_coverage="unknown")
    finding = by_id(evaluate_legal_rules(data, transfer_assessment=transfer_for(data)), "article_45")

    assert finding.status is FindingStatus.POTENTIAL_RISK
    assert "Verify the decision is current" in finding.reasoning


def test_article_46_sccs_are_not_assumed_valid_from_selection() -> None:
    data = assessment(transfer_mechanism="standard_contractual_clauses", scc_status="available")
    finding = by_id(evaluate_legal_rules(data, transfer_assessment=transfer_for(data)), "article_46")

    assert finding.status is FindingStatus.POTENTIAL_RISK
    assert "need verification" in finding.reasoning


def test_article_47_bcr_route_requires_approval_and_scope_review() -> None:
    data = assessment(transfer_mechanism="binding_corporate_rules")
    finding = by_id(evaluate_legal_rules(data, transfer_assessment=transfer_for(data, "binding_corporate_rules")), "article_47")

    assert finding.status is FindingStatus.POTENTIAL_RISK
    assert "approval" in finding.reasoning


def test_article_48_reports_unknown_when_public_authority_facts_missing() -> None:
    data = assessment()
    finding = by_id(evaluate_legal_rules(data, transfer_assessment=transfer_for(data)), "article_48")

    assert finding.status is FindingStatus.UNKNOWN
    assert any("international agreement" in item for item in finding.missing_evidence)


def test_article_49_derogation_requires_specific_fact_pattern_review() -> None:
    data = assessment(transfer_mechanism="derogation")
    finding = by_id(evaluate_legal_rules(data, transfer_assessment=transfer_for(data, "derogation")), "article_49")

    assert finding.status is FindingStatus.POTENTIAL_RISK
    assert "specific and limited" in finding.reasoning


def test_indeterminate_transfer_screening_does_not_create_confirmed_chapter_v_issue() -> None:
    data = assessment()
    transfer = analyze_transfer(data)
    result = evaluate_legal_rules(data, transfer_assessment=transfer)

    assert by_id(result, "article_44").status is FindingStatus.UNKNOWN
