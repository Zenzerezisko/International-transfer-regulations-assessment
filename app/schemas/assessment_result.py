"""Response models for a complete assessment analysis."""

from datetime import datetime
from typing import Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.assessment import AssessmentCreate
from app.schemas.vendor import GDPRRole, KnowledgeStatus
from app.services.legal_rules import LegalFinding
from app.services.recommendation_engine import Recommendation
from app.services.legal_rules import LegalFacts
from app.services.risk_engine import RiskCategory, RiskContext, RiskScore
from app.services.safeguards_analyzer import SafeguardFacts, SafeguardsAssessment
from app.services.transfer_analyzer import TransferAssessmentResult, TransferContext, TransferStatus


class VendorDetails(BaseModel):
    name: str
    legal_entity: Optional[str]
    country_of_establishment: Optional[str]
    gdpr_role: GDPRRole
    service_description: Optional[str]
    uses_subprocessors: KnowledgeStatus
    subprocessors: List[str]


class ApiLegalReference(BaseModel):
    provision: str
    source_url: str
    relevance: str
    source_version: Optional[str] = None


class HumanReviewIndicator(BaseModel):
    category: str
    issue: str
    source: str


class AssessmentQuestionnaireSnapshot(AssessmentCreate):
    """Complete submitted questionnaire, including analyzer context inputs."""

    transfer_context: TransferContext = Field(default_factory=TransferContext)
    legal_facts: LegalFacts = Field(default_factory=LegalFacts)
    safeguard_facts: SafeguardFacts = Field(default_factory=SafeguardFacts)
    risk_context: RiskContext = Field(default_factory=RiskContext)


class AssessmentAnalysis(BaseModel):
    vendor_details: VendorDetails
    transfer_status: TransferStatus
    transfer_analysis: TransferAssessmentResult
    legal_findings: List[LegalFinding]
    risk_categories: Dict[str, RiskCategory]
    inherent_risk: RiskScore
    residual_risk: RiskScore
    legal_uncertainty: RiskScore
    assessment_uncertainty: RiskScore
    safeguards: SafeguardsAssessment
    missing_evidence: List[str]
    recommendations: List[Recommendation]
    legal_references: List[ApiLegalReference]
    human_review_indicators: List[HumanReviewIndicator]
    knowledge_base_versions: Dict[str, str]


class AssessmentResponse(AssessmentAnalysis):
    assessment_id: UUID
    questionnaire: AssessmentQuestionnaireSnapshot
    created_at: datetime
    updated_at: datetime
    status: str = "completed"
    message: str = "Assessment analysis completed. No GDPR compliance or transfer-validity determination has been made."


class AssessmentSummary(BaseModel):
    assessment_id: UUID
    title: str
    vendor_name: str
    vendor_country: Optional[str]
    created_at: datetime
    updated_at: datetime
    status: str
    transfer_status: TransferStatus
    risk_categories: Dict[str, RiskCategory]


class AssessmentListResponse(BaseModel):
    items: List[AssessmentSummary]
    total: int
    skip: int
    limit: int
