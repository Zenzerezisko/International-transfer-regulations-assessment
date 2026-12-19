"""Deterministic, evidence-aware GDPR rule screening.

The engine reports issue signals based on questionnaire facts and optional
explicit legal-status facts. It is not a legal opinion or compliance verdict.
Rules and source versions are maintained in ``gdpr_articles.json``.
"""

import json
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from pydantic import BaseModel, ConfigDict

from app.schemas.assessment import AssessmentCreate, DocumentStatus, LawfulBasis, TransferMechanism
from app.schemas.vendor import GDPRRole, KnowledgeStatus
from app.services.transfer_analyzer import TransferAssessmentResult, TransferStatus

DEFAULT_RULES_PATH = Path(__file__).resolve().parents[1] / "knowledge_base" / "gdpr_articles.json"


class LegalRulesError(RuntimeError):
    """Raised when the legal rules knowledge base is unavailable or malformed."""


class FindingStatus(str, Enum):
    CONFIRMED_ISSUE = "confirmed_issue"
    POTENTIAL_RISK = "potential_risk"
    UNKNOWN = "unknown"
    NO_ISSUE_IDENTIFIED = "no_issue_identified"


class LegalFacts(BaseModel):
    """Optional explicit facts absent from the vendor questionnaire.

    These are recorded assertions supplied by the assessment owner. The
    evaluator does not independently establish whether they are legally right.
    """

    model_config = ConfigDict(extra="forbid")

    article_9_exception_applies: KnowledgeStatus = KnowledgeStatus.UNKNOWN
    article_28_contract_or_legal_act_in_place: KnowledgeStatus = KnowledgeStatus.UNKNOWN
    article_32_appropriate_measures_in_place: KnowledgeStatus = KnowledgeStatus.UNKNOWN
    article_35_dpia_required: KnowledgeStatus = KnowledgeStatus.UNKNOWN
    article_35_dpia_completed: KnowledgeStatus = KnowledgeStatus.UNKNOWN


class LegalFinding(BaseModel):
    """One provision's evidence-aware rule result."""

    rule_id: str
    provision: str
    title: str
    status: FindingStatus
    triggering_facts: List[str]
    reasoning: str
    missing_evidence: List[str]
    legal_reference: str
    source_url: str
    source_version: str
    rule_version: str


class LegalRulesResult(BaseModel):
    """Full set of supported rule findings with explicit non-certification note."""

    findings: List[LegalFinding]
    source_version: str
    rules_version: str
    limitations: List[str]


def _load_rules(path: Union[str, Path]) -> Dict[str, Any]:
    try:
        with Path(path).open(encoding="utf-8") as file:
            data = json.load(file)
    except (OSError, json.JSONDecodeError) as exc:
        raise LegalRulesError(f"Unable to load GDPR rules from {path}: {exc}") from exc
    if not isinstance(data, dict) or not all(key in data for key in ("schema_version", "rules_version", "source_version", "sources", "rules")):
        raise LegalRulesError("GDPR rules knowledge base is missing required metadata or rules.")
    expected_ids = {
        "article_5", "article_6", "article_9", "article_28", "article_32", "article_35",
        "article_44", "article_45", "article_46", "article_47", "article_48", "article_49",
    }
    actual_ids = {rule.get("id") for rule in data["rules"]}
    if not expected_ids.issubset(actual_ids):
        raise LegalRulesError(f"GDPR rules knowledge base is missing rules: {', '.join(sorted(expected_ids - actual_ids))}")
    return data


def _value(value: Any) -> Any:
    return value.value if isinstance(value, Enum) else value


