"""BIOINTELLIGENCE — small-molecule chemistry engine (RDKit).

Descriptors, drug-likeness rules and similarity. These are calculated
physicochemical properties and published rule sets — not trained ADMET or
toxicity models. The UI repeats that distinction.
"""
from __future__ import annotations

from rdkit import Chem, RDLogger
from rdkit.Chem import AllChem, Crippen, Descriptors, Draw, Lipinski, QED, rdMolDescriptors
from rdkit.Chem import rdFingerprintGenerator
from rdkit import DataStructs

RDLogger.DisableLog("rdApp.*")        # keep RDKit's parser noise out of the UI


def parse_molecule(text: str) -> Chem.Mol:
    """Accept SMILES, InChI or a molblock."""
    t = (text or "").strip()
    if not t:
        raise ValueError("Nothing entered.")
    mol = None
    if t.upper().startswith("INCHI="):
        mol = Chem.MolFromInchi(t)
    elif "\n" in t and ("V2000" in t or "V3000" in t):
        mol = Chem.MolFromMolBlock(t)
    if mol is None:
        mol = Chem.MolFromSmiles(t)
    if mol is None:
        raise ValueError("Could not read that structure. Check the SMILES, InChI or molblock.")
    return mol


def descriptors(mol: Chem.Mol) -> dict:
    """Physicochemical descriptors relevant to drug design."""
    return {
        "formula": rdMolDescriptors.CalcMolFormula(mol),
        "mw": Descriptors.MolWt(mol),
        "exact_mass": Descriptors.ExactMolWt(mol),
        "heavy_atoms": mol.GetNumHeavyAtoms(),
        "logp": Crippen.MolLogP(mol),
        "molar_refractivity": Crippen.MolMR(mol),
        "tpsa": Descriptors.TPSA(mol),
        "hbd": Lipinski.NumHDonors(mol),
        "hba": Lipinski.NumHAcceptors(mol),
        "rotatable_bonds": Lipinski.NumRotatableBonds(mol),
        "rings": rdMolDescriptors.CalcNumRings(mol),
        "aromatic_rings": rdMolDescriptors.CalcNumAromaticRings(mol),
        "heteroatoms": Lipinski.NumHeteroatoms(mol),
        "fraction_csp3": rdMolDescriptors.CalcFractionCSP3(mol),
        "formal_charge": Chem.GetFormalCharge(mol),
        "stereocentres": len(Chem.FindMolChiralCenters(mol, includeUnassigned=True,
                                                       useLegacyImplementation=False)),
        "qed": QED.qed(mol),
        "smiles": Chem.MolToSmiles(mol),
        "inchikey": Chem.MolToInchiKey(mol) or "",
    }


def drug_likeness(d: dict) -> dict:
    """Published rule sets. Each is a guideline from a specific dataset, not a law."""
    lip = [
        ("MW ≤ 500", d["mw"] <= 500, f"{d['mw']:.1f}"),
        ("logP ≤ 5", d["logp"] <= 5, f"{d['logp']:.2f}"),
        ("H-bond donors ≤ 5", d["hbd"] <= 5, str(d["hbd"])),
        ("H-bond acceptors ≤ 10", d["hba"] <= 10, str(d["hba"])),
    ]
    veber = [
        ("Rotatable bonds ≤ 10", d["rotatable_bonds"] <= 10, str(d["rotatable_bonds"])),
        ("TPSA ≤ 140 Å²", d["tpsa"] <= 140, f"{d['tpsa']:.1f}"),
    ]
    ghose = [
        ("160 ≤ MW ≤ 480", 160 <= d["mw"] <= 480, f"{d['mw']:.1f}"),
        ("-0.4 ≤ logP ≤ 5.6", -0.4 <= d["logp"] <= 5.6, f"{d['logp']:.2f}"),
        ("40 ≤ molar refractivity ≤ 130", 40 <= d["molar_refractivity"] <= 130,
         f"{d['molar_refractivity']:.1f}"),
        ("20 ≤ heavy atoms ≤ 70", 20 <= d["heavy_atoms"] <= 70, str(d["heavy_atoms"])),
    ]
    ro3 = [
        ("MW ≤ 300", d["mw"] <= 300, f"{d['mw']:.1f}"),
        ("logP ≤ 3", d["logp"] <= 3, f"{d['logp']:.2f}"),
        ("H-bond donors ≤ 3", d["hbd"] <= 3, str(d["hbd"])),
        ("H-bond acceptors ≤ 3", d["hba"] <= 3, str(d["hba"])),
        ("Rotatable bonds ≤ 3", d["rotatable_bonds"] <= 3, str(d["rotatable_bonds"])),
    ]
    sets = {"Lipinski (Rule of 5)": lip, "Veber": veber, "Ghose": ghose,
            "Rule of 3 (fragments)": ro3}
    out = {}
    for name, rules in sets.items():
        failed = [r for r in rules if not r[1]]
        out[name] = {"rules": rules, "n_fail": len(failed),
                     "pass": len(failed) == 0 or (name.startswith("Lipinski") and len(failed) <= 1)}
    out["_lipinski_violations"] = sum(1 for r in lip if not r[1])
    return out


