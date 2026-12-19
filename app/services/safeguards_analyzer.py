"""Assess reported technical and organisational safeguards and residual risks.

The assessment is deterministic and evidence-aware. It distinguishes data
protection in transit/storage from access to plaintext by the vendor, its
subprocessors, or public authorities. It does not certify safeguards or a
transfer mechanism.
"""

from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.assessment import AssessmentCreate
from app.schemas.vendor import KnowledgeStatus


class SafeguardStatus(str, Enum):
    INSUFFICIENT_INFORMATION = "insufficient_information"
    ELEVATED_RESIDUAL_RISK = "elevated_residual_risk"
    REVIEW_REQUIRED = "review_required"
    CONTROLS_REPORTED_REQUIRES_VALIDATION = "controls_reported_requires_validation"


class SafeguardFacts(BaseModel):
    """Optional facts not captured in the base questionnaire.

    These values are reported assertions. Provide unknown or omit a fact rather
    than treating absent evidence as a negative fact.
    """

    model_config = ConfigDict(extra="forbid")

    exporter_controls_encryption_keys: KnowledgeStatus = KnowledgeStatus.UNKNOWN
    processing_requires_plaintext: KnowledgeStatus = KnowledgeStatus.UNKNOWN
    anonymisation_claimed: KnowledgeStatus = KnowledgeStatus.UNKNOWN
    anonymisation_independently_validated: KnowledgeStatus = KnowledgeStatus.UNKNOWN
    subprocessor_can_access_plaintext: KnowledgeStatus = KnowledgeStatus.UNKNOWN
    third_country_government_access_assessed: KnowledgeStatus = KnowledgeStatus.UNKNOWN
    supplementary_measures_reviewed: KnowledgeStatus = KnowledgeStatus.UNKNOWN
    supplementary_measures: List[str] = Field(default_factory=list, max_length=100)


class LegalReference(BaseModel):
    provision: str
    source: str
    source_url: str
    relevance: str


class SafeguardsAssessment(BaseModel):
    """Summary of safeguards reported, residual risks, and follow-up actions."""

    status: SafeguardStatus
    risks_addressed: List[str]
    residual_risks: List[str]
    limitations: List[str]
    recommendations: List[str]
    legal_references: List[LegalReference]


def _reported_controls(assessment: AssessmentCreate) -> List[str]:
    controls: List[str] = []
    if assessment.encryption_in_transit is KnowledgeStatus.YES:
        controls.append("Encryption in transit is reported; TLS protocol, cipher configuration, certificate validation, and endpoint termination were not verified.")
    if assessment.encryption_at_rest is KnowledgeStatus.YES:
        controls.append("Encryption at rest is reported; key custody, scope, backups, logs, and plaintext access paths were not verified.")
    if assessment.pseudonymisation is KnowledgeStatus.YES:
        controls.append("Pseudonymisation is reported; separation and protection of additional information were not verified.")
    if assessment.access_controls:
        controls.append("Access-control measures are described in the questionnaire; configuration and operation were not tested.")
    if assessment.security_certifications:
        controls.append("Security certifications are reported: " + ", ".join(assessment.security_certifications) + ". Certification scope and current status were not verified.")
    return controls


