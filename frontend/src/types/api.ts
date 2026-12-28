/** Shapes returned by the inspection API (see docs/api.md). */

export const STATUSES = ['CONFORMING', 'REVIEW_REQUIRED', 'NON_CONFORMING', 'UNSUPPORTED_IMAGE'] as const
export type Status = (typeof STATUSES)[number]

export type Reason =
  | 'NOT_ANALYSED'
  | 'NO_ANOMALY'
  | 'MODEL_UNSURE'
  | 'WITHIN_TOLERANCES'
  | 'NO_TOLERANCE'
  | 'NOT_LOCATED'
  | 'TOLERANCE_EXCEEDED'
  | 'TOLERANCE_NOT_MEASURABLE'

export type UnsupportedReason =
  | 'IMAGE_TOO_SMALL'
  | 'UNEXPECTED_ASPECT_RATIO'
  | 'BACKGROUND_TOO_BRIGHT'
  | 'BACKGROUND_NOT_UNIFORM'
  | 'PART_NOT_FOUND'
  | 'UNEXPECTED_PART_SIZE'
  | 'UNEXPECTED_PART_SHAPE'
  | 'PART_NOT_CENTRED'

export type RuleName = 'max_region_count' | 'max_total_area_percent' | 'max_region_length_mm'

export interface Point {
  x: number
  y: number
}

export interface ScoreScale {
  normal_median: number
  lower_threshold: number
  upper_threshold: number
}

export interface InspectionSummary {
  id: string
  reference: string
  created_at: string
  filename: string
  status: Status
  score: number | null
  score_scale: ScoreScale
  region_count: number
}

export interface InspectionPage {
  items: InspectionSummary[]
  total: number
  page: number
  page_size: number
}

export interface Region {
  position: number
  bbox: Point & { width: number; height: number }
  contours: [number, number][][]
  area_px: number
  area_percent_of_part: number
  length_px: number
  width_px: number
  peak: Point
  peak_score: number
  area_mm2: number | null
  length_mm: number | null
  width_mm: number | null
}

export interface RuleCheck {
  rule: RuleName
  limit: number
  observed: number | null
  passed: boolean
}

export interface InspectionDetail extends InspectionSummary {
  expires_at: string | null
  upload_width: number
  upload_height: number
  image_width: number
  image_height: number
  model: { name: string; version: string }
  model_decision: Status
  reason: Reason
  unsupported_reasons: UnsupportedReason[]
  regions: Region[]
  unlocalised_peak: Point | null
  part_area_px: number | null
  tolerances: Record<RuleName, number | null>
  rule_checks: RuleCheck[]
  calibration: {
    status: 'APPLIED' | 'NOT_CALIBRATED' | 'IMAGE_SIZE_MISMATCH'
    mm_per_px: number | null
    outer_diameter_mm: number | null
  }
  images: Partial<Record<'original' | 'annotated' | 'heatmap' | 'mask', string>>
  analysis_ms: number
}

export interface DayCounts extends Record<Status, number> {
  day: string
}

export interface ScorePoint {
  id: string
  reference: string
  status: Status
  score: number
}

export interface Statistics {
  total: number
  by_status: Record<Status, number>
  days: DayCounts[]
  scores: ScorePoint[]
  score_scale: ScoreScale | null
}

export type QualityRules = Record<RuleName, number | null>

export interface Calibration {
  mm_per_px: number
  outer_diameter_mm: number
  reference_diameter_px: number
  upload_width: number
  upload_height: number
  created_at: string
}

export interface ModelInfo {
  name: string
  version: string
  backbone: string
  lower_threshold: number
  upper_threshold: number
  normal_median: number
  validation_metrics: { images: number; image_auroc: number }
  test_metrics: {
    images: number
    image_auroc: number
    pixel_auroc: number
    'aupro_0.3': number
    good_images: number
    good_rejected: number
    defective_images: number
    defects_accepted: number
    sent_to_review: number
  } | null
  support_limits: { min_side_px: number; max_aspect_ratio: number }
  licence: string
}