def bbb_and_absorption(d: dict) -> list[tuple[str, str, str]]:
    """Rules of thumb for blood-brain barrier and oral absorption.

    These are descriptor-based heuristics from the medicinal chemistry literature,
    not predictions from a trained model.
    """
    out = []
    bbb_ok = d["tpsa"] < 90 and d["mw"] < 450 and 1 <= d["logp"] <= 4 and d["hbd"] <= 3
    out.append(("Blood-brain barrier (heuristic)",
                "plausible" if bbb_ok else "unlikely",
                "TPSA < 90 Å², MW < 450, logP 1–4, HBD ≤ 3"))
    abs_ok = d["tpsa"] <= 140 and d["rotatable_bonds"] <= 10
    out.append(("Oral absorption (Veber)", "plausible" if abs_ok else "poor",
                "TPSA ≤ 140 Å² and ≤ 10 rotatable bonds"))
    if d["tpsa"] < 60:
        gi = "high"
    elif d["tpsa"] <= 140:
        gi = "moderate"
    else:
        gi = "low"
    out.append(("GI absorption (TPSA band)", gi, f"TPSA = {d['tpsa']:.1f} Å²"))
    return out


def structure_png(mol: Chem.Mol, size=(420, 340), highlight_smarts: str = "") -> bytes:
    highlight = ()
    if highlight_smarts:
        patt = Chem.MolFromSmarts(highlight_smarts)
        if patt is not None:
            match = mol.GetSubstructMatch(patt)
            highlight = tuple(match)
    d2d = Draw.rdMolDraw2D.MolDraw2DCairo(size[0], size[1])
    opts = d2d.drawOptions()
    opts.clearBackground = True
    opts.setBackgroundColour((1, 1, 1, 1))
    Draw.rdMolDraw2D.PrepareAndDrawMolecule(d2d, mol, highlightAtoms=highlight)
    d2d.FinishDrawing()
    return d2d.GetDrawingText()


_FPGEN = rdFingerprintGenerator.GetMorganGenerator(radius=2, fpSize=2048)


def fingerprint(mol: Chem.Mol):
    return _FPGEN.GetFingerprint(mol)


def tanimoto(mol_a: Chem.Mol, mol_b: Chem.Mol) -> float:
    """Tanimoto similarity on Morgan (ECFP4-like) fingerprints."""
    return float(DataStructs.TanimotoSimilarity(fingerprint(mol_a), fingerprint(mol_b)))


def similarity_table(query: Chem.Mol, others: list[tuple[str, str]]) -> list[dict]:
    """others: [(name, smiles)]. Returns rows sorted by similarity."""
    fq = fingerprint(query)
    rows = []
    for name, smi in others:
        m = Chem.MolFromSmiles(smi)
        if m is None:
            rows.append({"name": name, "smiles": smi, "similarity": float("nan"),
                         "error": "could not parse"})
            continue
        rows.append({"name": name, "smiles": Chem.MolToSmiles(m),
                     "similarity": float(DataStructs.TanimotoSimilarity(fq, fingerprint(m))),
                     "mw": Descriptors.MolWt(m), "logp": Crippen.MolLogP(m), "error": ""})
    rows.sort(key=lambda r: (r["similarity"] if r["similarity"] == r["similarity"] else -1),
              reverse=True)
    return rows


# Common reactive / problematic substructures. This is a short, transparent list,
# not the full PAINS catalogue.
ALERTS = [
    ("Michael acceptor (enone)", "[CX3]=[CX3][CX3]=[OX1]"),
    ("Aldehyde", "[CX3H1](=O)[#6]"),
    ("Epoxide", "C1OC1"),
    ("Nitro group", "[NX3](=O)=O"),
    ("Azide", "[NX1]~[NX2]~[NX2]"),
    ("Acyl halide", "[CX3](=[OX1])[F,Cl,Br,I]"),
    ("Isocyanate", "[NX2]=[CX2]=[OX1]"),
    ("Thiol", "[SX2H]"),
    ("Hydrazine", "[NX3][NX3]"),
    ("Quinone", "O=C1C=CC(=O)C=C1"),
    ("Aromatic nitro", "c[NX3](=O)=O"),
    ("Alkyl halide", "[CX4][Cl,Br,I]"),
]


