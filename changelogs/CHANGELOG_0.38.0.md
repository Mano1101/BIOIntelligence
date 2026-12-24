# v0.38.0 — Advanced Experimental Design & Power Analysis

- Added `core_advanced_design.py` with independent two-group and paired t-test power/sample-size estimates.
- Added factorial omnibus power approximation across the specified number of cells, with explicit warning that main effects/interactions are not separately powered.
- Added attrition adjustment and factorial group enumeration.
- Added reproducible seeded animal allocation with optional sex/litter stratification and individual-animal or whole-cage allocation.
- Added Advanced design & randomisation tab to Experimental Design.
- Added allocation CSV export and project history provenance for power calculations and allocations.
- Added validation tests for sample size, factorial cells, deterministic allocation, sex balance, cage integrity and export.

## Limitations
- Power calculations depend on the assumed effect size and statistical model.
- Factorial omnibus approximation is not a contrast-specific interaction power calculation.
- Allocation cannot account automatically for all nested structures or cage/litter clustering.
- No mixed-model simulation power or optimal block allocation is included.
