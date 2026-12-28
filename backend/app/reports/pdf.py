"""PDF report of one inspection, built on demand from what was stored with it."""

import io
from xml.sax.saxutils import escape

from PIL import Image as PilImage
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import (
    Flowable,
    Image,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.schemas.inspections import InspectionDetail, RuleCheckOut

PAGE_MARGIN = 18 * mm
CONTENT_WIDTH = A4[0] - 2 * PAGE_MARGIN
FRAME_PADDING = 6  # points, added by ReportLab inside the margins
PICTURE_MAX_SIDE = 1000  # pixels: enough for print, keeps the file small

INK, MUTED, LINE = (
    colors.HexColor("#1f2933"),
    colors.HexColor("#5f6c7b"),
    colors.HexColor("#d5dbe1"),
)
STATUS = {
    "CONFORMING": ("CONFORMING", colors.HexColor("#1b7f4b")),
    "REVIEW_REQUIRED": ("REVIEW REQUIRED", colors.HexColor("#b25e09")),
    "NON_CONFORMING": ("NON-CONFORMING", colors.HexColor("#b42318")),
    "UNSUPPORTED_IMAGE": ("UNSUPPORTED IMAGE", colors.HexColor("#475467")),
}
RULES = {
    "max_region_count": ("Number of anomalous regions", "{:.0f}"),
    "max_total_area_percent": ("Total region area", "{:.2f} % of the part"),
    "max_region_length_mm": ("Longest region (estimate)", "{:.2f} mm"),
}
CALIBRATION = {
    "NOT_CALIBRATED": "No calibration: physical dimensions cannot be estimated.",
    "IMAGE_SIZE_MISMATCH": "The calibration was made on images of another size and was not "
    "applied: physical dimensions cannot be estimated.",
}
REASONS = {
    "IMAGE_TOO_SMALL": "the image is too small",
    "UNEXPECTED_ASPECT_RATIO": "the image is not square enough",
    "BACKGROUND_TOO_BRIGHT": "the background is too bright",
    "BACKGROUND_NOT_UNIFORM": "the background is not uniform",
    "PART_NOT_FOUND": "no part was found",
    "UNEXPECTED_PART_SIZE": "the part is too small or too large in the frame",
    "UNEXPECTED_PART_SHAPE": "the outline does not look like the supported nut",
    "PART_NOT_CENTRED": "the part is not centred",
}
LIMITATIONS = (
    "This is a prototype for visual inspection, not a certified quality control or metrology "
    "system. A person remains responsible for the decision.",
    "No detected anomaly does not prove that the part is free of defects.",
    "The anomaly score is a distance to defect-free examples. It is not a probability.",
    "Regions show where the model reacts. Their area can differ several-fold from the real size "
    "of a defect, and the model does not name the type of defect.",
    "The model was built with one nut model, one camera set-up and a dark background. Blur and "
    "exposure are not checked and can cause false alarms.",
)

BODY = ParagraphStyle("body", fontName="Helvetica", fontSize=9, leading=12.5, textColor=INK)
SMALL = ParagraphStyle("small", BODY, fontSize=8, leading=10.5, textColor=MUTED)
CELL_HEADER = ParagraphStyle("cell-header", SMALL, fontName="Helvetica-Bold")
TITLE = ParagraphStyle("title", BODY, fontName="Helvetica-Bold", fontSize=17, leading=23)
HEADING = ParagraphStyle(
    "heading",
    BODY,
    fontName="Helvetica-Bold",
    fontSize=11,
    leading=14,
    spaceBefore=10,
    spaceAfter=4,
)
BADGE = ParagraphStyle("badge", TITLE, fontSize=12, leading=15, textColor=colors.white, alignment=1)


def _text(value: str) -> str:
    """Escape markup; the built-in fonts only cover Western European characters."""
    return escape(value.encode("cp1252", "replace").decode("cp1252"))


def _table(rows: list[list[str]], widths: list[float], header: bool = True) -> Table:
    cells = [
        [Paragraph(cell, CELL_HEADER if header and i == 0 else BODY) for cell in row]
        for i, row in enumerate(rows)
    ]
    table = Table(cells, [w * CONTENT_WIDTH for w in widths], repeatRows=1 if header else 0)
    table.setStyle(
        TableStyle(
            [
                ("LINEBELOW", (0, 0), (-1, -1), 0.5, LINE),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ]
        )
    )
    return table


def _picture(data: bytes, width: float) -> Image:
    with PilImage.open(io.BytesIO(data)) as source:
        source.draft("RGB", (PICTURE_MAX_SIDE, PICTURE_MAX_SIDE))  # cheap decoding of big JPEGs
        picture = source.convert("RGB")
    picture.thumbnail((PICTURE_MAX_SIDE, PICTURE_MAX_SIDE))
    buffer = io.BytesIO()
    picture.save(buffer, "JPEG", quality=88)
    return Image(buffer, width, width * picture.height / picture.width)


def _header(detail: InspectionDetail, app_name: str) -> list[Flowable]:
    label, colour = STATUS[detail.status]
    badge = Table([[Paragraph(label, BADGE)]], [0.36 * CONTENT_WIDTH])
    badge.setStyle(
        TableStyle(
            [("BACKGROUND", (0, 0), (-1, -1), colour), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]
        )
    )
    title = [
        Paragraph(_text(app_name), SMALL),
        Paragraph(f"Inspection {detail.reference}", TITLE),
        Paragraph(f"{detail.created_at:%Y-%m-%d %H:%M} UTC", SMALL),
    ]
    header = Table([[title, badge]], [0.64 * CONTENT_WIDTH, 0.36 * CONTENT_WIDTH])
    header.setStyle(
        TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 0)])
    )
    return [header, Spacer(0, 8), Paragraph(_text(detail.explanation), BODY)]


