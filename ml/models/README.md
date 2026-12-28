# Model artifacts (not committed)

Exported model artifacts (ONNX feature extractor, PatchCore memory bank, thresholds,
metrics report, model card) are written here by the phase 3 scripts and are git-ignored.

Each artifact is versioned (`<method>-<backbone>-<date>`), and its metrics come from the
evaluation run that produced it. How artifacts are distributed to the deployed API will be
decided in the deployment phase.

Models fitted on MVTec AD inherit the dataset's **CC BY-NC-SA 4.0** non-commercial licence.
