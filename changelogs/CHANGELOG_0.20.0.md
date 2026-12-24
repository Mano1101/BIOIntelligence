# BIOINTELLIGENCE 0.20.0

## Protein–protein interface analysis

- Extended Structure Lab's Contacts & Interfaces workflow with residue-pair contact mapping from all-atom distances.
- Reports minimum inter-chain atom distance and number of close atom pairs per residue pair.
- Lists N/O/S atom-pair proximity candidates under a configurable polar distance threshold. These are not confirmed hydrogen bonds because donor/acceptor identity and angular geometry are not fully evaluated.
- Lists conventional charged side-chain atom-pair salt-bridge candidates using atom names and distance only.
- Adds an interface contact table and CSV export with contact class, residue/atom identifiers, distance and interpretation note.
- Saves summary counts and cutoffs to project analysis history.

## Limitations

- This is coordinate-based interface geometry, not proof of a biological protein-protein interaction.
- Biological assembly, crystal packing, oligomeric state, missing loops, alternate conformations, protonation and experimental context must be reviewed.
- Polar contacts are not confirmed hydrogen bonds; no explicit hydrogen placement or donor-hydrogen-acceptor angle analysis is performed.
- Salt-bridge candidates are distance-based and do not calculate electrostatic energy or pKa.
- No buried surface area, interface free energy, PISA-like biological assembly assessment, protein-protein docking engine, HADDOCK scoring or mutational free-energy prediction is included.
- Biotite is an optional dependency required for structure parsing and this interface analysis.
