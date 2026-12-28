"""Views of an inspection: annotated photo, heatmap and mask."""

import io

import cv2
import numpy as np
from anomaly.pipeline import Inspection as PipelineResult
from PIL import Image

ANNOTATED_MAX_SIDE = 1200
REGION_COLOUR = (230, 40, 40)
BOX_COLOUR = (255, 190, 0)


def heatmap_scale(lower_threshold: float) -> tuple[float, float]:
    """Anomaly values shown as fully transparent and fully red.

    Fixed for a given model, never stretched to the image: otherwise the least normal spot of a
    perfectly good part would look as alarming as a real defect.
    """
    return 0.75 * lower_threshold, 1.5 * lower_threshold


def encode(image: Image.Image, file_format: str) -> bytes:
    buffer = io.BytesIO()
    if file_format == "JPEG":
        image.save(buffer, "JPEG", quality=95, subsampling=0)
    else:
        image.save(buffer, "PNG", compress_level=1)  # 5 times faster than the default, lossless
    return buffer.getvalue()


def render_heatmap(anomaly_map: np.ndarray, lower_threshold: float) -> bytes:
    """Semi-transparent layer (map resolution) to display over the photo."""
    low, high = heatmap_scale(lower_threshold)
    level = (np.clip((anomaly_map - low) / (high - low), 0, 1) * 255).astype(np.uint8)
    colours = cv2.cvtColor(cv2.applyColorMap(level, cv2.COLORMAP_TURBO), cv2.COLOR_BGR2RGB)
    alpha = np.minimum(level.astype(np.uint16) * 2, 200).astype(np.uint8)
    return encode(Image.fromarray(np.dstack([colours, alpha])), "PNG")


def render_mask(anomaly_map: np.ndarray, pixel_threshold: float) -> bytes:
    return encode(Image.fromarray((anomaly_map > pixel_threshold).astype(np.uint8) * 255), "PNG")


def render_annotated(image: Image.Image, result: PipelineResult) -> bytes:
    scale = min(1.0, ANNOTATED_MAX_SIDE / max(image.size))
    size = (round(image.width * scale), round(image.height * scale))
    canvas = np.array(image.resize(size) if scale < 1 else image)
    thickness = max(2, round(max(size) / 300))
    font_scale = max(size) / 900

    for position, region in enumerate(result.regions, start=1):
        for contour in region.contours:
            points = np.round(np.asarray(contour) * scale).astype(np.int32)
            cv2.polylines(canvas, [points], True, REGION_COLOUR, thickness)
        x, y, w, h = (round(v * scale) for v in region.bbox)
        cv2.rectangle(canvas, (x, y), (x + w, y + h), BOX_COLOUR, thickness)
        label_y = y - 2 * thickness if y > 30 * font_scale else y + h + round(28 * font_scale)
        cv2.putText(
            canvas, str(position), (x, label_y), cv2.FONT_HERSHEY_SIMPLEX, font_scale,
            BOX_COLOUR, thickness, cv2.LINE_AA,
        )  # fmt: skip
    if result.unlocalised_peak:
        x, y = (round(v * scale) for v in result.unlocalised_peak)
        cv2.drawMarker(
            canvas, (x, y), BOX_COLOUR, cv2.MARKER_CROSS, max(size) // 12, thickness, cv2.LINE_AA
        )
    return encode(Image.fromarray(canvas), "JPEG")