def _document_status(assessment: AssessmentCreate, name: str) -> DocumentStatus:
    evidence_value = getattr(assessment.evidence, name)
    if evidence_value is not DocumentStatus.UNKNOWN:
        return evidence_value
    if assessment.vendor_questionnaire is not None:
        vendor_name = {
            "dpa": "dpa_available",
            "scc_documentation": "scc_documentation_available",
            "vendor_privacy_policy": "privacy_policy_available",
            "subprocessor_list": "subprocessor_list_available",
            "security_documentation": "security_documentation_available",
        }[name]
        vendor_value = getattr(assessment.vendor_questionnaire, vendor_name)
        return {
            KnowledgeStatus.YES: DocumentStatus.AVAILABLE,
            KnowledgeStatus.NO: DocumentStatus.NOT_AVAILABLE,
            KnowledgeStatus.UNKNOWN: DocumentStatus.UNKNOWN,
        }[vendor_value]
    return evidence_value


def _evaluate_rule(
    rule: Dict[str, Any],
    assessment: AssessmentCreate,
    facts: LegalFacts,
    transfer: Optional[TransferAssessmentResult],
    source_url: str,
    source_version: str,
    rules_version: str,
) -> LegalFinding:
    rule_id = rule["id"]
    status = FindingStatus.UNKNOWN
    triggers: List[str] = []
    missing: List[str] = []
    reasoning = "Available questionnaire facts are insufficient to assess this requirement."

    if rule_id == "article_5":
        if assessment.processing_purpose:
            triggers.append(f"Processing purpose is stated: {assessment.processing_purpose}")
        if assessment.retention_period:
            triggers.append(f"Retention period is reported: {assessment.retention_period}")
        secondary_use = any(value is KnowledgeStatus.YES for value in (
            assessment.model_training, assessment.other_secondary_purposes, assessment.secondary_purposes
        ))
        if secondary_use:
            triggers.append("The questionnaire reports model training or another secondary use.")
            status = FindingStatus.POTENTIAL_RISK
            reasoning = "Further use can raise purpose-limitation and transparency questions. Assess compatibility, notice, lawful basis, minimisation, and any other applicable conditions; this answer alone does not establish incompatibility."
            missing.append("Purpose-compatibility assessment, data-subject transparency, and documented purpose/minimisation controls for the additional use.")
        elif assessment.retention_period is None:
            missing.append("Retention period or criteria for determining it.")
            reasoning = "Storage limitation cannot be screened because no retention period or criterion was provided."
        else:
            status = FindingStatus.UNKNOWN
            reasoning = "A purpose and retention period are recorded, but the questionnaire does not establish fairness, transparency, necessity, accuracy, minimisation, or accountability in practice."
            missing.extend(["Evidence of purpose-specific data minimisation and accuracy controls.", "Privacy information and accountability records.", "Evidence that the retention period is justified and enforced."])
        if not assessment.personal_data_categories:
            missing.append("Categories of personal data processed.")
    elif rule_id == "article_6":
        if assessment.lawful_basis in (None, LawfulBasis.UNKNOWN):
            missing.extend(["Identify the Article 6(1) lawful basis for each purpose.", "Evidence that the basis's conditions are satisfied."])
            reasoning = "No lawful basis is identified in the questionnaire. This is an information gap, not proof that processing has no lawful basis."
        else:
            triggers.append(f"The questionnaire reports lawful basis: {_value(assessment.lawful_basis)}.")
            status = FindingStatus.POTENTIAL_RISK
            reasoning = "A basis is reported, but the engine cannot determine whether it is appropriate for this purpose or whether its conditions (including necessity, balancing, consent, or legal basis) are satisfied."
            missing.append("Purpose-specific analysis and evidence supporting the selected basis and its conditions.")
    elif rule_id == "article_9":
        if assessment.special_category_data is KnowledgeStatus.NO:
            triggers.append("The questionnaire reports that special-category data is not processed.")
            status = FindingStatus.NO_ISSUE_IDENTIFIED
            reasoning = "Article 9(2) condition screening is not triggered by the reported answer. Verify data categories and do not treat this as a compliance finding."
        elif assessment.special_category_data is KnowledgeStatus.UNKNOWN:
            missing.append("Whether special-category data is processed.")
            reasoning = "The special-category data indicator is unknown, so the Article 9 condition cannot be screened."
        else:
            triggers.append("The questionnaire reports that special-category data is processed.")
            if facts.article_9_exception_applies is KnowledgeStatus.NO:
                status = FindingStatus.CONFIRMED_ISSUE
                reasoning = "The supplied legal-facts answer says no Article 9(2) condition applies while special-category data is processed. This is a reported issue requiring immediate legal review, not an independently verified legal conclusion."
            elif facts.article_9_exception_applies is KnowledgeStatus.YES:
                status = FindingStatus.POTENTIAL_RISK
                reasoning = "An Article 9(2) condition is reported, but its applicability and conditions have not been independently assessed; an Article 6 basis is also required."
                missing.extend(["Identify and document the specific Article 9(2) condition and supporting facts.", "Verify the separate Article 6 lawful basis."])
            else:
                missing.extend(["Whether an Article 9(2) condition applies and, if so, which one.", "The separate Article 6 lawful basis."])
                reasoning = "Special-category processing is reported, but the questionnaire does not identify an Article 9(2) condition. Absence of that answer is not proof that no condition applies."
    elif rule_id == "article_28":
        role = assessment.vendor_questionnaire.gdpr_role if assessment.vendor_questionnaire and assessment.vendor_questionnaire.gdpr_role is not GDPRRole.UNKNOWN else assessment.vendor_role
        if role is GDPRRole.UNKNOWN:
            missing.append("Vendor's role for this processing and whether it acts on the controller's instructions.")
            reasoning = "The vendor's role is unknown; Article 28 processor requirements cannot be determined from the current facts."
        elif role is not GDPRRole.PROCESSOR:
            triggers.append(f"The vendor is reported as {role.value}, not as processor.")
            status = FindingStatus.NO_ISSUE_IDENTIFIED
            reasoning = "The questionnaire does not identify the vendor as a processor for this processing. Article 28 processor-contract screening is therefore not triggered on the supplied role description; role classification itself may require review."
        else:
            triggers.append("The vendor is reported as a processor.")
            dpa_status = _document_status(assessment, "dpa")
            if facts.article_28_contract_or_legal_act_in_place is KnowledgeStatus.NO:
                status = FindingStatus.CONFIRMED_ISSUE
                reasoning = "The supplied legal-facts answer says no binding contract or legal act governs the processor processing. Article 28(3) requires such an instrument. This is a reported issue, not an independent legal verification."
            elif facts.article_28_contract_or_legal_act_in_place is KnowledgeStatus.YES:
                status = FindingStatus.POTENTIAL_RISK
                reasoning = "A binding contract or legal act is reported, but its mandatory Article 28 terms, sufficiency guarantees, and subprocessor clauses have not been checked."
                missing.append("Review the instrument against Article 28(3)-(4), role allocation, instructions, assistance, audit, deletion/return, and subprocessor terms as applicable.")
            elif dpa_status is DocumentStatus.NOT_AVAILABLE:
                status = FindingStatus.POTENTIAL_RISK
                reasoning = "The DPA is reported unavailable. This is an evidence concern, not proof that no Article 28 contract or other legal act exists."
                missing.append("Obtain and review the binding Article 28 contract or other legal act.")
            else:
                missing.append("Evidence of the binding Article 28 contract or other legal act and its required terms.")
                reasoning = "The vendor is reported as a processor, but the existence and content of its Article 28 instrument are unknown."
            uses_subprocessors = assessment.vendor_questionnaire.uses_subprocessors if assessment.vendor_questionnaire else KnowledgeStatus.UNKNOWN
            subprocessor_list = _document_status(assessment, "subprocessor_list")
            if uses_subprocessors is KnowledgeStatus.YES:
                triggers.append("The vendor reports using subprocessors.")
                if subprocessor_list is not DocumentStatus.AVAILABLE and not assessment.subprocessors and not (assessment.vendor_questionnaire and assessment.vendor_questionnaire.subprocessors):
                    missing.append("Subprocessor identities, authorisation approach, and applicable flow-down contract terms.")
                    if status is FindingStatus.NO_ISSUE_IDENTIFIED:
                        status = FindingStatus.POTENTIAL_RISK
            elif uses_subprocessors is KnowledgeStatus.UNKNOWN:
                missing.append("Whether the processor engages subprocessors and, if so, the applicable authorisation and contract terms.")
    elif rule_id == "article_32":
        stated_absent = [name for name, value in (
            ("encryption in transit", assessment.encryption_in_transit),
            ("encryption at rest", assessment.encryption_at_rest),
            ("pseudonymisation", assessment.pseudonymisation),
        ) if value is KnowledgeStatus.NO]
        if assessment.encryption_in_transit is not KnowledgeStatus.UNKNOWN:
            triggers.append(f"Encryption in transit: {_value(assessment.encryption_in_transit)}.")
        if assessment.encryption_at_rest is not KnowledgeStatus.UNKNOWN:
            triggers.append(f"Encryption at rest: {_value(assessment.encryption_at_rest)}.")
        if assessment.vendor_can_access_plaintext is not KnowledgeStatus.UNKNOWN:
            triggers.append(f"Vendor plaintext access: {_value(assessment.vendor_can_access_plaintext)}.")
        if facts.article_32_appropriate_measures_in_place is KnowledgeStatus.NO:
            status = FindingStatus.CONFIRMED_ISSUE
            triggers.append("The supplied legal-facts answer says appropriate security measures are not in place.")
            reasoning = "The supplied answer reports no appropriate measures under Article 32. Treat as a confirmed reported gap and escalate; the engine has not audited the security environment."
        elif stated_absent:
            status = FindingStatus.POTENTIAL_RISK
            reasoning = "One or more listed safeguards are reported absent. Article 32 is risk-based and does not make each individual measure universally mandatory; assess the complete technical and organisational control set in context."
            missing.append("Document the Article 32 risk assessment and the complete compensating technical and organisational measures.")
        else:
            status = FindingStatus.UNKNOWN
            reasoning = "Reported safeguards are not enough to determine whether the overall security level is appropriate to the risks under Article 32."
            missing.append("Risk-based technical and organisational security assessment, including confidentiality, integrity, availability, resilience, restoration, and regular testing.")
        if assessment.access_controls is None:
            missing.append("Access-control design and evidence of operation.")
        if assessment.evidence.security_documentation is not DocumentStatus.AVAILABLE:
            missing.append("Security documentation or equivalent evidence for review.")
    elif rule_id == "article_35":
        if facts.article_35_dpia_required is KnowledgeStatus.YES and facts.article_35_dpia_completed is KnowledgeStatus.NO:
            status = FindingStatus.CONFIRMED_ISSUE
            triggers.extend(["The supplied legal-facts answer says a DPIA is required.", "The supplied legal-facts answer says the DPIA has not been completed."])
            reasoning = "The supplied facts report that processing likely to result in high risk has no completed DPIA. Article 35 requires the assessment before processing; verify the reported status and escalate."
        elif facts.article_35_dpia_required is KnowledgeStatus.YES and facts.article_35_dpia_completed is KnowledgeStatus.YES:
            status = FindingStatus.POTENTIAL_RISK
            triggers.append("A DPIA is reported as required and completed.")
            reasoning = "Completion is reported, but the engine does not assess the DPIA's completeness, consultation triggers, or whether the processing has materially changed."
            missing.append("Review the DPIA scope, risk measures, approvals, and any Article 36 prior-consultation trigger.")
        elif facts.article_35_dpia_required is KnowledgeStatus.NO:
            status = FindingStatus.POTENTIAL_RISK
            reasoning = "The supplied facts report that no DPIA is required, but the engine cannot verify the high-risk assessment or the applicable supervisory-authority list."
            missing.append("Document the DPIA screening rationale against Article 35(1), Article 35(3), and applicable supervisory-authority lists.")
        else:
            reasoning = "The questionnaire lacks the scale, context, monitoring, and risk-screening facts needed to determine whether Article 35 requires a DPIA. Special-category data alone does not automatically establish the Article 35(3)(b) large-scale condition."
            missing.append("Document an Article 35 screening against processing nature, scope, context, purposes, Article 35(3), and applicable authority lists.")
    elif rule_id.startswith("article_4"):
        if transfer is None:
            missing.append("Chapter V transfer screening result based on exporter GDPR status, data disclosure, and importer location.")
            reasoning = "No transfer screening result was provided, so this Chapter V requirement cannot be evaluated."
        elif transfer.status is TransferStatus.NO_TRANSFER_INDICATED:
            status = FindingStatus.NO_ISSUE_IDENTIFIED
            reasoning = "The supplied transfer screening does not indicate a Chapter V transfer on the route assessed. This does not resolve other onward routes or establish overall compliance."
        elif transfer.status is TransferStatus.INDETERMINATE:
            missing.append("Resolve the incomplete Chapter V transfer criteria before assessing this provision.")
            reasoning = "The supplied transfer screening is indeterminate; Chapter V applicability and the relevant route remain unresolved."
        else:
            mechanism = assessment.transfer_mechanism
            triggers.append(f"A Chapter V transfer is indicated to {transfer.destination_country or 'an unconfirmed destination'}.")
            if rule_id == "article_44":
                if mechanism is TransferMechanism.NONE_IDENTIFIED:
                    status = FindingStatus.POTENTIAL_RISK
                    reasoning = "A transfer is indicated and the questionnaire reports no identified transfer mechanism. Confirm whether an applicable Chapter V route exists; the facts do not prove that none exists."
                    missing.append("Evidence of a currently applicable Article 45 decision, Article 46 safeguard, or narrowly applicable Article 49 derogation.")
                else:
                    status = FindingStatus.POTENTIAL_RISK
                    reasoning = "A transfer mechanism is reported or remains unknown. The engine cannot determine whether it is applicable or preserves the required level of protection."
                    missing.append("Documented legal route and evidence that the route's conditions are satisfied for this recipient and onward transfers.")
            elif rule_id == "article_45":
                triggers.append(f"Adequacy screening result: {_value(transfer.adequacy_coverage)}.")
                if _value(transfer.adequacy_coverage) == "no_decision_identified_in_knowledge_base":
                    status = FindingStatus.NO_ISSUE_IDENTIFIED
                    reasoning = "No Article 45 decision was identified for the destination in the configured knowledge base; this only means the Article 45 route was not identified and does not rule out an Article 46 or 49 route."
                else:
                    status = FindingStatus.POTENTIAL_RISK
                    reasoning = "An adequacy decision or scope-limited coverage is identified or reported. Verify the decision is current and covers this recipient, sector, and data flow before relying on Article 45."
                    missing.append("Evidence that this recipient and transfer are within the current adequacy decision's scope.")
            elif rule_id == "article_46":
                if mechanism is TransferMechanism.ADEQUACY_DECISION:
                    status = FindingStatus.NO_ISSUE_IDENTIFIED
                    reasoning = "The questionnaire reports reliance on an adequacy decision, so Article 46 is not the reported route. The Article 45 scope still requires verification."
                elif mechanism is TransferMechanism.NONE_IDENTIFIED:
                    status = FindingStatus.UNKNOWN
                    reasoning = "No Article 46 safeguard is identified, but another Chapter V route may apply; no conclusion about transfer validity follows."
                    missing.append("Identify whether an Article 46 safeguard is used and provide the relevant instrument and supporting assessment.")
                elif mechanism is TransferMechanism.UNKNOWN:
                    missing.append("Whether an Article 46 safeguard is relied upon, and the supporting terms and evidence.")
                    reasoning = "The transfer mechanism is unknown; Article 46 cannot be assessed."
                else:
                    status = FindingStatus.POTENTIAL_RISK
                    reasoning = f"The questionnaire reports {mechanism.value}; the specific Article 46 mechanism, enforceable rights, effective remedies, and any required transfer assessment or approval need verification."
                    missing.append("Applicable safeguard instrument, parties and scope, enforceability, effective remedies, and supporting transfer assessment where applicable.")
            elif rule_id == "article_47":
                if mechanism is TransferMechanism.BINDING_CORPORATE_RULES:
                    status = FindingStatus.POTENTIAL_RISK
                    reasoning = "BCRs are reported as the route; verify competent supervisory authority approval and all Article 47 requirements."
                    missing.append("Approved BCR text, approval details, covered entities and processing, and enforceable data-subject rights.")
                else:
                    status = FindingStatus.NO_ISSUE_IDENTIFIED
                    reasoning = "BCRs are not identified as the reported route for this transfer. This does not assess any alternative route."
            elif rule_id == "article_48":
                missing.append("Whether a third-country court or administrative decision has required disclosure and whether an applicable international agreement exists.")
                reasoning = "No questionnaire facts address third-country public-authority disclosure demands, so Article 48 cannot be screened."
            elif rule_id == "article_49":
                if mechanism is TransferMechanism.DEROGATION:
                    status = FindingStatus.POTENTIAL_RISK
                    reasoning = "A derogation is reported as the transfer route. Article 49 grounds are specific and limited; verify the precise ground and all conditions rather than treating a derogation as a general transfer mechanism."
                    missing.append("Facts and documentation establishing the applicable Article 49 ground, necessity, safeguards, and any required data-subject information.")
                else:
                    status = FindingStatus.NO_ISSUE_IDENTIFIED
                    reasoning = "No Article 49 derogation is reported as the transfer route; no derogation-specific issue is identified from these facts."

    return LegalFinding(
        rule_id=rule_id,
        provision=rule["provision"],
        title=rule["title"],
        status=status,
        triggering_facts=triggers,
        reasoning=reasoning,
        missing_evidence=list(dict.fromkeys(missing)),
        legal_reference=rule["requirement"],
        source_url=source_url,
        source_version=source_version,
        rule_version=rules_version,
    )


