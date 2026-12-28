# Calibration to millimetres

Without a calibration, sizes are given in pixels and as a share of the part, and the API says that
physical dimensions cannot be estimated. With one, it adds lengths in millimetres and areas in
square millimetres, always presented as **estimates**. This is not a metrology system.

## Method

1. Take a **defect-free** part and measure its outer diameter with a calliper. For the supported
   nut, it is the diameter of the smallest circle around the part: the largest distance between
   two opposite arms.
2. Photograph it with the same camera, distance, zoom and resolution as the inspections.
3. Send the photo and the diameter to `POST /api/v1/calibration`.

The API finds the outline of the part, computes its smallest enclosing circle, and stores:

```
mm_per_px = outer diameter in mm / enclosing diameter in pixels
length_mm = length_px × mm_per_px          area_mm2 = area_px × mm_per_px²
```

The photo is analysed like any other and refused if it is unsupported or if an anomaly is
suspected. It is not stored. Each inspection keeps a copy of the scale it used.

The inspected part is never its own reference: a bent tab enlarges its enclosing circle by up to
10 %, which would distort every measurement of precisely the parts that matter.

## When it applies

Only to photos of the same size, compared before and after the reduction of large photos.
Otherwise the inspection reports `IMAGE_SIZE_MISMATCH` and gives no millimetres. The API **cannot
detect** that the camera was moved or zoomed between two photos: calibrate again after any change.

## Precision

**Repeatability of the scale.** On the 220 defect-free training photos of MVTec AD (fixed camera),
the enclosing diameter has a median of 620.7 px and a standard deviation of 0.13 %; the most
extreme photos are 0.8 % below and 0.5 % above. This includes real differences between parts.

**Accuracy in millimetres: not measured.** MVTec AD gives no physical dimension. The value used in
our tests (30 mm) is arbitrary.

**Size of the defects: the dominant error.** A region shows where the model reacts, not the edge
of the defect. On defective test images its area ranges from 0.2 to 6.9 times the annotated area
([model.md](model.md), section 10). A length of `6.18 mm` is a precise conversion of an
approximate region. `length_px` and `width_px` are the sides of the smallest rotated rectangle
around the region.

## Limits caused by the photo

The percentages below come from pinhole-camera geometry, not from measurements.

| Cause | Effect |
|---|---|
| Camera angle | Lengths shrink along the tilt by its cosine: 1.5 % at 10°, 6 % at 20°. No perspective correction is applied |
| Distance or zoom | A part 5 % closer looks about 5 % larger, and its areas about 10 % larger |
| Relief of the part | The scale is valid in the plane of the outline. Surfaces closer to the camera look larger |
| Lens distortion | Not corrected. Scale can differ between the centre and the edges |
| Lighting | A shadow, a reflection or a brighter background can move the detected outline |
| Focus | Blur widens the outline. It is not detected, and can also cause a false alarm |

## Possible improvement

A printed marker of known size (ArUco, for example) in the same plane as the part would give the
scale and the camera angle in every photo, and allow a perspective correction. It needs photos
that contain a marker, which MVTec AD does not have.
