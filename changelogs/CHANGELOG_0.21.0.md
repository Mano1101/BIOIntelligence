# BIOINTELLIGENCE 0.21.0

- Added per-chain and per-residue interface buried-SASA calculation.
- Reports total buried SASA and conventional half-sum interface area.
- Added CSV export of residue-level buried surface area.
- Added user-reviewed HADDOCK active-residue selection template export.
- Retained existing Structure Lab superposition, contact and docking tools.
- Added documentation and validation tests.

Limitations: BSA is geometric ΔSASA, not binding energy. HADDOCK integration is
template preparation only; no HADDOCK engine execution or complete AIR file
generation. Biotite-based BSA calculation requires Biotite installed.