def _pictures(detail: InspectionDetail, pictures: dict[str, bytes]) -> list[Flowable]:
    if detail.status == "UNSUPPORTED_IMAGE":
        reasons = "; ".join(REASONS.get(r, r) for r in detail.unsupported_reasons)
        return [
            Paragraph("Why the photo was refused", HEADING),
            Paragraph(f"{_text(reasons.capitalize())}. Unsupported photos are not stored.", BODY),
        ]
    width = 0.44 * CONTENT_WIDTH
    cells, captions = [], []
    for view, caption in (("original", "Original photo"), ("annotated", "Annotated photo")):
        missing = Paragraph("Image no longer available.", SMALL)
        cells.append(_picture(pictures[view], width) if view in pictures else missing)
        captions.append(Paragraph(caption, SMALL))
    table = Table([cells, captions], [0.5 * CONTENT_WIDTH] * 2)
    table.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    return [Spacer(0, 8), table]


def _anomalies(detail: InspectionDetail) -> list[Flowable]:
    if detail.score is None:
        return []
    scale = detail.score_scale
    story: list[Flowable] = [
        Paragraph("Model output", HEADING),
        Paragraph(
            f"Anomaly score <b>{detail.score:.3f}</b>. Conforming below "
            f"{scale.lower_threshold:.3f}, non-conforming above {scale.upper_threshold:.3f}, "
            f"review in between. Median of defect-free parts: {scale.normal_median:.3f}.",
            BODY,
        ),
    ]
    if detail.regions:
        calibrated = detail.calibration.status == "APPLIED"
        rows = [["#", "Type", "Peak score", "Position x, y (px)", "Length x width", "Region area"]]
        for region in detail.regions:
            size = f"{region.length_px:.0f} x {region.width_px:.0f} px"
            area = f"{region.area_px:.0f} px ({region.area_percent_of_part:.2f} % of the part)"
            if calibrated:
                size += f"<br/>~ {region.length_mm:.2f} x {region.width_mm:.2f} mm"
                area += f"<br/>~ {region.area_mm2:.2f} mm²"
            box = f"{region.bbox.x:.0f}, {region.bbox.y:.0f}"
            peak = f"{region.peak_score:.3f}"
            rows.append([str(region.position), "Surface anomaly", peak, box, size, area])
        story += [Spacer(0, 4), _table(rows, [0.05, 0.17, 0.12, 0.18, 0.2, 0.28])]
    elif detail.unlocalised_peak:
        peak = detail.unlocalised_peak
        story.append(
            Paragraph(
                "No region stands out clearly. The cross on the annotated photo marks the most "
                f"unusual point (x {peak.x:.0f}, y {peak.y:.0f} px).",
                BODY,
            )
        )
    return story


