# BIOINTELLIGENCE 1.27.0 — Advanced Molecular Interaction & Ensemble Intelligence

The two items this release was asked for: interaction labels that rest on
chemistry rather than distance, and an ensemble report that says what survives
across receptor conformations. No new module pages were added. The work went
into the Molecular Docking page the application already had, so docking,
structure and the ensemble path now feed one analysis.

## Added — advanced interaction chemistry (`core_interaction_chemistry.py`)

- Donor and acceptor perception instead of "it is a nitrogen or an oxygen":
  ligand features come from RDKit's chemical-feature definitions, protein
  groups from standard-residue templates that know proline has no amide
  proton and that a carboxylate oxygen cannot donate.
- Polar hydrogens are placed by Open Babel at a stated pH, so hydrogen bonds
  are tested with the real `D-H...A` angle and `H...A` distance. Where no
  hydrogens can be produced, the report says the test fell back to heavy-atom
  geometry rather than presenting the weaker test as the stronger one.
- Charges are set from model-compound pKa values at a pH the user chooses.
  A side chain whose pKa is within one unit of that pH is reported as a
  mixture, not as a state. Histidine's tautomer is reported as unresolved,
  because the coordinates do not contain it.
- Donor, acceptor and charge assignments are made consistent with each other:
  a protonated amidinium nitrogen is a donor and is no longer also offered as
  an acceptor, which previously let one atom appear as a cation in a salt
  bridge and an acceptor in a hydrogen bond in the same report.
- Aromatic ring geometry: ring planes are fitted by SVD and pi-stacking is
  classified parallel or T-shaped from the interplanar angle, with the
  centroid offset tested so two rings that are near but not facing are not
  counted.
- Salt bridges are measured between charged-group centroids with the charge
  taken from the pH, not between any nitrogen and any oxygen.
- Also detected, each with its own geometric criterion: cation-pi, halogen
  bonds (both angles tested), metal coordination, hydrophobic contacts and
  water bridges.
- Redundant contacts are refined away: a stacked ring also satisfies the
  hydrophobic criterion a dozen times over, and counting those swamped every
  figure built on the counts.
- Every criterion in the report carries the published work it comes from:
  McDonald & Thornton 1994 (hydrogen bonds), Barlow & Thornton 1983 and
  Salentin et al. 2015 (salt bridges, stacking, hydrophobic, metal, water),
  Gallivan & Dougherty 1999 (cation-pi), Auffinger et al. 2004 (halogen
  bonds), Grimsley, Scholtz & Pace 2009 (pKa values).
- Independent cross-checks against PLIP and ProLIF when they are installed,
  run in a separate process. Results are compared at residue level and the
  comparison names what each tool found that the other did not, without
  calling either side correct. When a profiler is not installed the report
  says so rather than reporting nothing found.

## Added — ensemble docking intelligence (`core_ensemble_intelligence.py`)

- Pose clustering across conformations by average-linkage hierarchical
  clustering on RMSD. Average linkage rather than single linkage, which
  chains: a string of poses each just under the cutoff from the next would
  otherwise merge into one "binding mode" spanning far more than the cutoff.
- Symmetry-corrected RMSD through RDKit, so a ring rotated onto itself is the
  same pose. Without it a phenyl flip reads as 1.8 A and splits a cluster.
- Binding-pose consistency: how many receptor conformations reproduce each
  mode, and whether the best-scoring mode is also the most reproduced. When
  those two disagree the report says so instead of choosing.
- Per-residue interaction occupancy across poses and across conformations,
  broken down by interaction type, with the residues contacted in every
  conformation listed separately.
- Score distributions per conformation: best, median, mean, interquartile
  range, spread across conformations. No Boltzmann weighting. Docking scores
  are not free energies and weighting them would produce arithmetic that
  reads as thermodynamics.
- Conformational preference reported only to a stated resolution: two
  conformations whose best scores differ by less than 1 kcal/mol are reported
  as not distinguished rather than as first and second.
- Poses are put into one coordinate frame before clustering. The same ligand
  position in two receptor files that were never superposed is two different
  places, and clustering them would report binding modes that are an artefact
  of the file frames.

## Changed

- `core_ensemble_docking.interaction_fingerprint` now types its labels with
  the chemistry above. Rows that pass are marked confirmed and carry the
  distance and angle that passed; rows that only pass the distance test stay
  marked as candidates. The Ensemble analysis table shows "Confirmed" or
  "Candidate" accordingly. On the fixture used in the tests the distance pass
  proposes two hydrophobic contacts where the chemistry confirms one.
- PDBQT poses are converted with their AutoDock atom types read properly. An
  `OA` is an oxygen; read as a plain PDB it was an unknown element and every
  oxygen acceptor in the ligand went missing.
- The Ensemble analysis report now carries an `ensemble_intelligence` section
  with the clustering, consistency, occupancy and score work above.
- The Conformation ensemble tab takes an optional ligand SMILES and a pH. A
  PDBQT does not carry bond orders, and without them aromatic rings and
  ionisable groups are inferred from atom distances and can be wrong.
- The result renderer accepts a list of sources, so modules resting on
  several published criteria can cite each one.

## Added — user interface

- A new "Interaction chemistry" tab on the Molecular Docking page, next to
  Dock. It profiles either the pose selected on the Dock tab or a pose file
  on disk, shows each interaction with the geometry that earned it, runs the
  independent cross-check, and saves the receptor and pose as one complex.

## Fixed

- The application did not start: `QDesktopServices` was imported from
  `PySide6.QtWidgets` as well as from `PySide6.QtGui` in `mod_docking.py`,
  which raised `ImportError` before any window was built.
- RDKit is now imported before Open Babel wherever both are used. In the
  other order the process dies with a segmentation fault, which cannot be
  caught and would have taken the application down with no message.
- PLIP and ProLIF run out of process. Loading PLIP after certain other
  libraries aborts the interpreter rather than raising.
- A PDB block passed as text is no longer handed to the filesystem as a
  filename, which raised `OSError: File name too long`.
- The interaction CSV writes the union of the columns present rather than the
  first row's, so rows carrying confirmed geometry no longer break the writer.
- Build files restored to the tree: `tools/doctor.py`, the PyInstaller spec
  and the three build batch files, which were missing from the 1.26.0 source.

## Scientific limitations

- An interaction list describes one geometry. It is not a measurement of
  affinity, and it does not say whether binding inhibits, activates or does
  nothing: that is not in a geometry or in a score, and is not derivable from
  them.
- pKa values are model-compound values, not computed for the structure in
  hand, so a buried or electrostatically coupled residue may be in the other
  state.
- Side-chain and ligand torsions are taken as given, so no interaction that
  would need a small rearrangement appears.
- Occupancy is a property of the pose set, not of the protein. Docking more
  poses into one conformation gives that conformation's residues more
  occupancy. It is not a binding probability and not a fraction of time in
  solution.
- Reproduction of a mode across conformations means the search found the same
  geometry again, not that the mode is correct. A systematic bias in the
  scoring function reproduces just as reliably as a real preference, and
  conformations from one prediction or one trajectory are not independent.
- Where this module and PLIP or ProLIF disagree, that is a question rather
  than a verdict: the implementations protonate differently and draw their
  cutoffs in slightly different places.
