# BIOINTELLIGENCE 0.10.0 — Chemistry workflow expansion

## Added
- SMARTS substructure search with optional stereochemical matching.
- Batch RDKit descriptor screening for CSV, TSV, TXT, SDF/SD and MOL inputs.
- SDF export with optional ETKDG conformer generation and MMFF/UFF minimisation.
- SMILES validation with canonical and isomeric SMILES, formula and InChIKey.
- Batch descriptor and substructure CSV export.
- Chemistry workflow documentation and explicit computational-prediction limitations.

## Retained and integrated
- Single-molecule descriptors and structure depiction.
- Lipinski, Veber, Ghose and Rule-of-3 panels.
- Morgan radius-2 fingerprints and Tanimoto similarity.
- 2D structure image and 3D MOL export.

## Automated validation
- Full suite: 59 tests passed.
- RDKit chemistry tests: 8 new deterministic tests.
- Python syntax compilation: release check required.
- Windows GUI acceptance and large-library performance validation remain pending.

## Scientific limitations
- Calculated descriptors are not measured physicochemical data.
- Rule-of-five/BBB/absorption outputs are heuristics, not trained ADMET predictions.
- SMARTS match and fingerprint similarity do not prove biological activity or target binding.
- ETKDG/MMFF/UFF conformers are computational models, not experimental structures.
