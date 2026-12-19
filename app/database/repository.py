"""Persistence helpers for assessment submissions and analysis snapshots."""

from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.models import AssessmentRecord, OrganisationRecord, VendorRecord
from app.schemas.assessment_result import (
    AssessmentListResponse, AssessmentResponse, AssessmentSummary,
)
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from app.api.assessments import AssessmentSubmission


def store_assessment(
    session: Session, assessment_id: UUID, payload: "AssessmentSubmission",
    analysis, status: str, message: str,
) -> AssessmentResponse:
    """Store questionnaire facts, related identity rows, and result snapshots."""

    now = datetime.now(timezone.utc)
    result = AssessmentResponse(
        **analysis.model_dump(), questionnaire=payload.model_dump(),
        assessment_id=assessment_id, created_at=now,
        updated_at=now, status=status, message=message,
    )
    data = result.model_dump(mode="json")
    vendor = payload.vendor_questionnaire
    record = AssessmentRecord(
        assessment_id=assessment_id, title=payload.title, status=status, message=message,
        created_at=now, updated_at=now, questionnaire_json=payload.model_dump(mode="json"),
        transfer_analysis_json=data["transfer_analysis"],
        legal_findings_json=data["legal_findings"], safeguards_json=data["safeguards"],
        risk_scores_json={key: data[key] for key in (
            "risk_categories", "inherent_risk", "residual_risk", "legal_uncertainty", "assessment_uncertainty"
        )},
        evidence_gaps_json=data["missing_evidence"], recommendations_json=data["recommendations"],
        legal_references_json=data["legal_references"], human_review_json=data["human_review_indicators"],
        knowledge_base_versions_json=data["knowledge_base_versions"],
        organisation=OrganisationRecord(
            name=payload.organisation_name, country_of_establishment=payload.organisation_country,
            gdpr_role=payload.organisation_role.value,
        ),
        vendor=VendorRecord(
            name=result.vendor_details.name, legal_entity=result.vendor_details.legal_entity,
            country_of_establishment=result.vendor_details.country_of_establishment,
            gdpr_role=result.vendor_details.gdpr_role.value,
            service_description=result.vendor_details.service_description,
            uses_subprocessors=result.vendor_details.uses_subprocessors.value,
            subprocessors_json=result.vendor_details.subprocessors,
        ),
    )
    session.add(record)
    session.commit()
    return result


def retrieve_assessment(session: Session, assessment_id: UUID) -> Optional[AssessmentResponse]:
    """Rehydrate the display-ready API response for one persisted assessment."""

    record = session.get(AssessmentRecord, assessment_id)
    if record is None:
        return None
    return _response_from_record(record)


def list_assessments(session: Session, skip: int, limit: int) -> AssessmentListResponse:
    """Return a newest-first page of assessment summaries."""

    total = session.scalar(select(func.count()).select_from(AssessmentRecord)) or 0
    records = session.scalars(
        select(AssessmentRecord).order_by(
            AssessmentRecord.created_at.desc(), AssessmentRecord.assessment_id.desc()
        ).offset(skip).limit(limit)
    ).all()
    return AssessmentListResponse(
        items=[AssessmentSummary(
            assessment_id=r.assessment_id, title=r.title, vendor_name=r.vendor.name,
            vendor_country=r.vendor.country_of_establishment, created_at=r.created_at,
            updated_at=r.updated_at, status=r.status,
            transfer_status=r.transfer_analysis_json["status"],
            risk_categories=r.risk_scores_json["risk_categories"],
        ) for r in records],
        total=total, skip=skip, limit=limit,
    )


def _response_from_record(record: AssessmentRecord) -> AssessmentResponse:
    vendor = record.vendor
    risk = record.risk_scores_json
    return AssessmentResponse(
        assessment_id=record.assessment_id, created_at=record.created_at, updated_at=record.updated_at,
        questionnaire=record.questionnaire_json,
        status=record.status, message=record.message,
        vendor_details={
            "name": vendor.name, "legal_entity": vendor.legal_entity,
            "country_of_establishment": vendor.country_of_establishment, "gdpr_role": vendor.gdpr_role,
            "service_description": vendor.service_description, "uses_subprocessors": vendor.uses_subprocessors,
            "subprocessors": vendor.subprocessors_json,
        },
        transfer_status=record.transfer_analysis_json["status"],
        transfer_analysis=record.transfer_analysis_json, legal_findings=record.legal_findings_json,
        safeguards=record.safeguards_json, missing_evidence=record.evidence_gaps_json,
        recommendations=record.recommendations_json, legal_references=record.legal_references_json,
        human_review_indicators=record.human_review_json,
        knowledge_base_versions=record.knowledge_base_versions_json, **risk,
    )
