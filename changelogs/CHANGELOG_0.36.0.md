# v0.36.0 — Experimental Perturbation Data Validation

- Added `core_perturbation_validation.py` for loading experimental time-course observations with time, species, condition, value and optional replicate columns.
- Added control-versus-perturbed validation using the existing baseline ODE and explicit molecular perturbation simulation adapters.
- Added row-level predicted values and residuals, per-condition RMSE/MAE/R²/bias, and observed-versus-predicted effect direction comparison.
- Added an Experimental validation tab in the Simulation module with CSV loading, condition labels, explicit molecular mapping, solver selection, results display and CSV export.
- Added project history logging with source file, mapping, condition labels, observation count and summary metrics.
- Added input validation for missing columns, invalid numeric values, absent model species and missing condition labels.

## Scientific scope and limitations

- The model is simulated from its configured initial conditions; the workflow does not fit initial conditions or parameters to the imported data.
- Replicate labels and individual rows are retained, but replicate hierarchy is not statistically modelled.
- Metrics are descriptive and pooled per condition/species; no inferential p-values or confidence intervals are calculated.
- Direction agreement is not proof of causal mechanism or predictive validity.
- Units, time origins, measurement scale and model calibration must be compatible.
- Only the selected control and perturbed conditions are compared; other conditions in the file are ignored.
