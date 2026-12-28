# Model artifacts (not committed)

The scripts of `ml/` export their models here: an ONNX feature extractor, a PatchCore memory
bank, and a manifest with the preprocessing, thresholds, metrics and SHA-256 of the files.
Everything but this file is git-ignored.

The model used by the application is published as a release,
[`model-v1`](https://github.com/AOUIDAWajih/industrial-vision-ai/releases/tag/model-v1).
`backend/Dockerfile` downloads it and checks its SHA-256, so nothing has to be fetched by hand.
To publish another one: create a new release with the three files and `MODEL_LICENCE.txt`, then
change the addresses and checksums in the Dockerfile.

Models fitted on MVTec AD inherit the **CC BY-NC-SA 4.0** licence of the dataset: non-commercial
use only, with attribution. The MIT licence covers the code, not these files.
