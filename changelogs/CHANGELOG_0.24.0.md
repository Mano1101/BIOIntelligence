# BIOINTELLIGENCE 0.24.0

## Experimental Data Integration & Model Calibration

- Added wide and long CSV time-course import with numeric/time validation and optional replicate labels.
- Added bounded nonlinear least-squares fitting for selected ODE model parameters.
- Added solver integration at observed time points and prediction/residual calculation.
- Added RMSE, MAE, R², convergence information and fitted-parameter reporting.
- Added measured-versus-fitted plots, fitted observation CSV export and fitted model export.
- Added project history provenance for calibration runs.
- Added six regression tests and scientific limitations documentation.

## Limitations

Parameter identifiability and uncertainty are not estimated. Replicate-level random effects,
confidence intervals, unit conversion, measurement normalization, model selection and
independent validation are not implemented. Fitted values are conditional estimates, not
measured biological constants.
