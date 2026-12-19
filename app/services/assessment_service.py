"""Orchestrate assessment modules independently of HTTP concerns."""

from typing import List, Optional

from app.schemas.assessment import AssessmentCreate
from app.schemas.assessment_result import (
    ApiLegalReference,
    AssessmentAnalysis,
    HumanReviewIndicator,
    VendorDetails,
)
from app.schemas.vendor import GDPRRole, KnowledgeStatus
from app.services.legal_rules import LegalFacts, evaluate_legal_rules
from app.services.recommendation_engine import generate_recommendations
from app.services.risk_engine import RiskCategory, RiskContext, assess_risk
from app.services.safeguards_analyzer import SafeguardFacts, assess_safeguards
from app.services.transfer_analyzer import TransferContext, analyze_transfer


class AssessmentService:
    """Run transfer, legal, safeguard, risk, and recommendation modules."""

    def analyze(
        self,
        assessment: AssessmentCreate,
        transfer_context: Optional[TransferContext] = None,
        legal_facts: Optional[LegalFacts] = None,
        safeguard_facts: Optional[SafeguardFacts] = None,
        risk_context: Optional[RiskContext] = None,
    ) -> AssessmentAnalysis:
        """Return the complete result payload for the supplied questionnaire."""

        transfer_result = analyze_transfer(assessment, transfer_context)
        legal_result = evaluate_legal_rules(assessment, legal_facts, transfer_result)
        safeguards_result = assess_safeguards(assessment, safeguard_facts)
        risk_result = assess_risk(
            assessment,
            context=risk_context,
            transfer_assessment=transfer_result,
            safeguard_facts=safeguard_facts,
        )
        recommendation_result = generate_recommendations(
            legal_findings=legal_result,
            transfer_assessment=transfer_result,
            safeguards=safeguards_result,
            risk_assessment=risk_result,
        )

        vendor = assessment.vendor_questionnaire
        vendor_details = VendorDetails(
            name=(vendor.name if vendor and vendor.name else assessment.vendor_name),
            legal_entity=vendor.legal_entity if vendor else None,
            country_of_establishment=(
                vendor.country_of_establishment if vendor and vendor.country_of_establishment
                else assessment.importer_country or assessment.destination_country
            ),
            gdpr_role=(
                vendor.gdpr_role if vendor and vendor.gdpr_role is not GDPRRole.UNKNOWN
                else assessment.vendor_role
            ),
            service_description=vendor.service_description if vendor else None,
            uses_subprocessors=vendor.uses_subprocessors if vendor else (
                KnowledgeStatus.YES if assessment.subprocessors else KnowledgeStatus.UNKNOWN
            ),
            subprocessors=list(dict.fromkeys([
                *assessment.subprocessors,
                *(vendor.subprocessors if vendor else []),
            ])),
        )

        missing_evidence = list(dict.fromkeys([
            *(item for finding in legal_result.findings for item in finding.missing_evidence),
            *transfer_result.missing_information,
            *(factor.explanation for factor in risk_result.assessment_uncertainty.factors if factor.points > 0),
        ]))
        references: List[ApiLegalReference] = []
        seen_refs = set()

        def add_reference(provision: str, source_url: str, relevance: str, version: Optional[str] = None) -> None:
            key = (provision, source_url)
            if key not in seen_refs:
                seen_refs.add(key)
                references.append(ApiLegalReference(
                    provision=provision,
                    source_url=source_url,
                    relevance=relevance,
                    source_version=version,
                ))

        for finding in legal_result.findings:
            add_reference(finding.provision, finding.source_url, finding.legal_reference, finding.source_version)
        for reference in transfer_result.relevant_legal_provisions:
            add_reference(reference.provision, reference.source_url, reference.relevance)
        for reference in safeguards_result.legal_references:
            add_reference(reference.provision, reference.source_url, reference.relevance, reference.source)

        human_review: List[HumanReviewIndicator] = []
        for issue in transfer_result.human_review_issues:
            human_review.append(HumanReviewIndicator(category="transfer", issue=issue, source="transfer_analyzer"))
        for finding in legal_result.findings:
            if finding.status.value in {"confirmed_issue", "potential_risk", "unknown"}:
                human_review.append(HumanReviewIndicator(
                    category="legal",
                    issue=f"{finding.provision}: {finding.title} ({finding.status.value})",
                    source="legal_rules",
                ))
        if risk_result.residual_risk.category in {RiskCategory.HIGH, RiskCategory.CRITICAL}:
            human_review.append(HumanReviewIndicator(
                category="risk",
                issue=f"Residual risk score is {risk_result.residual_risk.score} ({risk_result.residual_risk.category.value}).",
                source="risk_engine",
            ))
        if risk_result.legal_uncertainty.category in {RiskCategory.HIGH, RiskCategory.CRITICAL}:
            human_review.append(HumanReviewIndicator(
                category="legal_uncertainty",
                issue=f"Legal uncertainty score is {risk_result.legal_uncertainty.score} ({risk_result.legal_uncertainty.category.value}).",
                source="risk_engine",
            ))
        for recommendation in recommendation_result.recommendations:
            if recommendation.priority.value in {"high", "critical"}:
                human_review.append(HumanReviewIndicator(
                    category="recommendation",
                    issue=f"{recommendation.priority.value.title()} priority: {recommendation.action}",
                    source="recommendation_engine",
                ))

        return AssessmentAnalysis(
            vendor_details=vendor_details,
            transfer_status=transfer_result.status,
            transfer_analysis=transfer_result,
            legal_findings=legal_result.findings,
            risk_categories={
                "inherent": risk_result.inherent_risk.category,
                "residual": risk_result.residual_risk.category,
                "legal_uncertainty": risk_result.legal_uncertainty.category,
                "assessment_uncertainty": risk_result.assessment_uncertainty.category,
            },
            inherent_risk=risk_result.inherent_risk,
            residual_risk=risk_result.residual_risk,
            legal_uncertainty=risk_result.legal_uncertainty,
            assessment_uncertainty=risk_result.assessment_uncertainty,
            safeguards=safeguards_result,
            missing_evidence=missing_evidence,
            recommendations=recommendation_result.recommendations,
            legal_references=references,
            human_review_indicators=human_review,
            knowledge_base_versions={
                "transfer_rules": transfer_result.rules_version,
                "legal_rules": legal_result.rules_version,
                "risk_factors": risk_result.model_version,
            },
        )
