"""Quality rules, calibration and model information."""

from typing import Annotated

from fastapi import APIRouter, File, Form, UploadFile

from app.api.deps import InspectorDep, SessionDep, SettingsDep, WorkspaceKeyDep
from app.models.tables import QualityRules
from app.repositories import workspaces
from app.schemas.errors import ErrorResponse
from app.schemas.settings import CalibrationOut, ModelOut, QualityRulesIn
from app.services.inspections import create_calibration
from app.services.rendering import heatmap_scale

router = APIRouter(prefix="/api/v1", responses={401: {"model": ErrorResponse}})


@router.get("/quality-rules", tags=["settings"], summary="Get the tolerances")
def get_rules(key: WorkspaceKeyDep, session: SessionDep) -> QualityRulesIn:
    workspace_id = workspaces.find_workspace_id(session, key)
    rules = workspaces.get_quality_rules(session, workspace_id)
    return QualityRulesIn.model_validate(rules) if rules else QualityRulesIn()


@router.put("/quality-rules", tags=["settings"], summary="Replace the tolerances")
def put_rules(rules: QualityRulesIn, key: WorkspaceKeyDep, session: SessionDep) -> QualityRulesIn:
    """Applies to the next inspections only: past results keep the tolerances they used."""
    workspace_id = workspaces.ensure_workspace_id(session, key)
    session.merge(QualityRules(workspace_id=workspace_id, **rules.model_dump()))
    session.commit()
    return rules


@router.get("/calibration", tags=["settings"], summary="Get the calibration, or null")
def get_calibration(key: WorkspaceKeyDep, session: SessionDep) -> CalibrationOut | None:
    workspace_id = workspaces.find_workspace_id(session, key)
    calibration = workspaces.get_calibration(session, workspace_id)
    return CalibrationOut.model_validate(calibration) if calibration else None


@router.post(
    "/calibration",
    tags=["settings"],
    status_code=201,
    summary="Calibrate with a reference part",
    responses={code: {"model": ErrorResponse} for code in (413, 415, 422, 429, 503)},
)
def post_calibration(
    file: Annotated[UploadFile, File(description="Photo of a defect-free part")],
    outer_diameter_mm: Annotated[float, Form(gt=0, le=1000, allow_inf_nan=False)],
    key: WorkspaceKeyDep,
    session: SessionDep,
    inspector: InspectorDep,
    settings: SettingsDep,
) -> CalibrationOut:
    """`outer_diameter_mm` is the diameter of the smallest circle around the part. The photo must
    be taken with the same camera, distance and image size as the inspections; it is not stored.
    Replaces the previous calibration."""
    return CalibrationOut.model_validate(
        create_calibration(file.file, outer_diameter_mm, key, session, inspector, settings)
    )


@router.delete("/calibration", tags=["settings"], status_code=204, summary="Remove it")
def delete_calibration(key: WorkspaceKeyDep, session: SessionDep) -> None:
    workspace_id = workspaces.find_workspace_id(session, key)
    if calibration := workspaces.get_calibration(session, workspace_id):
        session.delete(calibration)
        session.commit()


@router.get("/model", tags=["model"], summary="Describe the AI model")
def get_model(inspector: InspectorDep) -> ModelOut:
    manifest = inspector.manifest
    low, high = heatmap_scale(manifest["thresholds"]["lower"])
    return ModelOut(
        name=manifest["name"],
        version=inspector.fingerprint[:12],
        backbone=manifest["backbone"],
        method=manifest["method"],
        lower_threshold=manifest["thresholds"]["lower"],
        upper_threshold=manifest["thresholds"]["upper"],
        normal_median=manifest["normal_holdout_scores"]["median"],
        heatmap_min=low,
        heatmap_max=high,
        validation_metrics=manifest["validation_metrics"],
        test_metrics=manifest.get("test_metrics"),
        support_limits=manifest["postprocessing"]["support_limits"],
        licence=manifest["licence"],
    )
