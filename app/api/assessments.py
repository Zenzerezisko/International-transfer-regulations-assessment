"""HTTP endpoints for submitting and retrieving assessment results."""

from typing import Dict
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import Field
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database.db import get_db
from app.database.repository import list_assessments as query_assessments
from app.database.repository import retrieve_assessment, store_assessment
from app.schemas.assessment import AssessmentCreate
from app.schemas.assessment_result import AssessmentListResponse, AssessmentResponse
from app.services.assessment_service import AssessmentService
from app.services.legal_rules import LegalFacts
from app.services.risk_engine import RiskContext
from app.services.safeguards_analyzer import SafeguardFacts
from app.services.transfer_analyzer import TransferContext

router = APIRouter(prefix="/assessments", tags=["assessments"])
_service = AssessmentService()
# Kept as an empty compatibility symbol for older callers; persistence is DB-backed.
_assessment_store: Dict[UUID, AssessmentResponse] = {}


class AssessmentSubmission(AssessmentCreate):
    """Questionnaire plus optional explicit facts needed by the analyzers."""

    transfer_context: TransferContext = Field(default_factory=TransferContext)
    legal_facts: LegalFacts = Field(default_factory=LegalFacts)
    safeguard_facts: SafeguardFacts = Field(default_factory=SafeguardFacts)
    risk_context: RiskContext = Field(default_factory=RiskContext)


@router.post(
    "",
    response_model=AssessmentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Run a complete vendor and transfer assessment",
)
def create_assessment(
    payload: AssessmentSubmission, request: Request, db: Session = Depends(get_db)
) -> AssessmentResponse:
    """Validate questionnaire input, run the analysis pipeline, and store result."""

    assessment_id = uuid4()
    analysis = _service.analyze(
        assessment=payload,
        transfer_context=payload.transfer_context,
        legal_facts=payload.legal_facts,
        safeguard_facts=payload.safeguard_facts,
        risk_context=payload.risk_context,
    )
    legacy_route = request.url.path.startswith("/api/v1/")
    result_status = "received" if legacy_route else "completed"
    message = (
            "Assessment facts received. No GDPR compliance or transfer-validity determination has been made."
            if legacy_route
            else "Assessment analysis completed. No GDPR compliance or transfer-validity determination has been made."
        )
    try:
        return store_assessment(db, assessment_id, payload, analysis, result_status, message)
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail="Assessment could not be saved.") from exc


@router.get("", response_model=AssessmentListResponse, summary="List previous assessments")
def get_assessments(
    skip: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> AssessmentListResponse:
    """List persisted assessments, newest first."""

    try:
        return query_assessments(db, skip, limit)
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=500, detail="Assessments could not be retrieved.") from exc


@router.get(
    "/{assessment_id}",
    response_model=AssessmentResponse,
    summary="Retrieve a completed assessment",
)
def get_assessment(assessment_id: UUID, db: Session = Depends(get_db)) -> AssessmentResponse:
    """Retrieve a persisted assessment by its identifier."""

    try:
        result = retrieve_assessment(db, assessment_id)
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=500, detail="Assessment could not be retrieved.") from exc
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Assessment '{assessment_id}' was not found.",
        )
    return result
