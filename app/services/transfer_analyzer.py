"""Rule-based screening for GDPR Chapter V transfer criteria.

This module identifies facts and candidate legal routes. It does not decide
whether processing is lawful, a transfer mechanism is valid, or safeguards are
adequate. Country scope and adequacy data are read from a versioned JSON file.
"""

import json
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.assessment import AssessmentCreate
from app.schemas.vendor import GDPRRole, KnowledgeStatus

DEFAULT_RULES_PATH = Path(__file__).resolve().parents[1] / "knowledge_base" / "transfer_rules.json"


class TransferRulesError(RuntimeError):
    """Raised when transfer rules cannot be loaded or are structurally invalid."""


class TransferStatus(str, Enum):
    TRANSFER_INDICATED = "transfer_indicated"
    NO_TRANSFER_INDICATED = "no_transfer_indicated"
    INDETERMINATE = "indeterminate"


class AdequacyStatus(str, Enum):
    COUNTRYWIDE_DECISION_IDENTIFIED = "countrywide_decision_identified"
    CONDITIONAL_SCOPE_REQUIRES_VERIFICATION = "conditional_scope_requires_verification"
    CONDITIONAL_SCOPE_REPORTED_COVERED = "conditional_scope_reported_covered"
    CONDITIONAL_SCOPE_REPORTED_NOT_COVERED = "conditional_scope_reported_not_covered"
    NO_DECISION_IDENTIFIED_IN_KNOWLEDGE_BASE = "no_decision_identified_in_knowledge_base"
    DESTINATION_UNKNOWN = "destination_unknown"


class TransferContext(BaseModel):
    """Facts needed to apply each EDPB transfer criterion to this arrangement.

    Supply the exporter GDPR status and whether it discloses/makes data
    available. A vendor's country or Article 3 status alone is not enough.
    """

    model_config = ConfigDict(extra="forbid")

    exporter_subject_to_gdpr: KnowledgeStatus = KnowledgeStatus.UNKNOWN
    personal_data_made_available: KnowledgeStatus = KnowledgeStatus.UNKNOWN
    recipient_subject_to_gdpr_article_3: KnowledgeStatus = KnowledgeStatus.UNKNOWN


class LegalReference(BaseModel):
    provision: str
    source_url: str
    relevance: str


class CandidateMechanism(BaseModel):
    name: str
    provision: str
    applicability_note: str


class OnwardTransfer(BaseModel):
    recipient: str
    locations: List[str] = Field(default_factory=list)
    location_status: str


class TransferAssessmentResult(BaseModel):
    status: TransferStatus
    destination_country: Optional[str]
    exporter_role: GDPRRole
    importer_role: GDPRRole
    recipient_subject_to_gdpr_article_3: KnowledgeStatus
    adequacy_coverage: AdequacyStatus
    adequacy_scope: Optional[str]
    possible_article_46_mechanisms: List[CandidateMechanism]
    onward_transfers: List[OnwardTransfer]
    relevant_legal_provisions: List[LegalReference]
    reasoning: List[str]
    missing_information: List[str]
    human_review_issues: List[str]
    rules_version: str
    rules_last_verified: str


def _load_rules(path: Union[str, Path]) -> Dict[str, Any]:
    """Load and minimally validate the external, versioned rule dataset."""

    try:
        with Path(path).open(encoding="utf-8") as file:
            data = json.load(file)
    except (OSError, json.JSONDecodeError) as exc:
        raise TransferRulesError(f"Unable to load transfer rules from {path}: {exc}") from exc
    required = {"schema_version", "knowledge_base_version", "last_verified", "sources", "eu_eea_jurisdictions", "adequacy_decisions", "article_46_mechanisms"}
    missing = required.difference(data)
    if missing:
        raise TransferRulesError(f"Transfer rules are missing required keys: {', '.join(sorted(missing))}")
    return data


def _normalise(value: Optional[str]) -> str:
    return " ".join((value or "").casefold().replace(".", "").split())


