"""Database tables.

An inspection keeps a copy of everything that led to its result (tolerances, calibration,
model version), so changing the settings later never rewrites the history or a report.
Images are not stored here, see services/storage.py.
"""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, ForeignKey, Index, MetaData, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB, TIMESTAMP
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(column_0_label)s",
            "uq": "uq_%(table_name)s_%(column_0_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
            "pk": "pk_%(table_name)s",
        }
    )
    type_annotation_map = {  # noqa: RUF012 - SQLAlchemy reads this class attribute
        datetime: TIMESTAMP(timezone=True),
        dict: JSONB,
        list: JSONB,
    }


class Workspace(Base):
    """Private space of one browser. There are no accounts: the key it holds is the only access."""

    __tablename__ = "workspaces"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    key_hash: Mapped[str] = mapped_column(String(64), unique=True)
    last_inspection_number: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class ModelVersion(Base):
    """One exported model with its thresholds and post-processing parameters."""

    __tablename__ = "model_versions"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    fingerprint: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    manifest: Mapped[dict]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class QualityRules(Base):
    """Tolerances of a workspace. A null limit means "not used"."""

    __tablename__ = "quality_rules"
    __table_args__ = (
        CheckConstraint("max_region_count >= 1", name="region_count_positive"),
        CheckConstraint("max_total_area_percent > 0", name="area_positive"),
        CheckConstraint("max_region_length_mm > 0", name="length_positive"),
    )

    workspace_id: Mapped[UUID] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), primary_key=True
    )
    max_region_count: Mapped[int | None]
    max_total_area_percent: Mapped[float | None]
    max_region_length_mm: Mapped[float | None]
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class Calibration(Base):
    """Current pixel size of a workspace, measured on a photo of a reference part."""

    __tablename__ = "calibrations"
    __table_args__ = (CheckConstraint("mm_per_px > 0", name="scale_positive"),)

    workspace_id: Mapped[UUID] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), primary_key=True
    )
    mm_per_px: Mapped[float]
    outer_diameter_mm: Mapped[float]
    reference_diameter_px: Mapped[float]
    upload_width: Mapped[int]
    upload_height: Mapped[int]
    image_width: Mapped[int]
    image_height: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Inspection(Base):
    __tablename__ = "inspections"
    __table_args__ = (
        UniqueConstraint("workspace_id", "number"),
        Index("ix_inspections_workspace_created", "workspace_id", "created_at"),
        CheckConstraint(
            "status IN ('CONFORMING', 'REVIEW_REQUIRED', 'NON_CONFORMING', 'UNSUPPORTED_IMAGE')",
            name="status_known",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"))
    number: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now(), index=True)

    filename: Mapped[str] = mapped_column(String(120))
    upload_sha256: Mapped[str] = mapped_column(String(64))
    upload_width: Mapped[int]
    upload_height: Mapped[int]
    # Analysed and stored image: smaller than the upload when that one was large.
    image_width: Mapped[int]
    image_height: Mapped[int]
    # Views kept in the image storage, e.g. {"original": "original.png"}. Empty when unsupported.
    images: Mapped[dict]

    model_version_id: Mapped[UUID] = mapped_column(ForeignKey("model_versions.id"))
    # What the model concluded, and the final status after the quality rules.
    model_decision: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20))
    reason: Mapped[str] = mapped_column(String(30))  # services.quality_rules.Reason
    unsupported_reasons: Mapped[list]
    score: Mapped[float | None]
    background: Mapped[dict]
    part: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    unlocalised_peak: Mapped[list | None] = mapped_column(JSONB(none_as_null=True))
    analysis_ms: Mapped[int]

    # Copies of the settings applied to this inspection.
    tolerances: Mapped[dict]
    rule_checks: Mapped[list]
    calibration: Mapped[dict]  # {"status": "APPLIED", "mm_per_px": ...}, see CalibrationStatus

    model_version: Mapped[ModelVersion] = relationship(lazy="joined")
    regions: Mapped[list["AnomalyRegion"]] = relationship(
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="AnomalyRegion.position",
        lazy="selectin",
    )


class AnomalyRegion(Base):
    """A region where the model reacts. All lengths are in pixels of the original image."""

    __tablename__ = "anomaly_regions"

    inspection_id: Mapped[UUID] = mapped_column(
        ForeignKey("inspections.id", ondelete="CASCADE"), primary_key=True
    )
    position: Mapped[int] = mapped_column(primary_key=True)  # 1 = highest peak
    bbox: Mapped[list]
    contours: Mapped[list]
    area_px: Mapped[float]
    length_px: Mapped[float]
    width_px: Mapped[float]
    peak: Mapped[list]
    peak_score: Mapped[float]
