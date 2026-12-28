"""Create, calibrate and purge: the operations that combine model, database and storage."""

import hashlib
import logging
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from typing import BinaryIO
from uuid import uuid4

from anomaly.calibration import Calibration as PixelScale
from anomaly.decision import CONFORMING
from anomaly.pipeline import UNSUPPORTED_IMAGE
from anomaly.pipeline import Inspection as PipelineResult
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import ApiError
from app.models.tables import AnomalyRegion, Calibration, Inspection, QualityRules
from app.repositories import inspections as inspection_queries
from app.repositories import workspaces
from app.services import rendering
from app.services.images import Photo, decode_image, display_filename
from app.services.inspector import Inspector
from app.services.quality_rules import Tolerances, decide_quality
from app.services.storage import ImageStorage

logger = logging.getLogger(__name__)


def create_inspection(
    upload: BinaryIO,
    filename: str | None,
    workspace_key: str,
    session: Session,
    storage: ImageStorage,
    inspector: Inspector,
    settings: Settings,
) -> Inspection:
    with inspector.slot(settings.analysis_queue_seconds):
        data = upload.read()  # still on disk while waiting for the slot
        photo = decode_image(data, settings.max_image_megapixels)
        image = photo.image
        result, analysis_ms = inspector.inspect(image)
        # An unsupported upload can be anything, including a private photo: do not keep it.
        views = {}
        if result.status != UNSUPPORTED_IMAGE:
            views = _render_views(photo, result, inspector)

    workspace_id = workspaces.ensure_workspace_id(session, workspace_key)
    tolerances = _tolerances(workspaces.get_quality_rules(session, workspace_id))
    calibration = _applied_calibration(workspaces.get_calibration(session, workspace_id), photo)
    quality = decide_quality(
        result.status,
        result.regions,
        result.part.area_px if result.part else None,
        calibration.get("mm_per_px"),
        tolerances,
    )
    inspection = Inspection(
        id=uuid4(),
        workspace_id=workspace_id,
        number=workspaces.next_inspection_number(session, workspace_id),
        filename=display_filename(filename),
        upload_sha256=hashlib.sha256(data).hexdigest(),
        upload_width=photo.upload_size[0],
        upload_height=photo.upload_size[1],
        image_width=image.width,
        image_height=image.height,
        images={name.partition(".")[0]: name for name in views},
        model_version_id=inspection_queries.ensure_model_version(
            session, inspector.fingerprint, inspector.manifest
        ),
        model_decision=result.status,
        status=quality.status,
        explanation=quality.explanation,
        unsupported_reasons=result.unsupported_reasons,
        score=result.score,
        background=asdict(result.background),
        part=asdict(result.part) if result.part else None,
        unlocalised_peak=result.unlocalised_peak,
        analysis_ms=analysis_ms,
        tolerances=tolerances.to_dict(),
        rule_checks=[asdict(check) for check in quality.checks],
        calibration=calibration,
        regions=[
            AnomalyRegion(position=position, **asdict(region))
            for position, region in enumerate(result.regions, start=1)
        ],
    )
    try:
        for name, content in views.items():
            storage.save(inspection.id, name, content)
        session.add(inspection)
        session.commit()
    except OSError as error:
        storage.delete(inspection.id)
        logger.exception("Could not store the images of an inspection")
        raise ApiError(
            503, "STORAGE_UNAVAILABLE", "The images could not be saved. Please try again."
        ) from error
    except Exception:
        storage.delete(inspection.id)
        raise
    session.refresh(inspection)
    logger.info(
        "Inspection %s: %s in %d ms (%dx%d)",
        inspection.id, inspection.status, analysis_ms, *photo.upload_size,
    )  # fmt: skip
    return inspection


def create_calibration(
    upload: BinaryIO,
    outer_diameter_mm: float,
    workspace_key: str,
    session: Session,
    inspector: Inspector,
    settings: Settings,
) -> Calibration:
    """The reference photo is analysed like any other, then forgotten."""
    with inspector.slot(settings.analysis_queue_seconds):
        photo = decode_image(upload.read(), settings.max_image_megapixels)
        result, _ = inspector.inspect(photo.image)
    if result.part is None or result.status == UNSUPPORTED_IMAGE:
        raise ApiError(
            422,
            "REFERENCE_UNSUPPORTED",
            f"The reference photo is not supported: {', '.join(result.unsupported_reasons)}.",
        )
    if result.status != CONFORMING:
        raise ApiError(
            422,
            "REFERENCE_NOT_CONFORMING",
            "An anomaly is suspected on the reference part, which could distort its outline. "
            "Use a defect-free part.",
        )
    scale = PixelScale.from_reference(result.part, outer_diameter_mm, *photo.image.size)
    calibration = session.merge(
        Calibration(
            workspace_id=workspaces.ensure_workspace_id(session, workspace_key),
            mm_per_px=scale.mm_per_px,
            outer_diameter_mm=outer_diameter_mm,
            reference_diameter_px=result.part.enclosing_diameter_px,
            upload_width=photo.upload_size[0],
            upload_height=photo.upload_size[1],
            image_width=photo.image.width,
            image_height=photo.image.height,
            created_at=datetime.now(UTC),
        )
    )
    session.commit()
    return calibration


def purge_expired(session: Session, storage: ImageStorage, retention_days: int) -> int:
    if not retention_days:
        return 0
    expired = inspection_queries.delete_older_than(
        session, datetime.now(UTC) - timedelta(days=retention_days)
    )
    session.commit()
    for inspection_id in expired:
        storage.delete(inspection_id)
    if expired:
        logger.info("Deleted %d inspections older than %d days", len(expired), retention_days)
    return len(expired)


def _tolerances(rules: QualityRules | None) -> Tolerances:
    if rules is None:
        return Tolerances()
    return Tolerances(
        rules.max_region_count, rules.max_total_area_percent, rules.max_region_length_mm
    )


def _applied_calibration(calibration: Calibration | None, photo: Photo) -> dict:
    if calibration is None:
        return {"status": "NOT_CALIBRATED"}
    # Compare the uploads too: large photos of different sizes are reduced to the same one.
    sizes = (*photo.upload_size, *photo.image.size)
    if sizes != (
        calibration.upload_width,
        calibration.upload_height,
        calibration.image_width,
        calibration.image_height,
    ):
        return {"status": "IMAGE_SIZE_MISMATCH"}
    return {
        "status": "APPLIED",
        "mm_per_px": calibration.mm_per_px,
        "outer_diameter_mm": calibration.outer_diameter_mm,
    }


def _render_views(photo: Photo, result: PipelineResult, inspector: Inspector) -> dict[str, bytes]:
    original = "original.png" if photo.file_format == "PNG" else "original.jpg"
    lower = inspector.config.thresholds.lower
    return {
        # Re-encoded from the decoded pixels: no metadata, nothing hidden after the image data.
        original: rendering.encode(photo.image, photo.file_format),
        "annotated.jpg": rendering.render_annotated(photo.image, result),
        "heatmap.png": rendering.render_heatmap(result.anomaly_map, lower),
        "mask.png": rendering.render_mask(result.anomaly_map, inspector.config.pixel_threshold),
    }
