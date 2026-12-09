# BIOINTELLIGENCE v0.47.0

## Molecular Experimental Data & Assay Analysis

### Added
- qPCR comparative Ct workflow with technical replicate averaging, ΔCt, ΔΔCt and 2^-ΔΔCt.
- Michaelis–Menten enzyme kinetics with Km, Vmax, R² and optional Vmax-specific activity.
- Four-parameter logistic dose-response fitting with midpoint (EC50), Hill slope and R².
- CSV exports and project-history records for new workflows.

### Retained
- ELISA/Bradford/BCA standard curve fitting and unknown interpolation.
- Manual numeric Western blot densitometry with target/loading-control normalisation.
- Existing microscopy and histology features remain unchanged.

### Scientific limitations
- qPCR method assumes suitable target/reference amplification efficiencies and a validated reference gene.
- Biological samples, not technical wells, are the inferential experimental units.
- Enzyme kinetics assumes initial-rate measurements and an appropriate substrate range.
- EC50 is a fitted midpoint. IC50 interpretation depends on assay design and response definition.
- Fits are not substitutes for residual inspection, replicate-aware statistical design or independent validation.
- No image processing or automated band quantification is included.
