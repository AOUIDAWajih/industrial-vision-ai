# Datasets (not committed)

## MVTec AD - `metal_nut`

* Official page: https://www.mvtec.com/company/research/datasets/mvtec-ad
* Licence: **CC BY-NC-SA 4.0** - non-commercial use only, attribution required.
  The dataset is never committed to this repository.

### How to obtain it

1. Open the official page, fill in the download form and accept the licence.
2. Download **only the `metal_nut` category** archive (`metal_nut.tar.xz`), not the full dataset.
3. Place the archive in this folder: `ml/datasets/metal_nut.tar.xz`.

The archive is extracted by a script that rejects unsafe paths, into:

```
ml/datasets/mvtec_ad/metal_nut/
```

The folder structure (train / test / ground_truth sub-folders and defect types) is
inspected and documented from the real files in phase 2 - nothing is assumed in advance.

### Citation

Attribution is required by the licence. The papers describing the dataset are:

> Bergmann, Batzner, Fauser, Sattlegger, Steger. *The MVTec Anomaly Detection Dataset:
> A Comprehensive Real-World Dataset for Unsupervised Anomaly Detection*.
> International Journal of Computer Vision, 2021.
>
> Bergmann, Fauser, Sattlegger, Steger. *MVTec AD - A Comprehensive Real-World Dataset
> for Unsupervised Anomaly Detection*. IEEE/CVF CVPR, 2019.

Use the exact citation given on the official page when publishing results.
