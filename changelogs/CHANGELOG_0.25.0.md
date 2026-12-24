# BIOINTELLIGENCE 0.25.0

## Model Validation & Parameter Uncertainty

- Added residual summaries and residual-versus-time visualization.
- Added local normalized finite-difference parameter sensitivity diagnostics.
- Added optional residual bootstrap refitting and approximate percentile 95% intervals.
- Added independent validation dataset import and fixed-parameter evaluation without refitting.
- Added validation metrics: RMSE, MAE and R².
- Added five regression tests and documentation of uncertainty assumptions.

## Limitations

Residual bootstrap assumes exchangeable residuals and does not model time correlation or replicate
hierarchy. Intervals are approximate and not formal guarantees. Full parameter identifiability,
profile likelihood, global sensitivity, hierarchical measurement models and model selection are
not implemented. Independent validation is meaningful only when kept separate from model tuning.
