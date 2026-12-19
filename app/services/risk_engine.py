"""Configurable, explainable vendor and cross-border transfer risk scoring.

This module separates inherent exposure, residual technical/privacy risk, legal
uncertainty, and assessment uncertainty. A score is not a GDPR permissibility
finding, probability of harm, or country rating.
"""

import json
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from pydantic import BaseModel, ConfigDict

from app.schemas.assessment import AssessmentCreate, DocumentStatus, TransferMechanism
from app.schemas.vendor import KnowledgeStatus
from app.services.safeguards_analyzer import SafeguardFacts, SafeguardStatus, assess_safeguards
from app.services.transfer_analyzer import AdequacyStatus, TransferAssessmentResult, TransferStatus

DEFAULT_RISK_FACTORS_PATH = Path(__file__).resolve().parents[1] / "knowledge_base" / "risk_factors.json"


class RiskCategory(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class DataSensitivity(str, Enum):
    UNKNOWN = "unknown"
    LOW = "low"
    MODERATE = "moderate"
    SENSITIVE = "sensitive"
    SPECIAL_CATEGORY = "special_category"
    CRIMINAL_OFFENCE = "criminal_offence"


class DataVolume(str, Enum):
    UNKNOWN = "unknown"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    VERY_HIGH = "very_high"


class RetentionProfile(str, Enum):
    UNKNOWN = "unknown"
    JUSTIFIED = "justified"
    DEFINED_BUT_LONG = "defined_but_long"
    INDEFINITE_OR_UNBOUNDED = "indefinite_or_unbounded"


class GovernmentAccessRisk(str, Enum):
    UNKNOWN = "unknown"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class RiskEngineError(RuntimeError):
    """Raised when scoring configuration cannot be read or validated."""


class RiskContext(BaseModel):
    """Optional assessment inputs absent from the core questionnaire.

    Data volume, retention quality, minimisation opportunity, and government
    access exposure are not inferred from country names or vague free text.
    """

    model_config = ConfigDict(extra="forbid")

    data_sensitivity: DataSensitivity = DataSensitivity.UNKNOWN
    data_volume: DataVolume = DataVolume.UNKNOWN
    data_minimisation_opportunity: KnowledgeStatus = KnowledgeStatus.UNKNOWN
    retention_profile: RetentionProfile = RetentionProfile.UNKNOWN
    government_access_risk: GovernmentAccessRisk = GovernmentAccessRisk.UNKNOWN
    government_access_assessment_complete: KnowledgeStatus = KnowledgeStatus.UNKNOWN


class ContributingFactor(BaseModel):
    factor_id: str
    label: str
    points: int
    explanation: str


class RiskScore(BaseModel):
    score: int
    category: RiskCategory
    factors: List[ContributingFactor]


class DestinationContext(BaseModel):
    countries_or_locations: List[str]
    direct_country_points: int
    explanation: str


class RiskAssessmentResult(BaseModel):
    inherent_risk: RiskScore
    residual_risk: RiskScore
    legal_uncertainty: RiskScore
    assessment_uncertainty: RiskScore
    destination_context: DestinationContext
    recommendations: List[str]
    assessment_limitations: List[str]
    model_version: str
    methodology: str


def _load_factors(path: Union[str, Path]) -> Dict[str, Any]:
    try:
        with Path(path).open(encoding="utf-8") as file:
            data = json.load(file)
    except (OSError, json.JSONDecodeError) as exc:
        raise RiskEngineError(f"Unable to load risk factors from {path}: {exc}") from exc
    required = {
        "schema_version", "model_version", "methodology", "score_bands", "inherent",
        "residual_adjustments", "legal_uncertainty", "assessment_uncertainty",
        "destination_policy", "maximum_score", "mitigation_credit_limit",
    }
    missing = required.difference(data) if isinstance(data, dict) else required
    if missing:
        raise RiskEngineError(f"Risk factors are missing required keys: {', '.join(sorted(missing))}")
    bands = data["score_bands"]
    if not bands or bands[0]["minimum"] != 0 or bands[-1]["maximum"] != data["maximum_score"]:
        raise RiskEngineError("Risk score bands must cover the configured score range.")
    return data


def _enum_value(value: Any) -> str:
    return value.value if isinstance(value, Enum) else str(value)


def _score_category(score: int, config: Dict[str, Any]) -> RiskCategory:
    for band in config["score_bands"]:
        if band["minimum"] <= score <= band["maximum"]:
            return RiskCategory(band["category"])
    raise RiskEngineError(f"Score {score} is not covered by configured score bands.")


def _factor(factor_id: str, label: str, points: int, explanation: str) -> ContributingFactor:
    return ContributingFactor(factor_id=factor_id, label=label, points=points, explanation=explanation)


def _sum_factors(factors: List[ContributingFactor], config: Dict[str, Any]) -> RiskScore:
    score = max(0, min(config["maximum_score"], sum(item.points for item in factors)))
    return RiskScore(score=score, category=_score_category(score, config), factors=factors)


def _subprocessor_count(assessment: AssessmentCreate) -> tuple[int, bool]:
    vendor = assessment.vendor_questionnaire
    names = list(dict.fromkeys([
        *assessment.subprocessors,
        *(vendor.subprocessors if vendor else []),
    ]))
    if names:
        return len(names), False
    if vendor and vendor.uses_subprocessors is KnowledgeStatus.NO:
        return 0, False
    return 0, bool(
        vendor is None
        or vendor.uses_subprocessors in {KnowledgeStatus.UNKNOWN, KnowledgeStatus.YES}
    )


def _document_status(assessment: AssessmentCreate, name: str) -> DocumentStatus:
    value = getattr(assessment.evidence, name)
    if value is not DocumentStatus.UNKNOWN:
        return value
    vendor = assessment.vendor_questionnaire
    if vendor is not None:
        vendor_field = {
            "dpa": "dpa_available",
            "scc_documentation": "scc_documentation_available",
            "vendor_privacy_policy": "privacy_policy_available",
            "subprocessor_list": "subprocessor_list_available",
            "security_documentation": "security_documentation_available",
        }[name]
        reported = getattr(vendor, vendor_field)
        return {
            KnowledgeStatus.YES: DocumentStatus.AVAILABLE,
            KnowledgeStatus.NO: DocumentStatus.NOT_AVAILABLE,
            KnowledgeStatus.UNKNOWN: DocumentStatus.UNKNOWN,
        }[reported]
    return value


def _transfer_route_factor(
    transfer: Optional[TransferAssessmentResult], config: Dict[str, Any]
) -> ContributingFactor:
    if transfer is None:
        return _factor("cross_border_route", "Cross-border route", 0, "No transfer analysis was supplied; transfer applicability is handled as uncertainty, not inferred from the destination name.")
    key = _enum_value(transfer.status)
    points = config["inherent"]["cross_border_route"].get(key, 0)
    if transfer.status is TransferStatus.TRANSFER_INDICATED:
        explanation = "A Chapter V route is indicated; this adds a modest exposure factor for additional legal and access-control edges, not a finding of illegality or a country rating."
    elif transfer.status is TransferStatus.NO_TRANSFER_INDICATED:
        explanation = "The supplied transfer screen does not indicate a Chapter V route for the assessed path."
    else:
        explanation = "Transfer status is indeterminate; no country-based inherent-risk points are added."
    return _factor("cross_border_route", "Cross-border route", points, explanation)


def assess_risk(
    assessment: AssessmentCreate,
    context: Optional[RiskContext] = None,
    transfer_assessment: Optional[TransferAssessmentResult] = None,
    safeguard_facts: Optional[SafeguardFacts] = None,
    risk_factors_path: Union[str, Path] = DEFAULT_RISK_FACTORS_PATH,
) -> RiskAssessmentResult:
    """Calculate transparent inherent, residual, and legal-uncertainty scores.

    Scores are additive rule outputs from a versioned JSON configuration. They
    describe screening priorities, not legal permissibility or probability of
    harm. A destination's country identity is deliberately assigned zero points.
    """

    config = _load_factors(risk_factors_path)
    context = context or RiskContext()
    factors = config["inherent"]
    inherent_factors: List[ContributingFactor] = []

    sensitivity = context.data_sensitivity
    if sensitivity is DataSensitivity.UNKNOWN and assessment.special_category_data is KnowledgeStatus.YES:
        sensitivity = DataSensitivity.SPECIAL_CATEGORY
        sensitivity_explanation = "Special-category processing is reported in the questionnaire."
    elif (
        assessment.special_category_data is KnowledgeStatus.YES
        and factors["data_sensitivity"][DataSensitivity.SPECIAL_CATEGORY.value]
        > factors["data_sensitivity"][sensitivity.value]
    ):
        sensitivity = DataSensitivity.SPECIAL_CATEGORY
        sensitivity_explanation = "The questionnaire reports special-category processing, so a lower assessor-supplied sensitivity band is not used."
    elif sensitivity is DataSensitivity.UNKNOWN:
        sensitivity_explanation = "Sensitivity is not classified; an explicit assessment is needed."
    else:
        sensitivity_explanation = f"Assessor-supplied sensitivity classification: {sensitivity.value}."
    inherent_factors.append(_factor(
        "data_sensitivity", "Data sensitivity", factors["data_sensitivity"][sensitivity.value], sensitivity_explanation
    ))

    volume = context.data_volume
    inherent_factors.append(_factor(
        "data_volume", "Data volume", factors["data_volume"][volume.value],
        "Data volume is not captured in the base questionnaire." if volume is DataVolume.UNKNOWN else f"Assessor-supplied data-volume band: {volume.value}.",
    ))

    minimise = context.data_minimisation_opportunity
    inherent_factors.append(_factor(
        "data_minimisation_opportunity", "Data-minimisation opportunity",
        factors["data_minimisation_opportunity"][_enum_value(minimise)],
        "Whether data can be reduced is unknown." if minimise is KnowledgeStatus.UNKNOWN else (
            "An opportunity to reduce data is reported; reducing scope can lower exposure." if minimise is KnowledgeStatus.YES
            else "No further data-minimisation opportunity is reported; this has not been independently verified."
        ),
    ))

    subprocessor_count, subprocessor_unknown = _subprocessor_count(assessment)
    count_profile = "unknown" if subprocessor_unknown else (
        "none" if subprocessor_count == 0 else "one" if subprocessor_count == 1
        else "two_to_five" if subprocessor_count <= 5 else "six_or_more"
    )
    subprocessor_points = factors["subprocessor_count"][count_profile]
    subprocessor_explanation = (
        "Subprocessor use/count is unknown." if subprocessor_unknown else
        "No subprocessors are reported." if subprocessor_count == 0 else
        f"{subprocessor_count} named subprocessors; count is a complexity proxy, not a country or compliance rating."
    )
    inherent_factors.append(_factor("subprocessor_complexity", "Subprocessor complexity", subprocessor_points, subprocessor_explanation))

    inherent_factors.append(_transfer_route_factor(transfer_assessment, config))
    destination = (
        transfer_assessment.destination_country if transfer_assessment and transfer_assessment.destination_country
        else assessment.importer_country or assessment.destination_country
    )
    locations = list(dict.fromkeys([
        *([destination] if destination else []), *assessment.storage_locations, *assessment.remote_access_locations,
    ]))
    inherent_score = _sum_factors(inherent_factors, config)

    # Keep residual mitigation adjustments from mutating the inherent-factor report.
    residual_factors = [item.model_copy(deep=True) for item in inherent_factors]
    residual_cfg = config["residual_adjustments"]
    for field_name, label in (
        ("encryption_in_transit", "Encryption in transit"),
        ("encryption_at_rest", "Encryption at rest"),
        ("pseudonymisation", "Pseudonymisation"),
        ("vendor_can_access_plaintext", "Vendor plaintext access"),
    ):
        value = _enum_value(getattr(assessment, field_name))
        key = "plaintext_access" if field_name == "vendor_can_access_plaintext" else field_name
        points = residual_cfg[key][value]
        if field_name == "vendor_can_access_plaintext":
            explanation = (
                "Vendor plaintext access is reported and adds residual exposure." if value == "yes" else
                "Vendor plaintext access is reported absent; this remains unverified." if value == "no" else
                "Vendor plaintext access is unknown; no positive or negative control credit is assumed."
            )
        elif value == "yes":
            explanation = "A safeguard is reported and receives only a limited, configured mitigation credit; its implementation and coverage are unverified."
        elif value == "no":
            explanation = "The safeguard is reported absent and adds exposure; risk-based context still matters."
        else:
            explanation = "The safeguard status is unknown; missing information is reflected in uncertainty, not treated as a confirmed failure."
        residual_factors.append(_factor(key, label, points, explanation))

    vendor = assessment.vendor_questionnaire
    subprocessor_plaintext = _enum_value(safeguard_facts.subprocessor_can_access_plaintext) if safeguard_facts else "unknown"
    if subprocessor_unknown:
        sp_plain_key = "unknown"
    elif subprocessor_plaintext in {"yes", "no"}:
        sp_plain_key = subprocessor_plaintext
    else:
        sp_plain_key = "unknown"
    residual_factors.append(_factor(
        "subprocessor_plaintext_access", "Subprocessor plaintext access",
        residual_cfg["subprocessor_plaintext_access"][sp_plain_key],
        "Subprocessor plaintext access is reported." if sp_plain_key == "yes" else "Subprocessor plaintext access is unknown or not independently verified." if sp_plain_key == "unknown" else "Subprocessor plaintext access is reported absent; verify the data path and key controls.",
    ))

    key_controlled = False
    if safeguard_facts and safeguard_facts.exporter_controls_encryption_keys is KnowledgeStatus.YES:
        key_controlled = True
    processing_needs_plaintext = (
        safeguard_facts.processing_requires_plaintext if safeguard_facts else KnowledgeStatus.UNKNOWN
    )
    exporter_keys_applicable = (
        assessment.encryption_at_rest is KnowledgeStatus.YES
        and key_controlled
        and processing_needs_plaintext is KnowledgeStatus.NO
    )
    key_points = residual_cfg["exporter_key_control_without_plaintext_need"]["applicable" if exporter_keys_applicable else "not_applicable"]
    residual_factors.append(_factor(
        "exporter_key_control", "Exporter-controlled keys and plaintext need", key_points,
        "Limited mitigation credit: exporter-controlled keys are reported and the service reportedly does not need plaintext." if exporter_keys_applicable else
        "No key-control mitigation credit: key custody or plaintext requirements are unknown, or the service requires readable data.",
    ))

    access_key = "present" if assessment.access_controls else "absent"
    residual_factors.append(_factor(
        "access_controls", "Access controls", residual_cfg["reported_access_controls"][access_key],
        "Access controls are described and receive limited credit, without configuration or operation testing." if access_key == "present" else "No access-control description was supplied; this adds a review signal, not a confirmed violation.",
    ))
    retention_key = context.retention_profile.value
    residual_factors.append(_factor(
        "retention_profile", "Retention profile", residual_cfg["retention_profile"][retention_key],
        "Retention profile is unknown." if retention_key == "unknown" else f"Assessor-supplied retention profile: {retention_key}; implementation is unverified.",
    ))
    government_key = context.government_access_risk.value
    residual_factors.append(_factor(
        "government_access_risk", "Government-access risk", residual_cfg["government_access_risk"][government_key],
        "Destination-specific government-access exposure is not assessed; no country-based point value is assigned." if government_key == "unknown" else f"Assessor-supplied government-access exposure band: {government_key}; this is not derived from country identity.",
    ))

    # Encryption and contract presence do not offset government-access uncertainty.
    max_credit = config["mitigation_credit_limit"]
    earned_credit = sum(max(0, -item.points) for item in residual_factors)
    if earned_credit > max_credit:
        excess = earned_credit - max_credit
        for item in reversed(residual_factors):
            if item.points < 0 and excess:
                reduction = min(-item.points, excess)
                item.points += reduction
                item.explanation += f" Mitigation credits are capped at {max_credit} points by model configuration."
                excess -= reduction
    residual_score = _sum_factors(residual_factors, config)

    legal_cfg = config["legal_uncertainty"]
    legal_factors: List[ContributingFactor] = []

    def add_legal(factor_id: str, label: str, points: int, explanation: str) -> None:
        legal_factors.append(_factor(factor_id, label, points, explanation))

    if transfer_assessment is None:
        add_legal("transfer_assessment", "Transfer screening", legal_cfg["no_transfer_assessment"], "No transfer analyzer result was supplied; this increases route uncertainty, not technical risk or violation status.")
    elif transfer_assessment.status is TransferStatus.INDETERMINATE:
        add_legal("transfer_assessment", "Transfer screening", legal_cfg["transfer_indeterminate"], "Transfer classification is indeterminate because necessary route facts are unresolved.")
    elif transfer_assessment.status is TransferStatus.TRANSFER_INDICATED:
        mechanism = assessment.transfer_mechanism
        if mechanism.value == "unknown":
            add_legal("transfer_mechanism", "Transfer mechanism", legal_cfg["mechanism_unknown"], "A transfer is indicated, but the mechanism is unknown.")
        elif mechanism.value == "none_identified":
            add_legal("transfer_mechanism", "Transfer mechanism", legal_cfg["mechanism_none_identified"], "A transfer is indicated and no mechanism is identified in the questionnaire; this is uncertainty, not a legal finding.")
        else:
            add_legal("transfer_mechanism", "Transfer mechanism", legal_cfg["mechanism_reported_unverified"], f"The questionnaire reports {mechanism.value}; legal applicability and evidence are not scored as validated.")
        if transfer_assessment.adequacy_coverage in {
            AdequacyStatus.CONDITIONAL_SCOPE_REQUIRES_VERIFICATION,
            AdequacyStatus.CONDITIONAL_SCOPE_REPORTED_COVERED,
        }:
            add_legal("adequacy_scope", "Adequacy scope", legal_cfg["conditional_adequacy_scope"], "Adequacy coverage is conditional and recipient eligibility requires verification.")
        elif transfer_assessment.adequacy_coverage is AdequacyStatus.COUNTRYWIDE_DECISION_IDENTIFIED:
            add_legal("adequacy_scope", "Adequacy scope", legal_cfg["adequacy_decision_scope_review"], "An adequacy decision is identified; current applicability and scope still require review.")
        if mechanism.value == "standard_contractual_clauses" and assessment.scc_status is not DocumentStatus.AVAILABLE:
            add_legal("scc_documentation", "SCC documentation", legal_cfg["scc_documentation_missing_or_unknown"], "SCC route is reported but supporting documentation is not reported as available.")
        if mechanism.value == "standard_contractual_clauses" and assessment.transfer_impact_assessment_status is not DocumentStatus.AVAILABLE:
            add_legal("transfer_impact_assessment", "Transfer impact assessment", legal_cfg["tia_missing_or_unknown"], "A transfer assessment is not reported as available; the engine does not decide when one is legally required.")
    if transfer_assessment is None or transfer_assessment.status is TransferStatus.INDETERMINATE:
        if assessment.transfer_mechanism.value == "unknown":
            add_legal("transfer_mechanism", "Transfer mechanism", legal_cfg["mechanism_unknown"], "The mechanism field is unknown; no validity conclusion is drawn.")

    for field, factor_id, label, config_key in (
        ("dpa", "dpa_evidence", "Processor contract evidence", "dpa_missing_or_unknown"),
        ("vendor_privacy_policy", "privacy_policy_evidence", "Vendor transparency evidence", "privacy_policy_missing_or_unknown"),
        ("subprocessor_list", "subprocessor_evidence", "Subprocessor transparency evidence", "subprocessor_list_missing_or_unknown"),
    ):
        if _document_status(assessment, field) is not DocumentStatus.AVAILABLE:
            add_legal(factor_id, label, legal_cfg[config_key], f"{label} is not reported as available; absence of evidence is uncertainty, not proof of non-compliance.")

    if context.government_access_assessment_complete is KnowledgeStatus.NO:
        add_legal("government_access_review", "Government-access review", legal_cfg["government_access_review_not_done"], "The destination-specific legal and practical access assessment is reported not completed.")
    elif context.government_access_assessment_complete is KnowledgeStatus.UNKNOWN:
        add_legal("government_access_review", "Government-access review", legal_cfg["government_access_review_missing"], "No completed government-access assessment is established.")

    uncertainty_cfg = config["assessment_uncertainty"]
    uncertainty_factors: List[ContributingFactor] = []
    if sensitivity is DataSensitivity.UNKNOWN:
        uncertainty_factors.append(_factor("sensitivity_unknown", "Sensitivity classification", uncertainty_cfg["data_sensitivity_unknown"], "Data sensitivity remains unclassified."))
    if context.data_volume is DataVolume.UNKNOWN:
        uncertainty_factors.append(_factor("volume_unknown", "Data volume", uncertainty_cfg["data_volume_unknown"], "Data volume is not captured in the base questionnaire."))
    if context.data_minimisation_opportunity is KnowledgeStatus.UNKNOWN:
        uncertainty_factors.append(_factor("minimisation_unknown", "Data-minimisation opportunity", uncertainty_cfg["data_minimisation_opportunity_unknown"], "Potential to reduce data scope has not been assessed."))
    if subprocessor_unknown:
        uncertainty_factors.append(_factor("subprocessor_count_unknown", "Subprocessor inventory", uncertainty_cfg["subprocessor_count_unknown"], "Subprocessor use or count is unknown."))
    if assessment.vendor_can_access_plaintext is KnowledgeStatus.UNKNOWN:
        uncertainty_factors.append(_factor("plaintext_access_unknown", "Plaintext access", uncertainty_cfg["plaintext_access_unknown"], "Vendor plaintext access is unknown."))
    if assessment.evidence.security_documentation is not DocumentStatus.AVAILABLE and not (assessment.vendor_questionnaire and assessment.vendor_questionnaire.security_documentation_available is KnowledgeStatus.YES):
        uncertainty_factors.append(_factor("security_documentation", "Security evidence", uncertainty_cfg["security_documentation_missing_or_unknown"], "Security documentation is not reported available."))
    if context.retention_profile is RetentionProfile.UNKNOWN:
        uncertainty_factors.append(_factor("retention_profile_unknown", "Retention assessment", uncertainty_cfg["retention_profile_unknown"], "Retention suitability has not been classified."))
    if not assessment.retention_period:
        uncertainty_factors.append(_factor("retention_period_missing", "Retention period", uncertainty_cfg["retention_period_missing"], "No retention period or criteria were provided."))
    safeguards = assess_safeguards(assessment, safeguard_facts)
    safeguard_uncertainty = {
        SafeguardStatus.INSUFFICIENT_INFORMATION: "security_safeguard_status_insufficient_information",
        SafeguardStatus.REVIEW_REQUIRED: "security_safeguard_status_review_required",
        SafeguardStatus.ELEVATED_RESIDUAL_RISK: "security_safeguard_status_elevated_residual_risk",
    }.get(safeguards.status)
    if safeguard_uncertainty:
        uncertainty_factors.append(_factor("safeguards_assessment", "Safeguards assessment", uncertainty_cfg[safeguard_uncertainty], f"Safeguards analyzer status is {safeguards.status.value}; score does not treat the status as a legal finding."))
    uncertainty_score = _sum_factors(uncertainty_factors, config)
    legal_score = _sum_factors(legal_factors, config)

    recommendations = [
        "Use the factor explanations to prioritise evidence collection and risk treatment; do not interpret a score as a GDPR compliance result.",
        "Document data sensitivity, approximate volume, purpose-specific minimisation opportunities, and the basis for retention.",
    ]
    if residual_score.category in {RiskCategory.HIGH, RiskCategory.CRITICAL}:
        recommendations.append("Prioritise a documented threat model and technical review of plaintext access, key custody, privileged access, and subprocessor paths.")
    if legal_score.category in {RiskCategory.HIGH, RiskCategory.CRITICAL}:
        recommendations.append("Resolve transfer mechanism, scope, contractual evidence, and destination-specific government-access assessment with qualified privacy counsel.")
    if context.data_minimisation_opportunity is KnowledgeStatus.YES:
        recommendations.append("Reduce the data categories, records, fields, access duration, or processing operations to the minimum needed for the service.")
    if assessment.vendor_can_access_plaintext is KnowledgeStatus.YES:
        recommendations.append("Where the service permits, redesign processing so the vendor receives only ciphertext or minimized/pseudonymised data; if plaintext is necessary, strengthen access controls and review transfer-specific supplementary measures.")
    if subprocessor_count or subprocessor_unknown:
        recommendations.append("Maintain a current subprocessor inventory with roles, locations, access, contracts, and onward-transfer details.")

    limitations = [
        "Country identity and non-EEA status add zero direct risk points; destination-specific facts are reviewed separately.",
        "Risk categories and point weights are configurable screening choices, not statistically calibrated probabilities or legal thresholds.",
        "Missing facts increase uncertainty or appear as limitations; they do not establish a confirmed violation.",
        "Reported controls, certifications, transfer mechanisms, and adequacy coverage are not independently validated.",
        "Legal permissibility is assessed separately by the transfer analyzer and legal rules engine; these risk scores do not override those outputs.",
    ]
    if safeguards.status is SafeguardStatus.INSUFFICIENT_INFORMATION:
        limitations.extend(safeguards.residual_risks[:5])

    destination_explanation = config["destination_policy"]["explanation"]
    return RiskAssessmentResult(
        inherent_risk=inherent_score,
        residual_risk=residual_score,
        legal_uncertainty=legal_score,
        assessment_uncertainty=uncertainty_score,
        destination_context=DestinationContext(
            countries_or_locations=locations,
            direct_country_points=config["destination_policy"]["country_identity_points"],
            explanation=destination_explanation,
        ),
        recommendations=list(dict.fromkeys(recommendations)),
        assessment_limitations=list(dict.fromkeys(limitations)),
        model_version=config["model_version"],
        methodology=config["methodology"],
    )