def _check_row(check: RuleCheckOut) -> list[str]:
    name, unit = RULES[check.rule]
    observed = "not measurable" if check.observed is None else unit.format(check.observed)
    return [name, unit.format(check.limit), observed, "Within limit" if check.passed else "Not met"]


def _criteria(detail: InspectionDetail) -> list[Flowable]:
    if detail.status == "UNSUPPORTED_IMAGE":
        return []
    story: list[Flowable] = [Paragraph("Quality criteria", HEADING)]
    limits = {rule: limit for rule, limit in detail.tolerances.items() if limit is not None}
    if detail.rule_checks:
        rows = [["Tolerance", "Limit", "Observed", "Result"], *map(_check_row, detail.rule_checks)]
        story.append(_table(rows, [0.34, 0.24, 0.24, 0.18]))
    elif limits:
        listed = "; ".join(f"{RULES[r][0]}: {RULES[r][1].format(v)}" for r, v in limits.items())
        story.append(Paragraph(f"Configured, nothing to compare: {_text(listed)}.", BODY))
    else:
        story.append(
            Paragraph("No tolerance configured: any detected anomaly is non-conforming.", BODY)
        )
    calibration = detail.calibration
    story.append(Paragraph("Calibration", HEADING))
    if calibration.status == "APPLIED":
        text = (
            f"{calibration.mm_per_px:.5f} mm per pixel, from a reference part of "
            f"{calibration.outer_diameter_mm:g} mm. Values in millimetres are estimates."
        )
    else:
        text = CALIBRATION[calibration.status]
    story.append(Paragraph(text, BODY))
    return story


def _traceability(detail: InspectionDetail) -> list[Flowable]:
    size = f"{detail.image_width} x {detail.image_height} px"
    if (detail.upload_width, detail.upload_height) != (detail.image_width, detail.image_height):
        size += f", reduced from {detail.upload_width} x {detail.upload_height} px"
    rows = [
        ["File", _text(detail.filename)],
        ["Image size", size],
        ["Model", f"{_text(detail.model.name)}, version {detail.model.version}"],
        ["Model conclusion", STATUS[detail.model_decision][0]],
        ["Inspection ID", str(detail.id)],
    ]
    return [Paragraph("Traceability", HEADING), _table(rows, [0.24, 0.76], header=False)]


def build_report(detail: InspectionDetail, pictures: dict[str, bytes], app_name: str) -> bytes:
    limitations: list[Flowable] = [Paragraph("Limitations", HEADING)]
    limitations += [Paragraph(f"- {text}", SMALL) for text in LIMITATIONS]
    story = [
        *_header(detail, app_name),
        *_pictures(detail, pictures),
        *_anomalies(detail),
        KeepTogether(_criteria(detail)),
        KeepTogether(_traceability(detail)),
        KeepTogether(limitations),
    ]

    def footer(canvas: Canvas, document: SimpleDocTemplate) -> None:
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(MUTED)
        canvas.drawString(PAGE_MARGIN, 10 * mm, f"{detail.reference} - prototype, not certified")
        canvas.drawRightString(A4[0] - PAGE_MARGIN, 10 * mm, f"Page {document.page}")

    buffer = io.BytesIO()
    SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=PAGE_MARGIN - FRAME_PADDING,
        rightMargin=PAGE_MARGIN - FRAME_PADDING,
        topMargin=15 * mm,
        bottomMargin=18 * mm,
        title=f"Inspection {detail.reference}",
        author=app_name,
    ).build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()
