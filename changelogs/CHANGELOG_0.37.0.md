# v0.37.0 — Biological Replicate-Aware Statistical Analysis

- Added long-format CSV import requiring group, biological_replicate, time, species and value; optional technical_replicate retained.
- Technical observations are averaged within biological replicate × group × time × species before inferential analysis.
- Added Welch and ordinary one-way ANOVA with pairwise Welch tests and Holm correction.
- Added paired t-test for matched biological replicate IDs.
- Added Friedman repeated-measures test for complete biological replicate trajectories.
- Added two-way group × time ANOVA and random-intercept linear mixed-effects analysis.
- Added Replicate statistics tab in Simulation, project history logging, group summaries (mean, SD, SEM) and analysis result displays.

## Limitations
- Ordinary two-way ANOVA assumes independent observations; use mixed effects for repeated time points.
- Mixed-effects model uses random intercept only; no random slopes, nested litter/cage effects, or automatic model selection.
- No automated normality, variance, residual, outlier, or power analysis.
- Small sample sizes and model convergence require careful review.
- P-values do not establish causality.
