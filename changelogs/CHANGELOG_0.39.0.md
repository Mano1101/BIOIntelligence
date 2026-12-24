# v0.39.0 — Advanced Microscopy & Histology Quantification

## Added
- `biointel/core_histology.py` for histology-focused quantitative analysis.
- Background-median-corrected fluorescence metrics: ROI area, raw/corrected mean intensity, corrected integrated density and maximum intensity.
- Threshold-based stain-positive area fraction and area using Otsu, Li, Yen or a fixed manual threshold; supports bright-positive and dark-positive stains.
- Sholl-style radial intersection counts on a supplied binary trace after skeletonization, with user-specified soma centre and radii.
- Section/image-to-animal aggregation so multiple sections contribute to one animal-level summary.
- SHA-256 file hashing helper for reproducible image provenance.
- Histology Quantification tab in the existing Microscopy & Imaging module, retaining all prior segmentation, object measurements and colocalisation features.

## Scientific boundaries
- ROI is the current segmentation mask or whole image; this release does not provide a manual polygon ROI editor.
- Fluorescence metrics require matched acquisition settings and an appropriate background region. Saturated pixels invalidate quantitative intensity interpretation.
- Stain-positive area is a threshold-based optical measurement, not an automated biological interpretation. Luxol Fast Blue quantification is not by itself a validated myelin score.
- GFAP and c-Fos are not automatically identified as biological markers. Users must validate segmentation and thresholds against controls.
- Sholl analysis requires a user-reviewed binary neuronal trace and manually specified soma centre. Skeleton ring-component counts are a practical approximation and must be checked against overlays; this is not automatic Golgi-Cox tracing.
- Cellpose, StarDist, QuPath and Fiji/ImageJ are not bundled or executed by this release. No automated external adapter is claimed.
- 2D images only; no z-stack reconstruction, batch GUI runner, tissue atlas registration or spatial cell-type annotation.

## Validation
- Synthetic-array unit tests cover fluorescence background correction, dark-positive stain area, Sholl input/output, and animal-level aggregation.