def evaluate_legal_rules(
    assessment: AssessmentCreate,
    facts: Optional[LegalFacts] = None,
    transfer_assessment: Optional[TransferAssessmentResult] = None,
    rules_path: Union[str, Path] = DEFAULT_RULES_PATH,
) -> LegalRulesResult:
    """Evaluate supported GDPR provisions without certifying compliance.

    Missing documents and unknown questionnaire values are treated as evidence
    gaps. A confirmed issue is emitted only where explicit supplied facts state
    that a required condition is absent (Article 9, 28, 32, or 35).
    """

    rules_data = _load_rules(rules_path)
    facts = facts or LegalFacts()
    findings: List[LegalFinding] = []
    for rule in rules_data["rules"]:
        source = rules_data["sources"].get(rule["source_id"])
        if source is None:
            raise LegalRulesError(f"Missing source '{rule['source_id']}' for rule '{rule['id']}'.")
        findings.append(_evaluate_rule(
            rule=rule,
            assessment=assessment,
            facts=facts,
            transfer=transfer_assessment,
            source_url=source["url"],
            source_version=source["version"],
            rules_version=rules_data["rules_version"],
        ))
    return LegalRulesResult(
        findings=findings,
        source_version=rules_data["source_version"],
        rules_version=rules_data["rules_version"],
        limitations=[
            "This deterministic screening does not provide legal advice or certify GDPR compliance.",
            "Questionnaire answers and supplemental legal facts are not independently verified.",
            "A missing document is an evidence gap and is not, by itself, treated as a confirmed GDPR violation.",
            "Rules and legal sources must be reviewed and updated by qualified personnel as laws, decisions, and guidance change.",
        ],
    )
