"""Generate assessment-specific, traceable remediation recommendations."""

from enum import Enum
from typing import Dict, Iterable, List, Optional, Set

from pydantic import BaseModel, ConfigDict

from app.services.legal_rules import FindingStatus, LegalFinding, LegalRulesResult
from app.services.risk_engine import RiskAssessmentResult, RiskCategory
from app.services.safeguards_analyzer import SafeguardsAssessment
from app.services.transfer_analyzer import (
    AdequacyStatus,
    TransferAssessmentResult,
    TransferStatus,
)


class RecommendationPriority(str, Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class Recommendation(BaseModel):
    """One actionable recommendation, linked to the finding that caused it."""

    model_config = ConfigDict(extra="forbid")

    recommendation_id: str
    action: str
    triggering_issue: str
    priority: RecommendationPriority
    reason: str
    legal_reference: Optional[str] = None
    evidence_required: List[str]
    suggested_remediation: str


class RecommendationResult(BaseModel):
    """Recommendations arising from supplied assessment outputs only."""

    recommendations: List[Recommendation]
    note: str = "Recommendations are decision-support actions and do not determine GDPR compliance or transfer validity."


def _finding(legal: Optional[LegalRulesResult], rule_id: str) -> Optional[LegalFinding]:
    if legal is None:
        return None
    return next((item for item in legal.findings if item.rule_id == rule_id), None)


def _priority(finding: LegalFinding) -> RecommendationPriority:
    if finding.status is FindingStatus.CONFIRMED_ISSUE:
        return RecommendationPriority.CRITICAL if finding.rule_id in {"article_9", "article_44", "article_46"} else RecommendationPriority.HIGH
    if finding.status is FindingStatus.POTENTIAL_RISK:
        return RecommendationPriority.HIGH if finding.rule_id in {"article_28", "article_32", "article_35", "article_44", "article_46", "article_49"} else RecommendationPriority.MEDIUM
    return RecommendationPriority.MEDIUM if finding.rule_id in {"article_9", "article_28", "article_35", "article_44", "article_45", "article_46"} else RecommendationPriority.LOW


def _legal_ref(finding: Optional[LegalFinding], fallback: Optional[str] = None) -> Optional[str]:
    return finding.provision if finding else fallback


def _append(
    output: List[Recommendation],
    seen: Set[str],
    *,
    recommendation_id: str,
    action: str,
    triggering_issue: str,
    priority: RecommendationPriority,
    reason: str,
    legal_reference: Optional[str],
    evidence_required: Iterable[str],
    suggested_remediation: str,
) -> None:
    key = " ".join(action.casefold().split())
    if key in seen:
        return
    seen.add(key)
    output.append(Recommendation(
        recommendation_id=recommendation_id,
        action=action,
        triggering_issue=triggering_issue,
        priority=priority,
        reason=reason,
        legal_reference=legal_reference,
        evidence_required=list(dict.fromkeys(item for item in evidence_required if item)),
        suggested_remediation=suggested_remediation,
    ))


def generate_recommendations(
    legal_findings: Optional[LegalRulesResult] = None,
    transfer_assessment: Optional[TransferAssessmentResult] = None,
    safeguards: Optional[SafeguardsAssessment] = None,
    risk_assessment: Optional[RiskAssessmentResult] = None,
) -> RecommendationResult:
    """Create only recommendations supported by supplied assessment outputs.

    No findings or risk signals means an empty recommendation list. Unknowns
    can prompt a fact-gathering action, but are never described as violations.
    """

    result: List[Recommendation] = []
    seen: Set[str] = set()

    # Legal rule findings: action is generated only for triggered or unresolved rules.
    mappings: Dict[str, tuple[str, str, str]] = {
        "article_5": (
            "Document purpose compatibility and minimise the processing",
            "Assess whether the stated purposes, data fields, and any reported secondary use are compatible and necessary.",
            "Record a purpose-by-purpose data map, remove unnecessary fields/categories, and document compatibility and transparency decisions.",
        ),
        "article_6": (
            "Identify and substantiate an Article 6 lawful basis",
            "The questionnaire does not establish that an appropriate lawful basis and its conditions are documented for each purpose.",
            "Map each purpose to the selected Article 6(1) basis and retain evidence of its conditions, including necessity or balancing where relevant.",
        ),
        "article_9": (
            "Confirm the Article 9 condition and supporting evidence",
            "Special-category processing is reported or its status is unresolved; an applicable Article 9(2) condition must be identified and assessed alongside Article 6.",
            "Confirm the data categories, identify the specific Article 9(2) condition, and obtain qualified review of its conditions and any required safeguards.",
        ),
        "article_28": (
            "Obtain and review the processor agreement (DPA or other binding legal act)",
            "The vendor is reported as a processor and the existence or required terms of the Article 28 instrument are missing or unresolved.",
            "Obtain the executed instrument and check processing instructions, confidentiality, security, assistance, audits, deletion/return, and subprocessor terms as applicable.",
        ),
        "article_32": (
            "Complete a risk-based security controls review",
            "Reported security facts do not establish whether the full technical and organisational control set is appropriate to the processing risks.",
            "Review the threat model, access controls, encryption/key custody, resilience, restoration, testing, and evidence for the actual service architecture.",
        ),
        "article_35": (
            "Complete and document an Article 35 DPIA screening",
            "The available facts do not resolve whether the processing is likely to result in high risk, or the supplied facts report a required but incomplete DPIA.",
            "Document screening against Article 35(1), Article 35(3), and applicable supervisory-authority lists; complete the DPIA before processing if required.",
        ),
        "article_44": (
            "Establish and document the Chapter V transfer route",
            "A transfer is indicated or unresolved, and the general transfer route is not established by the supplied findings.",
            "Confirm the exporter, importer, data availability, destination, and route; document the applicable Chapter V basis and onward-transfer chain.",
        ),
        "article_45": (
            "Verify adequacy decision coverage for the specific vendor",
            "Adequacy coverage is conditional, reported, or identified in the knowledge base but is not verified for this entity and data flow.",
            "Check current Commission decision terms and retain evidence that this vendor, sector, and transfer fall within scope; if not, assess another route.",
        ),
        "article_46": (
            "Evaluate the applicability and evidence for an Article 46 safeguard",
            "A transfer is indicated and the safeguard route or supporting instrument is missing or has not been validated.",
            "Identify the applicable mechanism and parties; review its terms, scope, enforceable rights, remedies, and supplementary measures where relevant.",
        ),
        "article_47": (
            "Verify BCR approval and scope",
            "Binding corporate rules are reported as the transfer route, but approval and coverage have not been established.",
            "Obtain the approved BCR text and approval details; verify covered entities, processing, onward transfers, and enforceable rights.",
        ),
        "article_48": (
            "Review third-country authority disclosure demands",
            "Facts about third-country court or administrative disclosure demands and applicable international agreements are not available.",
            "Ask the vendor about relevant orders and legal demands, review notification/challenge procedures and any applicable international agreement, and escalate conflicts.",
        ),
        "article_49": (
            "Obtain legal review of any Article 49 derogation",
            "A derogation is reported or its conditions remain unresolved; Article 49 grounds are fact-specific and limited.",
            "Document the precise derogation, necessity and other applicable conditions, and obtain qualified review before relying on it.",
        ),
    }

    for rule_id, (action, reason, remediation) in mappings.items():
        finding = _finding(legal_findings, rule_id)
        if finding is None or finding.status is FindingStatus.NO_ISSUE_IDENTIFIED:
            continue
        if rule_id == "article_45" and transfer_assessment is not None and transfer_assessment.status is TransferStatus.TRANSFER_INDICATED:
            # The transfer-specific adequacy action below has better scope evidence.
            continue
        if rule_id in {"article_44", "article_45", "article_46", "article_47", "article_48", "article_49"}:
            if transfer_assessment is None or transfer_assessment.status is TransferStatus.NO_TRANSFER_INDICATED:
                continue
        if rule_id == "article_45" and transfer_assessment and transfer_assessment.adequacy_coverage is AdequacyStatus.NO_DECISION_IDENTIFIED_IN_KNOWLEDGE_BASE:
            continue
        trigger = f"{finding.provision}: {finding.status.value}. {finding.reasoning}"
        _append(
            result, seen,
            recommendation_id=f"legal_{rule_id}",
            action=action,
            triggering_issue=trigger,
            priority=_priority(finding),
            reason=reason,
            legal_reference=finding.provision,
            evidence_required=finding.missing_evidence or [finding.legal_reference],
            suggested_remediation=remediation,
        )
        if rule_id == "article_28" and any("subprocessor" in item.casefold() for item in finding.missing_evidence):
            _append(
                result, seen,
                recommendation_id="legal_identify_subprocessors",
                action="Identify subprocessors and document their access and contract chain",
                triggering_issue=f"{finding.provision}: subprocessor use, identities, or required terms are unresolved.",
                priority=_priority(finding),
                reason="Processor subprocessing can introduce additional recipients and onward access paths that need to be identified and governed.",
                legal_reference="GDPR Article 28(2)-(4)",
                evidence_required=[item for item in finding.missing_evidence if "subprocessor" in item.casefold()],
                suggested_remediation="Obtain the current list, confirm the authorisation approach, and review flow-down terms and access for each subprocessor.",
            )

    # Transfer analyzer issues can independently trigger fact-gathering actions.
    if transfer_assessment and transfer_assessment.status is TransferStatus.INDETERMINATE:
        _append(
            result, seen,
            recommendation_id="transfer_complete_facts",
            action="Complete the facts needed to classify the transfer",
            triggering_issue="Transfer assessment is indeterminate: " + "; ".join(transfer_assessment.missing_information),
            priority=RecommendationPriority.HIGH,
            reason="The Chapter V criteria cannot be resolved from the current facts.",
            legal_reference="GDPR Articles 3 and 44; EDPB Guidelines 05/2021",
            evidence_required=transfer_assessment.missing_information,
            suggested_remediation="Identify the exporter’s GDPR applicability, receiving legal entity and role, whether data is made available, and every destination/access path.",
        )
    if transfer_assessment and transfer_assessment.status is TransferStatus.TRANSFER_INDICATED:
        if transfer_assessment.adequacy_coverage in {
            AdequacyStatus.COUNTRYWIDE_DECISION_IDENTIFIED,
            AdequacyStatus.CONDITIONAL_SCOPE_REQUIRES_VERIFICATION,
            AdequacyStatus.CONDITIONAL_SCOPE_REPORTED_COVERED,
        }:
            legal45 = _finding(legal_findings, "article_45")
            _append(
                result, seen,
                recommendation_id="transfer_verify_adequacy",
                action="Verify adequacy decision coverage for the specific vendor",
                triggering_issue=f"Transfer is indicated to {transfer_assessment.destination_country or 'a third-country destination'}; adequacy status is {transfer_assessment.adequacy_coverage.value}.",
                priority=RecommendationPriority.HIGH if transfer_assessment.adequacy_coverage is not AdequacyStatus.COUNTRYWIDE_DECISION_IDENTIFIED else RecommendationPriority.MEDIUM,
                reason="A country-level or conditional match does not establish that this recipient and transfer are covered.",
                legal_reference=_legal_ref(legal45, "GDPR Article 45"),
                evidence_required=["Current Commission decision and scope", "Evidence of the recipient’s eligibility/participation where the decision is conditional", "Data-flow and recipient legal-entity details"],
                suggested_remediation="Verify the recipient against the current decision’s scope and retain a dated record; use another valid route if not covered.",
            )

        if transfer_assessment.adequacy_coverage is not AdequacyStatus.COUNTRYWIDE_DECISION_IDENTIFIED and (
            not legal_findings or not any(f.rule_id == "article_46" and f.status is not FindingStatus.NO_ISSUE_IDENTIFIED for f in legal_findings.findings)
        ):
            _append(
                result, seen,
                recommendation_id="transfer_assess_scc_route",
                action="Evaluate SCC applicability and other Article 46 options",
                triggering_issue=f"A Chapter V transfer is indicated and no verified countrywide adequacy route is established for {transfer_assessment.destination_country or 'the destination'}.",
                priority=RecommendationPriority.HIGH,
                reason="An Article 46 route may be relevant if an applicable Article 45 decision is not available, but this engine does not determine the correct mechanism.",
                legal_reference="GDPR Article 46",
                evidence_required=["Importer/exporter roles and transfer facts", "Proposed SCC module or other Article 46 instrument", "Evidence of required enforceable rights and remedies", "Transfer assessment and supplementary-measure analysis where required"],
                suggested_remediation="Have the parties select and review the mechanism for their roles and flow; complete any required transfer assessment and retain the executed instrument.",
            )

        if any("transfer assessment" in issue.casefold() or "transfer impact" in issue.casefold() for issue in transfer_assessment.human_review_issues):
            _append(
                result, seen,
                recommendation_id="transfer_impact_review",
                action="Determine and document whether a Transfer Impact Assessment is required",
                triggering_issue="The transfer analyzer flags unresolved transfer-assessment documentation or legal review.",
                priority=RecommendationPriority.HIGH,
                reason="The transfer tool and destination-specific legal/access context may require further documented assessment; no conclusion on necessity or sufficiency is made here.",
                legal_reference="GDPR Articles 44 and 46; EDPB Recommendations 01/2020",
                evidence_required=["Selected transfer mechanism", "Destination-specific laws and practices analysis", "Recipient/subprocessor access and onward-transfer map", "Supplementary-measure effectiveness evidence"],
                suggested_remediation="Complete a transfer-specific assessment with qualified privacy counsel and the vendor, then document measures and any remaining risk.",
            )

        if transfer_assessment.onward_transfers:
            names = [entry.recipient for entry in transfer_assessment.onward_transfers]
            _append(
                result, seen,
                recommendation_id="transfer_map_subprocessors",
                action="Identify and map subprocessors and onward transfers",
                triggering_issue="Named onward recipients require mapping: " + ", ".join(names),
                priority=RecommendationPriority.HIGH,
                reason="Subprocessor locations, roles, access, and transfer routes affect the actual data flow and applicable safeguards.",
                legal_reference="GDPR Articles 28(2)-(4) and 44-46",
                evidence_required=["Current subprocessor register", "Each entity’s role, country, storage and remote-access locations", "Authorisation and contract chain", "Onward transfer mechanism and safeguard evidence"],
                suggested_remediation="Obtain a current subprocessor list and document each entity, data access, country, onward recipient, contract, and transfer route.",
            )

        for issue in transfer_assessment.human_review_issues:
            if "government" in issue.casefold() or "public authority" in issue.casefold():
                _append(
                    result, seen,
                    recommendation_id="transfer_review_government_access",
                    action="Review destination-specific government-access exposure",
                    triggering_issue=issue,
                    priority=RecommendationPriority.HIGH,
                    reason="Country identity alone does not determine risk; assess applicable laws, practices, recipient access, remedies, and technical ability to protect data.",
                    legal_reference="GDPR Articles 44-46; EDPB Recommendations 01/2020",
                    evidence_required=["Current laws and practices analysis", "Vendor transparency and challenge/notification process", "Data/key access architecture", "Supplementary measures and effectiveness evidence"],
                    suggested_remediation="Complete and document a destination-specific legal and technical assessment; escalate unresolved findings to qualified counsel.",
                )

    # Convert safeguard analyzer's specific residuals and recommendations into traceable actions.
    if safeguards:
        for index, suggested in enumerate(safeguards.recommendations):
            text = suggested.casefold()
            matching_issue = next((
                issue for issue in safeguards.residual_risks
                if any(term in issue.casefold() for term in _safeguard_terms(text))
            ), None)
            if matching_issue is None:
                continue
            reference = "GDPR Article 32" if any(term in text for term in ("encryption", "access", "security", "key", "pseudonym", "security")) else None
            if any(term in text for term in ("transfer", "government", "supplementary measure")):
                reference = "GDPR Articles 44-46; EDPB Recommendations 01/2020"
            if "subprocessor" in text:
                reference = "GDPR Articles 28 and 44-46"
            if "retention" in text or "deletion" in text or "backup" in text:
                reference = "GDPR Articles 5(1)(e) and 28(3)(g)"
            _append(
                result, seen,
                recommendation_id=f"safeguard_{index + 1}",
                action=suggested,
                triggering_issue=matching_issue,
                priority=RecommendationPriority.HIGH if any(term in matching_issue.casefold() for term in ("plaintext", "reported absent", "government-access")) else RecommendationPriority.MEDIUM,
                reason="The safeguard assessment identified this specific residual risk or evidence gap.",
                legal_reference=reference,
                evidence_required=_safeguard_evidence(suggested, matching_issue),
                suggested_remediation=suggested,
            )
        if any("pseudonymisation status is unknown" in issue.casefold() for issue in safeguards.residual_risks):
            _append(result, seen,
                recommendation_id="safeguard_assess_pseudonymisation",
                action="Assess whether pseudonymisation can reduce data exposure",
                triggering_issue="The safeguards assessment reports that pseudonymisation status is unknown.",
                priority=RecommendationPriority.MEDIUM,
                reason="Pseudonymisation may reduce linkability where additional identifying information is separately protected and the service can still perform its purpose.",
                legal_reference="GDPR Articles 4(5) and 32(1)(a)",
                evidence_required=["Data-flow and identifier inventory", "Pseudonymisation design and separation of additional information", "Re-identification and service-function testing"],
                suggested_remediation="Assess whether identifiers can be replaced before vendor access, keep re-identification information under separate control, and test that the service purpose remains achievable.")
        if any("pseudonymised data remains personal data" in issue.casefold() for issue in safeguards.residual_risks):
            _append(result, seen,
                recommendation_id="safeguard_review_pseudonymisation",
                action="Protect additional information and test re-identification risk",
                triggering_issue="The safeguards assessment notes that reported pseudonymised data remains personal data where attribution is possible.",
                priority=RecommendationPriority.MEDIUM,
                reason="Pseudonymisation reduces linkability but does not by itself make identifiable information anonymous.",
                legal_reference="GDPR Articles 4(5) and 32(1)(a)",
                evidence_required=["Location and access controls for additional information", "Re-identification testing and auxiliary-data assessment"],
                suggested_remediation="Separate and restrict access to additional information, assess realistic re-identification means, and preserve the applicable GDPR controls.")

    # Use risk factor IDs, rather than a high aggregate score alone, for specific actions.
    if risk_assessment:
        all_factors = [
            *risk_assessment.inherent_risk.factors,
            *risk_assessment.residual_risk.factors,
            *risk_assessment.legal_uncertainty.factors,
            *risk_assessment.assessment_uncertainty.factors,
        ]
        factor_ids = {factor.factor_id for factor in all_factors if factor.points > 0}
        if "data_minimisation_opportunity" in factor_ids:
            finding = _finding(legal_findings, "article_5")
            _append(result, seen,
                recommendation_id="risk_minimise_data",
                action="Minimise the data transferred to what the service needs",
                triggering_issue="Risk assessment identifies a data-minimisation opportunity.",
                priority=RecommendationPriority.MEDIUM,
                reason="Reducing categories, fields, records, or access duration reduces the amount exposed if the vendor or a subprocessor is compromised or compelled to disclose data.",
                legal_reference=_legal_ref(finding, "GDPR Article 5(1)(c)"),
                evidence_required=["Service feature/data-field inventory", "Documented necessity for each category and field", "Data-flow comparison before and after reduction"],
                suggested_remediation="Remove unnecessary data fields and categories, reduce record scope where feasible, and validate the minimised payload with the service owner.")
        if "retention_profile" in factor_ids or "retention_profile_unknown" in factor_ids or "retention_period_missing" in factor_ids:
            finding = _finding(legal_findings, "article_5")
            _append(result, seen,
                recommendation_id="risk_review_retention",
                action="Review retention and deletion across the vendor chain",
                triggering_issue="Risk assessment identifies an unbounded, long, or unassessed retention profile.",
                priority=RecommendationPriority.MEDIUM,
                reason="A stated retention period or deletion capability needs a justified schedule and evidence that it is enforced across backups and subprocessors.",
                legal_reference=_legal_ref(finding, "GDPR Articles 5(1)(e) and 28(3)(g)"),
                evidence_required=["Retention schedule and justification", "Deletion/return terms", "Backup expiry and subprocessor deletion evidence"],
                suggested_remediation="Set objective retention periods and deletion triggers; test deletion/return procedures and retain completion evidence.")
        if "government_access_risk" in factor_ids or "government_access_review" in factor_ids:
            _append(result, seen,
                recommendation_id="risk_review_access_law",
                action="Review government-access exposure for each destination and recipient",
                triggering_issue="Risk assessment identifies an elevated or unassessed government-access factor.",
                priority=RecommendationPriority.HIGH,
                reason="Access risk depends on the applicable law and practice, actual recipient access, and available technical measures—not country identity alone.",
                legal_reference="GDPR Articles 44-46; EDPB Recommendations 01/2020",
                evidence_required=["Destination-specific legal assessment", "Vendor access and demand-response information", "Key custody and plaintext architecture", "Effectiveness evidence for supplementary measures"],
                suggested_remediation="Document the relevant legal and technical analysis with qualified counsel; add effective supplementary measures or redesign the flow where necessary.")
        if risk_assessment.residual_risk.category in {RiskCategory.HIGH, RiskCategory.CRITICAL}:
            _append(result, seen,
                recommendation_id="risk_high_residual_review",
                action="Escalate the residual-risk findings for technical and privacy review",
                triggering_issue=f"Residual risk score is {risk_assessment.residual_risk.score} ({risk_assessment.residual_risk.category.value}).",
                priority=RecommendationPriority.HIGH if risk_assessment.residual_risk.category is RiskCategory.HIGH else RecommendationPriority.CRITICAL,
                reason="The configured screening model places the reported residual exposure in a high or critical band; the component factors should be reviewed before proceeding.",
                legal_reference=None,
                evidence_required=[factor.explanation for factor in risk_assessment.residual_risk.factors if factor.points > 0],
                suggested_remediation="Review each positive residual-risk factor, assign an owner and treatment, and record accepted residual risk through the organisation’s governance process.")

        if risk_assessment.legal_uncertainty.category in {RiskCategory.HIGH, RiskCategory.CRITICAL}:
            _append(result, seen,
                recommendation_id="risk_escalate_legal_uncertainty",
                action="Escalate unresolved transfer and contract questions to a qualified reviewer",
                triggering_issue=f"Legal uncertainty score is {risk_assessment.legal_uncertainty.score} ({risk_assessment.legal_uncertainty.category.value}); contributing factors are listed below.",
                priority=RecommendationPriority.HIGH if risk_assessment.legal_uncertainty.category is RiskCategory.HIGH else RecommendationPriority.CRITICAL,
                reason="The screening identifies unresolved legal-route or supporting-evidence questions that should be resolved before relying on the arrangement.",
                legal_reference="GDPR Articles 28 and 44-49",
                evidence_required=[factor.explanation for factor in risk_assessment.legal_uncertainty.factors if factor.points > 0],
                suggested_remediation="Have a qualified privacy reviewer assess the identified transfer mechanism, adequacy scope, contractual terms, and destination-specific facts, then record the decision and evidence.")

        legal_factor_ids = {factor.factor_id for factor in risk_assessment.legal_uncertainty.factors if factor.points > 0}
        if "adequacy_scope" in legal_factor_ids and transfer_assessment and transfer_assessment.status is TransferStatus.TRANSFER_INDICATED:
            # The transfer recommendation above is more specific; avoid adding a duplicate.
            pass
        if "scc_documentation" in legal_factor_ids and transfer_assessment and transfer_assessment.status is TransferStatus.TRANSFER_INDICATED:
            _append(result, seen,
                recommendation_id="risk_obtain_scc_evidence",
                action="Obtain the executed SCC package and supporting transfer assessment",
                triggering_issue="Risk assessment identifies missing SCC or transfer-assessment evidence.",
                priority=RecommendationPriority.HIGH,
                reason="A mechanism label alone does not establish the executed terms, correct module, parties, annexes, or any required transfer-specific review.",
                legal_reference="GDPR Article 46; Commission Implementing Decision (EU) 2021/914",
                evidence_required=["Executed SCCs and selected module", "Completed annexes and party details", "Transfer-specific assessment and supplementary-measure evidence"],
                suggested_remediation="Collect the signed SCC package, verify its module and annexes against the actual data flow, and complete any required transfer assessment.")

    # A processing alternative is relevant only when a transfer route or access issue is actually indicated.
    if transfer_assessment and transfer_assessment.status is TransferStatus.TRANSFER_INDICATED:
        unresolved_transfer = (
            transfer_assessment.adequacy_coverage is not AdequacyStatus.COUNTRYWIDE_DECISION_IDENTIFIED
            or any(f.rule_id in {"article_44", "article_45", "article_46"} and f.status in {FindingStatus.POTENTIAL_RISK, FindingStatus.UNKNOWN} for f in (legal_findings.findings if legal_findings else []))
        )
        government_signal = bool(
            safeguards and any("government-access" in issue.casefold() or "government access" in issue.casefold() for issue in safeguards.residual_risks)
        ) or bool(risk_assessment and any(f.factor_id in {"government_access_risk", "government_access_review"} and f.points > 0 for f in risk_assessment.legal_uncertainty.factors))
        if unresolved_transfer or government_signal:
            _append(result, seen,
                recommendation_id="transfer_consider_alternative",
                action="Consider whether EU/EEA-hosted or local processing can meet the purpose",
                triggering_issue="A Chapter V transfer is indicated and its route or destination-specific access risk requires review.",
                priority=RecommendationPriority.MEDIUM,
                reason="A local-processing option may reduce some access and transfer exposures, but does not automatically resolve remote access, onward transfers, or other GDPR requirements.",
                legal_reference="GDPR Articles 44-46",
                evidence_required=["Service requirements and feasibility analysis", "Data-flow/remote-access map", "Comparison of onward access and security controls"],
                suggested_remediation="Compare an EU/EEA or local deployment with the current design, including support access, subprocessors, backups, and onward transfers; select only if it meets the purpose and improves the evidenced risk profile.")

    return RecommendationResult(recommendations=result)


def _safeguard_terms(recommendation: str) -> tuple[str, ...]:
    """Map a safeguard action to relevant residual-risk wording."""

    mappings = {
        "transport encryption": ("transit", "interception"),
        "transport-security": ("transit", "tls"),
        "at-rest encryption": ("at rest", "storage"),
        "key": ("key", "decryption"),
        "plaintext": ("plaintext", "cleartext"),
        "pseudonym": ("pseudonym", "re-identification"),
        "anonymisation": ("anonymisation", "anonymous"),
        "access-control": ("access-control", "unauthorised"),
        "retention": ("retention", "storage limitation"),
        "deletion": ("deletion", "return"),
        "subprocessor": ("subprocessor", "onward"),
        "government-access": ("government-access", "public authority"),
        "third-country laws": ("government-access", "third-country"),
        "supplementary measure": ("supplementary", "effectiveness"),
        "transfer-specific assessment": ("transfer", "destination-specific"),
        "minimised data": ("data", "minimisation"),
    }
    for key, terms in mappings.items():
        if key in recommendation:
            return terms
    return tuple(word for word in ("risk", "unknown", "not") if word in recommendation)


def _safeguard_evidence(recommendation: str, issue: str) -> List[str]:
    """Return evidence specific to the safeguard action being recommended."""

    text = recommendation.casefold()
    if "third-country laws" in text:
        return ["Destination-specific laws and practices assessment", "Vendor disclosure-demand and challenge/notification process", "Documented transfer-tool and supplementary-measure analysis"]
    if "transport-security" in text or "transport encryption" in text:
        return ["TLS/protocol and cipher configuration", "Certificate validation and endpoint termination map", "Current transport-security test results"]
    if "at-rest encryption" in text or "encryption at rest" in text:
        return ["At-rest encryption coverage for production, backups, logs, and replicas", "Key custody and rotation documentation", "Evidence of privileged key access controls"]
    if "key" in text:
        return ["Key ownership and custody records", "Key access, rotation, revocation, and recovery procedures", "Evidence that the service purpose can be performed without vendor plaintext access, if claimed"]
    if "plaintext" in text or "data-flow" in text:
        return ["Data-flow and decryption-point diagram", "Roles/personnel/systems with plaintext access", "Access logs and approval records"]
    if "pseudonym" in text or "anonymisation" in text:
        return ["Pseudonymisation or anonymisation design", "Separation and access controls for additional information", "Re-identification testing and auxiliary-data assessment"]
    if "access-control" in text or "least privilege" in text:
        return ["Role/access matrix", "Privileged-access approval and logging records", "Periodic access-review evidence"]
    if "retention" in text or "deletion" in text or "backup" in text:
        return ["Approved retention schedule and justification", "Deletion/return test results", "Backup expiry and subprocessor deletion evidence"]
    if "subprocessor" in text:
        return ["Current subprocessor register and locations", "Access/role map for each subprocessor", "Contract, authorisation, and onward-transfer evidence"]
    if "supplementary" in text or "transfer-specific" in text:
        return ["Transfer-specific threat assessment", "Supplementary-measure design and effectiveness evidence", "Onward recipient and government-access analysis"]
    return [issue, "Implementation and operating evidence for the proposed remediation"]