def _find_country_entry(value: Optional[str], entries: List[Dict[str, Any]], name_key: str) -> Optional[Dict[str, Any]]:
    key = _normalise(value)
    if not key:
        return None
    for entry in entries:
        if key == _normalise(entry[name_key]) or any(key == _normalise(alias) for alias in entry.get("aliases", [])):
            return entry
    return None


def _pick_country(*values: Optional[str]) -> Optional[str]:
    return next((value for value in values if value and value.strip()), None)


def _adequacy(
    destination: Optional[str], reported_coverage: Optional[KnowledgeStatus], rules: Dict[str, Any]
) -> tuple[AdequacyStatus, Optional[str]]:
    if not destination:
        return AdequacyStatus.DESTINATION_UNKNOWN, None
    entry = _find_country_entry(destination, rules["adequacy_decisions"], "destination")
    if entry is None:
        return AdequacyStatus.NO_DECISION_IDENTIFIED_IN_KNOWLEDGE_BASE, None
    scope = entry["scope"]
    if scope == "countrywide":
        return AdequacyStatus.COUNTRYWIDE_DECISION_IDENTIFIED, scope
    if reported_coverage is KnowledgeStatus.YES:
        return AdequacyStatus.CONDITIONAL_SCOPE_REPORTED_COVERED, scope
    if reported_coverage is KnowledgeStatus.NO:
        return AdequacyStatus.CONDITIONAL_SCOPE_REPORTED_NOT_COVERED, scope
    return AdequacyStatus.CONDITIONAL_SCOPE_REQUIRES_VERIFICATION, scope


def _build_onward_transfers(assessment: AssessmentCreate) -> List[OnwardTransfer]:
    """List named subprocessors without assuming their location or role."""

    names = list(dict.fromkeys([
        *assessment.subprocessors,
        *(assessment.vendor_questionnaire.subprocessors if assessment.vendor_questionnaire else []),
    ]))
    locations = list(dict.fromkeys([*assessment.storage_locations, *assessment.remote_access_locations]))
    return [
        OnwardTransfer(
            recipient=name,
            locations=locations if locations else [],
            location_status=("reported_locations_need_party_mapping" if locations else "unknown"),
        )
        for name in names
    ]