def assess_safeguards(
    assessment: AssessmentCreate,
    facts: Optional[SafeguardFacts] = None,
) -> SafeguardsAssessment:
    """Return a transparent, non-certifying safeguard assessment.

    Key distinction: transport encryption protects a communication channel;
    encryption at rest protects stored ciphertext only while keys and plaintext
    remain appropriately controlled. If the service requires readable data,
    exporter-held keys may prevent the vendor from performing that service.
    """

    facts = facts or SafeguardFacts()
    risks_addressed = _reported_controls(assessment)
    residual: List[str] = []
    recommendations: List[str] = []
    information_gaps = 0
    elevated = False

    # Transit and stored-data encryption are assessed separately.
    if assessment.encryption_in_transit is KnowledgeStatus.NO:
        residual.append("Encryption in transit is reported absent, leaving data exposed to interception or alteration on communication paths.")
        recommendations.append("Enable and verify transport encryption for every data path, including administrative interfaces and service-to-service traffic.")
        elevated = True
    elif assessment.encryption_in_transit is KnowledgeStatus.UNKNOWN:
        residual.append("Transit protection is unknown; the questionnaire does not establish whether connections use TLS or equivalent protection.")
        recommendations.append("Obtain current transport-security configuration and verify protocol versions, cipher suites, certificate validation, and termination points.")
        information_gaps += 1

    if assessment.encryption_at_rest is KnowledgeStatus.NO:
        residual.append("Encryption at rest is reported absent. Assess exposure from storage media, snapshots, backups, and access to storage systems.")
        recommendations.append("Assess whether encryption at rest is appropriate for the data and threat model, and protect keys separately where implemented.")
        elevated = True
    elif assessment.encryption_at_rest is KnowledgeStatus.UNKNOWN:
        residual.append("Encryption at rest and its coverage (including backups, logs, and replicas) are unknown.")
        recommendations.append("Document at-rest encryption coverage, key lifecycle, backup treatment, and which systems can access decrypted data.")
        information_gaps += 1

    # Key ownership matters only with the actual plaintext-processing model.
    exporter_keys = facts.exporter_controls_encryption_keys
    if exporter_keys is KnowledgeStatus.UNKNOWN:
        owner_text = (assessment.encryption_key_ownership or assessment.encryption_key_control or "").casefold()
        if any(term in owner_text for term in ("exporter-controlled", "exporter controlled", "customer-controlled", "customer controlled", "organisation-controlled", "organization-controlled")):
            exporter_keys = KnowledgeStatus.YES
        elif any(term in owner_text for term in ("vendor-controlled", "vendor controlled", "provider-controlled", "provider controlled")):
            exporter_keys = KnowledgeStatus.NO

    if assessment.encryption_at_rest is KnowledgeStatus.YES and exporter_keys is KnowledgeStatus.YES:
        risks_addressed.append("Exporter-controlled keys are reported; this can reduce recipient access to stored ciphertext if keys are not exposed and the recipient does not need plaintext.")
        if facts.processing_requires_plaintext is KnowledgeStatus.NO:
            risks_addressed.append("The described service reportedly does not need plaintext, which is a key condition for exporter-held encryption to limit recipient access.")
        elif facts.processing_requires_plaintext is KnowledgeStatus.YES:
            residual.append("The processing reportedly requires plaintext, so exporter-held keys cannot protect data during the vendor's cleartext processing unless a different privacy-preserving design is used.")
            recommendations.append("Determine whether the function can be redesigned to avoid plaintext access (for example, client-side encryption or an appropriate privacy-preserving technique); if not, evaluate the vendor's access and legal safeguards directly.")
            elevated = True
        else:
            residual.append("Whether the processing purpose requires plaintext is unknown; exporter-held keys may prevent the vendor from providing the service if readable data is needed.")
            recommendations.append("Map each processing operation to its plaintext requirement before relying on exporter-controlled keys.")
            information_gaps += 1
    elif assessment.encryption_at_rest is KnowledgeStatus.YES and exporter_keys is KnowledgeStatus.UNKNOWN:
        residual.append("Key ownership and access are unknown; at-rest encryption does not establish that the vendor cannot obtain plaintext.")
        recommendations.append("Identify who controls, can use, and can recover each decryption key, including cloud operators, support staff, and subprocessors.")
        information_gaps += 1
    elif assessment.encryption_at_rest is KnowledgeStatus.YES and exporter_keys is KnowledgeStatus.NO:
        residual.append("The vendor or another non-exporter party reportedly controls encryption keys; at-rest encryption therefore does not prevent that party from decrypting data.")
        recommendations.append("Assess key separation, privileged access, key-use logging, and whether vendor plaintext access is necessary and appropriately controlled.")

    if assessment.vendor_can_access_plaintext is KnowledgeStatus.YES:
        residual.append("The vendor is reported able to access plaintext; transit and at-rest encryption do not remove access after data is decrypted for service processing.")
        recommendations.append("Limit plaintext access by purpose and role, use least privilege and monitored just-in-time access, and assess legal and technical exposure in the destination country.")
        elevated = True
    elif assessment.vendor_can_access_plaintext is KnowledgeStatus.UNKNOWN:
        residual.append("Vendor plaintext access is unknown.")
        recommendations.append("Obtain a data-flow and access-path description that identifies where data is decrypted and which vendor personnel or systems can read it.")
        information_gaps += 1

    if assessment.pseudonymisation is KnowledgeStatus.YES:
        risks_addressed.append("Pseudonymisation is reported and may reduce linkability when additional identifying information is separately protected.")
        residual.append("Pseudonymised data remains personal data where attribution remains possible; assess re-identification and access to additional information.")
    elif assessment.pseudonymisation is KnowledgeStatus.UNKNOWN:
        residual.append("Pseudonymisation status is unknown.")
        information_gaps += 1

    if facts.anonymisation_claimed is KnowledgeStatus.YES:
        if facts.anonymisation_independently_validated is KnowledgeStatus.YES:
            risks_addressed.append("Anonymisation is reported as independently validated; method, context, auxiliary data, and re-identification risk still require review.")
            residual.append("The anonymisation conclusion depends on the means reasonably likely to be used for identification and may change with context or auxiliary data.")
        else:
            residual.append("Anonymisation is claimed but not independently validated; do not treat the data as anonymous or outside GDPR on that claim alone.")
            recommendations.append("Have a qualified reviewer validate irreversibility and re-identification risk using realistic auxiliary data and means reasonably likely to be used.")
            information_gaps += 1
    elif facts.anonymisation_claimed is KnowledgeStatus.UNKNOWN:
        information_gaps += 1

    if assessment.access_controls:
        risks_addressed.append("Described access controls may reduce unauthorised or excessive access, subject to implementation and review.")
    else:
        residual.append("Access-control design and operating evidence were not provided.")
        recommendations.append("Document authentication, role-based access, least privilege, privileged-access workflows, logging, review cadence, and incident response.")
        information_gaps += 1

    if assessment.retention_period:
        risks_addressed.append(f"A retention period is reported ({assessment.retention_period}); this supports planning for storage limitation but does not show enforcement.")
    else:
        residual.append("No retention period or criteria were provided.")
        recommendations.append("Set a purpose-based retention period or objective criteria, including for caches, replicas, backups, and logs.")
        information_gaps += 1
    if assessment.data_deletion_capabilities:
        risks_addressed.append("Vendor deletion capabilities are described; deletion from replicas, backups, logs, and subprocessors has not been verified.")
        residual.append("Deletion capability is self-reported and does not establish that deletion is triggered, complete, or evidenced at contract end.")
        recommendations.append("Test deletion and return workflows, define timelines and backup expiry, and obtain deletion evidence covering subprocessors.")
    else:
        residual.append("Vendor deletion and return capabilities are unknown.")
        recommendations.append("Obtain contractual and technical details for return/deletion at end of service and after instructions, including backup and subprocessor handling.")
        information_gaps += 1

    vendor = assessment.vendor_questionnaire
    subprocessors_used = vendor.uses_subprocessors if vendor else KnowledgeStatus.UNKNOWN
    subprocessor_names = list(dict.fromkeys([
        *assessment.subprocessors,
        *(vendor.subprocessors if vendor else []),
    ]))
    if subprocessors_used is KnowledgeStatus.YES or subprocessor_names:
        residual.append("Subprocessor access is reported or indicated; their locations, roles, plaintext access, security controls, and onward-transfer routes are not mapped here.")
        recommendations.append("Map each subprocessor and onward recipient to its legal entity, location, data access, safeguards, approval/contract chain, and deletion controls.")
        if facts.subprocessor_can_access_plaintext is KnowledgeStatus.YES:
            residual.append("A subprocessor is reported able to access plaintext; verify whether this access is necessary and subject to equivalent controls.")
            elevated = True
        elif facts.subprocessor_can_access_plaintext is KnowledgeStatus.UNKNOWN:
            information_gaps += 1
    elif subprocessors_used is KnowledgeStatus.UNKNOWN:
        residual.append("Whether subprocessors are used is unknown.")
        recommendations.append("Obtain the current subprocessor list and identify any access to personal data or keys.")
        information_gaps += 1

    if facts.third_country_government_access_assessed is KnowledgeStatus.NO:
        residual.append("The assessment reports that third-country government-access risks have not been assessed.")
        recommendations.append("Assess relevant third-country laws and practices, access powers and remedies, and the practical ability to give effective protection, considering the transfer tool and data exposure.")
        elevated = True
    elif facts.third_country_government_access_assessed is KnowledgeStatus.UNKNOWN:
        residual.append("Third-country government-access risks and the practical effectiveness of supplementary measures are unknown.")
        recommendations.append("Complete and document a transfer-specific assessment of government access and the effectiveness of supplementary technical, contractual, and organisational measures.")
        information_gaps += 1
    else:
        risks_addressed.append("A third-country government-access assessment is reported as completed; its assumptions, evidence, and conclusions were not reviewed by this analyzer.")

    if facts.supplementary_measures:
        risks_addressed.append("Supplementary measures are reported: " + "; ".join(facts.supplementary_measures) + ". Their effectiveness and coverage were not validated.")
        if facts.supplementary_measures_reviewed is not KnowledgeStatus.YES:
            residual.append("Reported supplementary measures have not been confirmed as effective for this data flow and threat model.")
            recommendations.append("Test supplementary measures against the actual recipient access model, onward processing, government-access risks, and key custody.")
            information_gaps += 1
    else:
        residual.append("No supplementary technical, contractual, or organisational measures were described.")
        recommendations.append("Identify additional technical, contractual, and organisational measures based on the transfer-specific risk assessment; do not rely on encryption labels alone.")
        information_gaps += 1

    if assessment.encryption_in_transit is KnowledgeStatus.YES and assessment.vendor_can_access_plaintext is KnowledgeStatus.YES:
        residual.append("Transit encryption protects the channel, not data after it reaches and is decrypted by the vendor.")
    if assessment.encryption_at_rest is KnowledgeStatus.YES and assessment.vendor_can_access_plaintext is KnowledgeStatus.YES:
        residual.append("At-rest encryption does not prevent vendor access where the vendor can use the keys or process the data in plaintext.")

    if elevated:
        status = SafeguardStatus.ELEVATED_RESIDUAL_RISK
    elif information_gaps >= 5:
        status = SafeguardStatus.INSUFFICIENT_INFORMATION
    elif not residual:
        status = SafeguardStatus.CONTROLS_REPORTED_REQUIRES_VALIDATION
    else:
        status = SafeguardStatus.REVIEW_REQUIRED

    if not recommendations:
        recommendations.append("Validate the reported measures against the processing purpose, threat model, relevant legal requirements, and actual operational evidence.")

    return SafeguardsAssessment(
        status=status,
        risks_addressed=list(dict.fromkeys(risks_addressed)),
        residual_risks=list(dict.fromkeys(residual)),
        limitations=[
            "Questionnaire answers and supplemental facts are reported inputs and were not independently verified.",
            "This assessment does not certify Article 32 compliance or determine whether a transfer tool is legally valid.",
            "The questionnaire does not provide protocol configuration, cryptographic parameters, architecture, logs, penetration-test results, or the full threat model.",
            "Encryption and pseudonymisation do not by themselves establish that data is anonymous or inaccessible to a recipient or public authority.",
            "A definitive assessment of third-country law and practice requires current, destination-specific legal and factual analysis.",
        ],
        recommendations=list(dict.fromkeys(recommendations)),
        legal_references=[
            LegalReference(
                provision="GDPR Article 32(1)-(2)",
                source="Regulation (EU) 2016/679, OJ L 119, 4 May 2016",
                source_url="https://eur-lex.europa.eu/eli/reg/2016/679/oj/eng/",
                relevance="Risk-based technical and organisational measures; encryption and pseudonymisation are examples of measures where appropriate, not universal stand-alone guarantees.",
            ),
            LegalReference(
                provision="GDPR Articles 44-46",
                source="Regulation (EU) 2016/679, OJ L 119, 4 May 2016",
                source_url="https://eur-lex.europa.eu/eli/reg/2016/679/oj/eng/",
                relevance="Third-country transfers must use an applicable Chapter V route and preserve the required level of protection; technical measures require transfer-specific assessment.",
            ),
            LegalReference(
                provision="EDPB Recommendations 01/2020, version 2.0",
                source="European Data Protection Board, final version adopted 18 June 2021",
                source_url="https://www.edpb.europa.eu/documents/recommendation/recommendations-012020-on-measures-that-supplement-transfer-tools-to_en",
                relevance="Supplementary measures should be assessed against the transfer context; encryption can be effective in scenarios where the importer cannot access data in the clear and key custody is protected.",
            ),
            LegalReference(
                provision="GDPR Article 4(5) and Recital 26",
                source="Regulation (EU) 2016/679, OJ L 119, 4 May 2016",
                source_url="https://eur-lex.europa.eu/eli/reg/2016/679/oj/eng/",
                relevance="Pseudonymised data remains identifiable using additional information; anonymisation depends on whether identification is reasonably likely in context.",
            ),
            LegalReference(
                provision="GDPR Article 5(1)(e) and Article 28(3)(g)",
                source="Regulation (EU) 2016/679, OJ L 119, 4 May 2016",
                source_url="https://eur-lex.europa.eu/eli/reg/2016/679/oj/eng/",
                relevance="Storage limitation and processor return/deletion obligations are relevant to retention and deletion planning.",
            ),
        ],
    )
