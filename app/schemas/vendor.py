"""Vendor questionnaire schema for processing and safeguard facts."""

from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class GDPRRole(str, Enum):
    """Role stated for a party in the described processing activity."""

    CONTROLLER = "controller"
    PROCESSOR = "processor"
    JOINT_CONTROLLER = "joint_controller"
    UNKNOWN = "unknown"


class KnowledgeStatus(str, Enum):
    """Yes/no answer with an explicit unknown state."""

    YES = "yes"
    NO = "no"
    UNKNOWN = "unknown"


class VendorQuestionnaire(BaseModel):
    """Vendor identity, service, subprocessor, and evidence questionnaire.

    This model records vendor-provided or organisation-provided answers. It
    makes no determination about the vendor's legal role or compliance.
    """

    model_config = ConfigDict(str_strip_whitespace=True)

    name: Optional[str] = Field(None, min_length=1, max_length=200)
    legal_entity: Optional[str] = Field(None, min_length=1, max_length=300)
    country_of_establishment: Optional[str] = Field(None, min_length=2, max_length=100)
    gdpr_role: GDPRRole = GDPRRole.UNKNOWN
    service_description: Optional[str] = Field(None, min_length=1, max_length=3000)
    uses_subprocessors: KnowledgeStatus = KnowledgeStatus.UNKNOWN
    subprocessors: List[str] = Field(default_factory=list, max_length=100)
    dpa_available: KnowledgeStatus = KnowledgeStatus.UNKNOWN
    scc_documentation_available: KnowledgeStatus = KnowledgeStatus.UNKNOWN
    privacy_policy_available: KnowledgeStatus = KnowledgeStatus.UNKNOWN
    subprocessor_list_available: KnowledgeStatus = KnowledgeStatus.UNKNOWN
    security_documentation_available: KnowledgeStatus = KnowledgeStatus.UNKNOWN

    @field_validator("subprocessors")
    @classmethod
    def reject_blank_subprocessors(cls, values: List[str]) -> List[str]:
        """Reject empty subprocessor names."""

        if any(not value.strip() for value in values):
            raise ValueError("subprocessor names must not be blank")
        return values