def analyze_transfer(
    assessment: AssessmentCreate,
    context: Optional[TransferContext] = None,
    rules_path: Union[str, Path] = DEFAULT_RULES_PATH,
) -> TransferAssessmentResult:
    """Apply explicit transfer criteria and return traceable screening output.

    The EDPB criteria are treated as cumulative. Explicit ``no`` on a criterion
    rules out the Chapter V transfer for this described route; unknown facts
    result in an indeterminate status. Article 3 applicability of the importer
    is reported but does not negate an otherwise indicated transfer.
    """

    context = context or TransferContext()
    rules = _load_rules(rules_path)
    exporter_role = assessment.organisation_role
    importer_role = (
        assessment.vendor_questionnaire.gdpr_role
        if assessment.vendor_questionnaire and assessment.vendor_questionnaire.gdpr_role is not GDPRRole.UNKNOWN
        else assessment.vendor_role
    )
    destination = _pick_country(
        assessment.importer_country,
        assessment.vendor_questionnaire.country_of_establishment if assessment.vendor_questionnaire else None,
        assessment.destination_country,
    )
    eu_eea = rules["eu_eea_jurisdictions"]
    destination_is_eu_eea = _find_country_entry(destination, eu_eea, "name") is not None
    adequacy_status, adequacy_scope = _adequacy(destination, assessment.adequacy_framework_coverage, rules)

    missing: List[str] = []
    review: List[str] = []
    reasoning: List[str] = []

    if not destination:
        missing.append("Importer/destination country is not identified.")
    if context.exporter_subject_to_gdpr is KnowledgeStatus.UNKNOWN:
        missing.append("Whether the exporter is subject to the GDPR for this processing is unknown.")
    if exporter_role is GDPRRole.UNKNOWN:
        missing.append("The exporter's GDPR role is unknown; confirm whether it acts as controller, joint controller, or processor.")
    if context.personal_data_made_available is KnowledgeStatus.UNKNOWN:
        missing.append("Whether personal data is disclosed or otherwise made available to a separate recipient is unknown.")
    if importer_role is GDPRRole.UNKNOWN:
        missing.append("The recipient's role is unknown; confirm whether it is a controller, joint controller, or processor.")
    else:
        reasoning.append(f"The recipient is reported as a {importer_role.value}; confirm that this is the legal entity receiving or being given access to the data.")
    if exporter_role is not GDPRRole.UNKNOWN:
        reasoning.append(f"The exporter is reported as a {exporter_role.value} for the processing.")

    definite_no = (
        context.exporter_subject_to_gdpr is KnowledgeStatus.NO
        or context.personal_data_made_available is KnowledgeStatus.NO
        or destination_is_eu_eea
    )
    all_criteria_yes = (
        context.exporter_subject_to_gdpr is KnowledgeStatus.YES
        and exporter_role is not GDPRRole.UNKNOWN
        and context.personal_data_made_available is KnowledgeStatus.YES
        and importer_role is not GDPRRole.UNKNOWN
        and destination is not None
        and not destination_is_eu_eea
    )

    if destination_is_eu_eea:
        reasoning.append(f"The identified recipient destination ({destination}) is listed as EU/EEA in the configured knowledge base, so the third-country criterion is not met for this route.")
    elif context.personal_data_made_available is KnowledgeStatus.NO:
        reasoning.append("The supplied facts state that personal data is not disclosed or otherwise made available to another party, so the EDPB recipient criterion is not met.")
    elif context.exporter_subject_to_gdpr is KnowledgeStatus.NO:
        reasoning.append("The supplied facts state that the exporter is not subject to the GDPR for this processing, so the first EDPB criterion is not met.")
    elif all_criteria_yes:
        reasoning.append("The supplied facts meet all three cumulative EDPB criteria: exporter subject to GDPR, data made available to another party, and recipient in a third country.")
    else:
        reasoning.append("The available facts do not establish all three cumulative EDPB criteria; the transfer classification remains indeterminate.")

    if context.recipient_subject_to_gdpr_article_3 is KnowledgeStatus.YES:
        reasoning.append("The recipient is reported to be subject to GDPR Article 3. Under EDPB Guidelines 05/2021, that fact does not by itself remove Chapter V when the importer is in a third country.")
    elif context.recipient_subject_to_gdpr_article_3 is KnowledgeStatus.UNKNOWN:
        reasoning.append("The recipient's own Article 3 status is not established; it is recorded separately and does not determine the importer-location criterion.")

    status = (
        TransferStatus.NO_TRANSFER_INDICATED if definite_no
        else TransferStatus.TRANSFER_INDICATED if all_criteria_yes
        else TransferStatus.INDETERMINATE
    )

    if status is TransferStatus.TRANSFER_INDICATED:
        if adequacy_status is AdequacyStatus.NO_DECISION_IDENTIFIED_IN_KNOWLEDGE_BASE:
            reasoning.append("No adequacy decision for this destination was identified in the configured knowledge base; this is not a conclusion that no decision exists if the dataset is stale or incomplete.")
        elif adequacy_status is AdequacyStatus.COUNTRYWIDE_DECISION_IDENTIFIED:
            reasoning.append("The knowledge base identifies a countrywide adequacy decision for this destination. Confirm the decision remains in force and covers this processing before relying on it.")
        elif adequacy_status is AdequacyStatus.CONDITIONAL_SCOPE_REQUIRES_VERIFICATION:
            reasoning.append("The knowledge base identifies only scope-limited adequacy coverage; determine and verify whether this recipient and data flow fall within it.")
        elif adequacy_status is AdequacyStatus.CONDITIONAL_SCOPE_REPORTED_COVERED:
            reasoning.append("The questionnaire reports coverage of the destination's scope-limited adequacy framework; verify the recipient's eligibility and current status before relying on it.")
        elif adequacy_status is AdequacyStatus.CONDITIONAL_SCOPE_REPORTED_NOT_COVERED:
            reasoning.append("The questionnaire reports that the recipient is outside the destination's scope-limited adequacy framework.")

    if assessment.subprocessors or (assessment.vendor_questionnaire and assessment.vendor_questionnaire.subprocessors):
        reasoning.append("Named subprocessors are listed as possible onward recipients. Their legal entities, countries, access, and transfer routes require verification.")
        review.append("Map each subprocessor to its legal entity, processing role, locations, remote access, and onward transfer mechanism.")
    if assessment.storage_locations or assessment.remote_access_locations:
        review.append("Storage and remote-access locations are reported, but location alone does not establish a Chapter V transfer; identify the recipient entity for each access path.")

    if status is TransferStatus.INDETERMINATE:
        review.append("Obtain missing facts for each cumulative transfer criterion before deciding whether Chapter V applies.")
    if adequacy_status in {
        AdequacyStatus.CONDITIONAL_SCOPE_REQUIRES_VERIFICATION,
        AdequacyStatus.CONDITIONAL_SCOPE_REPORTED_COVERED,
    } and status is not TransferStatus.NO_TRANSFER_INDICATED:
        review.append("Verify the applicable adequacy decision's sector, entity, and processing scope against current Commission records.")
    elif adequacy_status is AdequacyStatus.COUNTRYWIDE_DECISION_IDENTIFIED and status is not TransferStatus.NO_TRANSFER_INDICATED:
        review.append("Verify that the destination adequacy decision remains in force and covers the recipient, data, and transfer at issue.")

    if assessment.transfer_mechanism.value == "standard_contractual_clauses" and assessment.scc_status.value != "available":
        review.append("The questionnaire names SCCs but does not report available SCC documentation; verify executed module, parties, annexes, and any required transfer assessment.")
    if assessment.transfer_impact_assessment_status.value in {"unknown", "requested"} and status is TransferStatus.TRANSFER_INDICATED:
        review.append("Confirm whether a transfer assessment is required and documented for the selected route; this analyzer does not determine sufficiency.")

    source_by_id = {source["id"]: source for source in rules["sources"]}
    relevant = [
        LegalReference(provision="GDPR Article 3", source_url=source_by_id["gdpr_eur_lex"]["url"], relevance="Territorial scope; exporter applicability and the recipient's separately reported territorial scope."),
        LegalReference(provision="GDPR Article 44", source_url=source_by_id["gdpr_eur_lex"]["url"], relevance="General principle governing transfers to third countries or international organisations."),
        LegalReference(provision="EDPB Guidelines 05/2021 v2.0", source_url=source_by_id["edpb_guidelines_05_2021_v2"]["url"], relevance="Three cumulative criteria used for this transfer screening."),
        LegalReference(provision="GDPR Article 45", source_url=source_by_id["gdpr_eur_lex"]["url"], relevance="Adequacy-decision route; destination scope is looked up in the versioned knowledge base."),
        LegalReference(provision="GDPR Article 46", source_url=source_by_id["gdpr_eur_lex"]["url"], relevance="Possible appropriate safeguards where no applicable Article 45 adequacy decision is relied upon."),
    ]
    candidate_mechanisms = [
        CandidateMechanism(name=rule["name"], provision=rule["reference"], applicability_note="Potential Article 46 route only; applicability, required approvals, enforceability, and documentation need case-specific verification.")
        for rule in rules["article_46_mechanisms"]
    ] if status is not TransferStatus.NO_TRANSFER_INDICATED else []

    return TransferAssessmentResult(
        status=status,
        destination_country=destination,
        exporter_role=exporter_role,
        importer_role=importer_role,
        recipient_subject_to_gdpr_article_3=context.recipient_subject_to_gdpr_article_3,
        adequacy_coverage=adequacy_status,
        adequacy_scope=adequacy_scope,
        possible_article_46_mechanisms=candidate_mechanisms,
        onward_transfers=_build_onward_transfers(assessment),
        relevant_legal_provisions=relevant,
        reasoning=reasoning,
        missing_information=missing,
        human_review_issues=review,
        rules_version=rules["knowledge_base_version"],
        rules_last_verified=rules["last_verified"],
    )
