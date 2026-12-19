"""Questionnaire schemas for recording cross-border processing facts.

These models validate information provided by an organisation and its vendor.
They do not infer GDPR compliance, transfer validity, or risk conclusions.
"""

from datetime import datetime
from enum import Enum
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.vendor import GDPRRole, KnowledgeStatus, VendorQuestionnaire


class LawfulBasis(str, Enum):
    """GDPR Article 6 lawful-basis choices, recorded as reported by the user."""

    CONSENT = "consent"
    CONTRACT = "contract"
    LEGAL_OBLIGATION = "legal_obligation"
    VITAL_INTERESTS = "vital_interests"
    PUBLIC_TASK = "public_task"
    LEGITIMATE_INTERESTS = "legitimate_interests"
    UNKNOWN = "unknown"


class TransferFrequency(str, Enum):
    CONTINUOUS = "continuous"
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"
    OCCASIONAL = "occasional"
    ONE_OFF = "one_off"
    UNKNOWN = "unknown"


class TransferMechanism(str, Enum):
    ADEQUACY_DECISION = "adequacy_decision"
    STANDARD_CONTRACTUAL_CLAUSES = "standard_contractual_clauses"
    BINDING_CORPORATE_RULES = "binding_corporate_rules"
    DEROGATION = "derogation"
    NONE_IDENTIFIED = "none_identified"
    UNKNOWN = "unknown"


class DocumentStatus(str, Enum):
    AVAILABLE = "available"
    NOT_AVAILABLE = "not_available"
    REQUESTED = "requested"
    UNKNOWN = "unknown"


class EvidenceQuestionnaire(BaseModel):
    """Availability of supporting documents, not a judgment on their adequacy."""

    dpa: DocumentStatus = DocumentStatus.UNKNOWN
    scc_documentation: DocumentStatus = DocumentStatus.UNKNOWN
    vendor_privacy_policy: DocumentStatus = DocumentStatus.UNKNOWN
    subprocessor_list: DocumentStatus = DocumentStatus.UNKNOWN
    security_documentation: DocumentStatus = DocumentStatus.UNKNOWN


class AssessmentCreate(BaseModel):
    """Complete questionnaire payload; unknown answers remain explicitly unknown.

    The original flat intake fields (including ``destination_country``) are
    retained for API compatibility. ``vendor_questionnaire`` provides the
    full vendor details requested by the questionnaire.
    """

    model_config = ConfigDict(str_strip_whitespace=True)

    title: str = Field(..., min_length=1, max_length=200)
    organisation_name: str = Field(..., min_length=1, max_length=200)
    organisation_country: Optional[str] = Field(None, min_length=2, max_length=100)
    organisation_role: GDPRRole = GDPRRole.UNKNOWN

    # Legacy intake fields remain required by the existing POST endpoint.
    exporter_country: str = Field(..., min_length=2, max_length=100)
    destination_country: str = Field(..., min_length=2, max_length=100)
    vendor_name: str = Field(..., min_length=1, max_length=200)
    vendor_role: GDPRRole = GDPRRole.UNKNOWN
    processing_purpose: str = Field(..., min_length=1, max_length=2000)

    vendor_questionnaire: Optional[VendorQuestionnaire] = None
    data_exporter_country: Optional[str] = Field(None, min_length=2, max_length=100)
    importer_country: Optional[str] = Field(None, min_length=2, max_length=100)
    storage_locations: List[str] = Field(default_factory=list, max_length=100)
    remote_access_locations: List[str] = Field(default_factory=list, max_length=100)
    transfer_frequency: TransferFrequency = TransferFrequency.UNKNOWN
    transfer_mechanism: TransferMechanism = TransferMechanism.UNKNOWN
    adequacy_framework_coverage: Optional[KnowledgeStatus] = None
    scc_status: DocumentStatus = DocumentStatus.UNKNOWN
    transfer_impact_assessment_status: DocumentStatus = DocumentStatus.UNKNOWN

    data_subject_categories: List[str] = Field(default_factory=list, max_length=50)
    personal_data_categories: List[str] = Field(default_factory=list, max_length=100)
    special_category_data: KnowledgeStatus = KnowledgeStatus.UNKNOWN
    lawful_basis: Optional[LawfulBasis] = None
    retention_period: Optional[str] = Field(None, min_length=1, max_length=500)
    model_training: KnowledgeStatus = KnowledgeStatus.UNKNOWN
    other_secondary_purposes: KnowledgeStatus = KnowledgeStatus.UNKNOWN
    secondary_purposes: KnowledgeStatus = KnowledgeStatus.UNKNOWN
    encryption_in_transit: KnowledgeStatus = KnowledgeStatus.UNKNOWN
    encryption_at_rest: KnowledgeStatus = KnowledgeStatus.UNKNOWN
    encryption_key_ownership: Optional[str] = Field(None, max_length=1000)
    vendor_can_access_plaintext: KnowledgeStatus = KnowledgeStatus.UNKNOWN
    pseudonymisation: KnowledgeStatus = KnowledgeStatus.UNKNOWN
    access_controls: Optional[str] = Field(None, max_length=2000)
    security_certifications: List[str] = Field(default_factory=list, max_length=50)
    data_deletion_capabilities: Optional[str] = Field(None, max_length=2000)
    evidence: EvidenceQuestionnaire = Field(default_factory=EvidenceQuestionnaire)

    # Existing fields kept to avoid dropping information already accepted by v1.
    third_country_access: KnowledgeStatus = KnowledgeStatus.UNKNOWN
    transfer_mechanism_details: Optional[str] = Field(None, max_length=4000)
    subprocessors: List[str] = Field(default_factory=list, max_length=100)
    encryption_key_control: Optional[str] = Field(None, max_length=1000)
    notes: Optional[str] = Field(None, max_length=5000)

    @field_validator(
        "data_subject_categories", "personal_data_categories", "storage_locations",
        "remote_access_locations", "security_certifications", "subprocessors",
    )
    @classmethod
    def reject_blank_list_items(cls, values: List[str]) -> List[str]:
        """Reject empty entries while preserving the submitted wording."""

        if any(not value.strip() for value in values):
            raise ValueError("list entries must not be blank")
        return values


class AssessmentRecord(AssessmentCreate):
    """Assessment data paired with its API identifier and creation timestamp."""

    assessment_id: UUID
    created_at: datetime


class AssessmentAccepted(BaseModel):
    """Intake receipt; it does not certify compliance or transfer validity."""

    assessment_id: UUID
    created_at: datetime
    status: str = "received"
    message: str = (
        "Assessment facts received. No GDPR compliance or transfer-validity "
        "determination has been made."
    )
