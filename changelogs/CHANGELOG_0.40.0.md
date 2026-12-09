# v0.40.0 — Deep-Learning Segmentation & Image-Analysis Interoperability

## Added
- `biointel/core_dl_segmentation.py`: optional external-tool discovery, image-folder validation, SHA-256 hashing, Cellpose CLI command adapter, StarDist batch script generator, QuPath measurement-export Groovy script generator, and Fiji/ImageJ batch macro generator.
- New **Deep learning & external tools** tab in Microscopy & Imaging.
- Cellpose batch execution when the CLI is installed, with stdout/stderr and exit-code reporting.
- Exportable StarDist Python script, QuPath Groovy script, and Fiji macro.
- Stable input validation and argument-list subprocess execution (no shell interpolation).

## Dependencies and limits
- Cellpose, StarDist, QuPath and Fiji/ImageJ are external and are not bundled. Their installation, model weights, GPU drivers and versions are user-managed.
- StarDist script requires `stardist`, `csbdeep`, `tifffile` and a compatible image reader in the Python environment where it is executed.
- QuPath script exports measurements for existing detections; it does not train a classifier or create cell detections.
- Fiji macro is a basic threshold/particle-analysis template. Threshold choice, channel selection, size calibration and ROI must be reviewed for each assay.
- Generated scripts are templates and should be validated against the installed application version and representative images before research use.
- No deep-learning model inference is claimed unless the external Cellpose command is actually run successfully. StarDist is script-based, not executed inside the desktop application.

## Validation
- Unit tests cover image discovery, input validation, Cellpose command construction, script generation and SHA-256.
- GUI acceptance testing requires a Windows environment with PySide6 and the external tools installed.
