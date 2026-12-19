"""Relational assessment models with JSON snapshots of analysis outputs."""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, JSON, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.db import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class AssessmentRecord(Base):
    """One completed assessment and immutable analysis snapshots."""

    __tablename__ = "assessments"

    assessment_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="completed")
    message: Mapped[str] = mapped_column(String(500), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow)

    questionnaire_json: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False)
    transfer_analysis_json: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False)
    legal_findings_json: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, nullable=False)
    safeguards_json: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False)
    risk_scores_json: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False)
    evidence_gaps_json: Mapped[List[str]] = mapped_column(JSON, nullable=False)
    recommendations_json: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, nullable=False)
    legal_references_json: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, nullable=False)
    human_review_json: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, nullable=False)
    knowledge_base_versions_json: Mapped[Dict[str, str]] = mapped_column(JSON, nullable=False)

    organisation: Mapped["OrganisationRecord"] = relationship(
        back_populates="assessment", cascade="all, delete-orphan", uselist=False, lazy="selectin"
    )
    vendor: Mapped["VendorRecord"] = relationship(
        back_populates="assessment", cascade="all, delete-orphan", uselist=False, lazy="selectin"
    )


class OrganisationRecord(Base):
    """Organisation identity and reported GDPR role for the assessment."""

    __tablename__ = "assessment_organisations"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    assessment_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("assessments.assessment_id", ondelete="CASCADE"), unique=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    country_of_establishment: Mapped[Optional[str]] = mapped_column(String(100))
    gdpr_role: Mapped[str] = mapped_column(String(40), nullable=False)

    assessment: Mapped[AssessmentRecord] = relationship(back_populates="organisation")


class VendorRecord(Base):
    """Vendor identity, role, and subprocessor snapshot."""

    __tablename__ = "assessment_vendors"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    assessment_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("assessments.assessment_id", ondelete="CASCADE"), unique=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    legal_entity: Mapped[Optional[str]] = mapped_column(String(300))
    country_of_establishment: Mapped[Optional[str]] = mapped_column(String(100))
    gdpr_role: Mapped[str] = mapped_column(String(40), nullable=False)
    service_description: Mapped[Optional[str]] = mapped_column(String(3000))
    uses_subprocessors: Mapped[str] = mapped_column(String(20), nullable=False)
    subprocessors_json: Mapped[List[str]] = mapped_column(JSON, nullable=False, default=list)

    assessment: Mapped[AssessmentRecord] = relationship(back_populates="vendor")