def structural_alerts(mol: Chem.Mol) -> list[str]:
    hits = []
    for name, smarts in ALERTS:
        patt = Chem.MolFromSmarts(smarts)
        if patt is not None and mol.HasSubstructMatch(patt):
            hits.append(name)
    return hits


def to_3d_molblock(mol: Chem.Mol, seed: int = 0xC0FFEE) -> str:
    """Add hydrogens, embed a 3D conformer and minimise with MMFF (or UFF)."""
    m = Chem.AddHs(mol)
    params = AllChem.ETKDGv3()
    params.randomSeed = seed
    if AllChem.EmbedMolecule(m, params) != 0:
        raise ValueError("Could not generate a 3D conformer for this molecule.")
    try:
        AllChem.MMFFOptimizeMolecule(m, maxIters=2000)
    except Exception:
        try:
            AllChem.UFFOptimizeMolecule(m, maxIters=2000)
        except Exception:
            pass
    return Chem.MolToMolBlock(m)


EXAMPLES = {
    "Aspirin": "CC(=O)Oc1ccccc1C(=O)O",
    "Caffeine": "Cn1cnc2c1c(=O)n(C)c(=O)n2C",
    "Imatinib": "Cc1ccc(NC(=O)c2ccc(CN3CCN(C)CC3)cc2)cc1Nc1nccc(-c2cccnc2)n1",
    "Doxorubicin": "COc1cccc2c1C(=O)c1c(O)c3c(c(O)c1C2=O)CC(O)(C(=O)CO)CC3OC1CC(N)C(O)C(C)O1",
    "Paracetamol": "CC(=O)Nc1ccc(O)cc1",
    "Curcumin": "COc1cc(/C=C/C(=O)CC(=O)/C=C/c2ccc(O)c(OC)c2)ccc1O",
    "Metformin": "CN(C)C(=N)N=C(N)N",
    "Nutlin-3a (MDM2 inhibitor)":
        "CC(C)Oc1cc(ccc1C#N)C1(C(=O)N(C1c1ccc(Cl)cc1)c1ccc(Cl)cc1)C",
}


# ---------------------------------------------------------------------------
# Batch screening and substructure search
# ---------------------------------------------------------------------------
def parse_smarts(text: str) -> Chem.Mol:
    """Parse a SMARTS query and reject empty/invalid patterns."""
    query = (text or "").strip()
    if not query:
        raise ValueError("Enter a SMARTS query.")
    patt = Chem.MolFromSmarts(query)
    if patt is None or patt.GetNumAtoms() == 0:
        raise ValueError("Invalid SMARTS query. Check atom, bond and ring syntax.")
    return patt


def substructure_matches(query_smarts: str, compounds: list[tuple[str, str]],
                         use_chirality: bool = False) -> list[dict]:
    """Search a named SMILES collection for a SMARTS substructure."""
    patt = parse_smarts(query_smarts)
    rows = []
    for name, smiles in compounds:
        try:
            mol = parse_molecule(smiles)
            matches = mol.GetSubstructMatches(patt, useChirality=use_chirality,
                                               uniquify=True)
            rows.append({
                "name": str(name), "smiles": Chem.MolToSmiles(mol),
                "match": bool(matches), "match_count": len(matches),
                "atom_indices": [list(x) for x in matches[:25]], "error": "",
            })
        except Exception as exc:
            rows.append({"name": str(name), "smiles": str(smiles), "match": False,
                         "match_count": 0, "atom_indices": [],
                         "error": str(exc)})
    return rows


def batch_descriptors(compounds: list[tuple[str, str]]) -> list[dict]:
    """Calculate the same RDKit descriptor panel for a list of named structures."""
    out = []
    for name, structure in compounds:
        try:
            mol = parse_molecule(structure)
            d = descriptors(mol)
            d.update({"name": str(name), "input": str(structure), "error": ""})
        except Exception as exc:
            d = {"name": str(name), "input": str(structure), "error": str(exc)}
        out.append(d)
    return out


