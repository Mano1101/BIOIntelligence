# v0.35.0 — Molecular perturbation prediction engine

- Added `core_molecular_perturbation.py` to translate explicitly user-mapped biological interventions into existing ODE model actions.
- Supports gene knockout (explicit reaction block), gene knockdown/overexpression (user-mapped parameter or initial-species scaling), receptor activation/inhibition, and phosphorylation increase/decrease (explicit model mapping).
- Added baseline-vs-perturbed simulation with readout trajectory, endpoint values and fold change, reusing the established ODE engine.
- Added a dedicated Molecular perturbation tab in the Simulation module with target, intervention, mapping, model element, magnitude, readout, solver and time controls.
- Mapping validation rejects incompatible intervention types, unknown model elements and invalid magnitudes.
- Scenario metadata records the user's mapping and distinguishes model-generated predictions from measured biological responses.

## Scientific scope and limitations

- BIOINTELLIGENCE does not infer which model parameter/species/reaction represents a gene, receptor or phosphosite. The user must supply that mapping.
- Knockout is represented as blocking the selected reaction only; it is not a gene knockout unless the model captures the gene's complete functional contribution.
- Knockdown and overexpression are represented by scaling a selected model parameter or initial species. These abstractions do not automatically model transcription, translation, degradation, feedback or compensation.
- Receptor and phosphorylation interventions are model-dependent mathematical scenarios, not experimentally established effects.
- No automatic conversion of mechanism networks into kinetic ODEs, no parameter estimation from perturbation data, and no causal or clinical prediction claims.