def read_compound_file(path: str, name_column: str = "", smiles_column: str = "") -> list[tuple[str, str]]:
    """Read compound collections from CSV/TSV/TXT or SDF/MOL using RDKit.

    CSV/TSV: columns are auto-detected by common names or may be supplied.
    TXT: each non-empty line is SMILES, optionally 'name, SMILES'.
    SDF/MOL: molecule properties are retained as compound names when available.
    """
    from pathlib import Path
    p = Path(path)
    suffix = p.suffix.lower()
    compounds = []
    if suffix in {".sdf", ".sd"}:
        supplier = Chem.SDMolSupplier(str(p), removeHs=False)
        for i, mol in enumerate(supplier, 1):
            if mol is None:
                compounds.append((f"Record {i}", ""))
                continue
            name = mol.GetProp("_Name") if mol.HasProp("_Name") else f"Record {i}"
            compounds.append((name, Chem.MolToSmiles(Chem.RemoveHs(mol))))
    elif suffix == ".mol":
        mol = Chem.MolFromMolFile(str(p), removeHs=False)
        if mol is None:
            raise ValueError("Could not parse the MOL file.")
        compounds.append((p.stem, Chem.MolToSmiles(Chem.RemoveHs(mol))))
    elif suffix in {".csv", ".tsv", ".txt"}:
        if suffix == ".txt":
            with open(p, encoding="utf-8-sig", errors="replace") as fh:
                lines = [line.strip() for line in fh if line.strip() and not line.lstrip().startswith("#")]
            for i, line in enumerate(lines, 1):
                if "," in line:
                    name, smi = line.split(",", 1)
                else:
                    name, smi = f"Compound {i}", line
                compounds.append((name.strip(), smi.strip()))
        else:
            import csv
            delimiter = "\t" if suffix == ".tsv" else ","
            with open(p, encoding="utf-8-sig", newline="") as fh:
                reader = csv.DictReader(fh, delimiter=delimiter)
                if not reader.fieldnames:
                    raise ValueError("The compound table has no header row.")
                fields = list(reader.fieldnames)
                smi_col = smiles_column or next(
                    (c for c in fields if any(k in c.lower() for k in
                     ("smiles", "canonical_smiles", "isomeric_smiles", "structure"))), "")
                name_col = name_column or next(
                    (c for c in fields if c != smi_col and any(k in c.lower()
                     for k in ("name", "compound", "id", "molecule"))), "")
                if not smi_col:
                    raise ValueError("Could not identify a SMILES column. Name it 'SMILES' or choose a supported table.")
                for i, row in enumerate(reader, 1):
                    smi = (row.get(smi_col) or "").strip()
                    if smi:
                        name = (row.get(name_col) or "").strip() if name_col else ""
                        compounds.append((name or f"Compound {i}", smi))
    else:
        raise ValueError("Supported compound files: CSV, TSV, TXT, SDF, SD and MOL.")
    if not compounds:
        raise ValueError("No compounds were found in the selected file.")
    return compounds


def export_sdf(compounds: list[tuple[str, str]], path: str,
               generate_3d: bool = False) -> int:
    """Write valid structures to SDF; optionally generate and minimise 3D conformers."""
    writer = Chem.SDWriter(str(path))
    written = 0
    try:
        for name, smiles in compounds:
            mol = parse_molecule(smiles)
            mol.SetProp("_Name", str(name))
            if generate_3d:
                m3d = Chem.AddHs(mol)
                params = AllChem.ETKDGv3()
                params.randomSeed = 0xC0FFEE + written
                if AllChem.EmbedMolecule(m3d, params) != 0:
                    continue
                if AllChem.MMFFHasAllMoleculeParams(m3d):
                    AllChem.MMFFOptimizeMolecule(m3d, maxIters=1500)
                elif AllChem.UFFHasAllMoleculeParams(m3d):
                    AllChem.UFFOptimizeMolecule(m3d, maxIters=1500)
                mol = m3d
            writer.write(mol)
            written += 1
    finally:
        writer.close()
    return written


def validate_structure(smiles: str) -> dict:
    """Return canonical identity and sanitisation diagnostics for a SMILES string."""
    raw = (smiles or "").strip()
    if not raw:
        raise ValueError("Enter a SMILES structure.")
    mol = Chem.MolFromSmiles(raw, sanitize=False)
    if mol is None:
        raise ValueError("SMILES could not be parsed.")
    problems = Chem.DetectChemistryProblems(mol)
    try:
        Chem.SanitizeMol(mol)
        valid = True
        sanitisation_error = ""
    except Exception as exc:
        valid = False
        sanitisation_error = str(exc)
    if not valid:
        raise ValueError(f"Structure parsed but failed RDKit sanitisation: {sanitisation_error}")
    return {
        "valid": True, "canonical_smiles": Chem.MolToSmiles(mol),
        "isomeric_smiles": Chem.MolToSmiles(mol, isomericSmiles=True),
        "formula": rdMolDescriptors.CalcMolFormula(mol),
        "inchikey": Chem.MolToInchiKey(mol) or "",
        "warnings": [str(p.GetType()) + ": " + p.Message() for p in problems],
    }
