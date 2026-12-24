"""FoldStudio core: sequence handling, structure parsing and confidence analysis.

No GUI code here, so everything can be tested on its own.
"""
from __future__ import annotations

import csv
import io
import json
import re
from dataclasses import dataclass, field

AA20 = "ACDEFGHIKLMNPQRSTVWY"
THREE_TO_ONE = {
    "ALA": "A", "ARG": "R", "ASN": "N", "ASP": "D", "CYS": "C", "GLN": "Q",
    "GLU": "E", "GLY": "G", "HIS": "H", "ILE": "I", "LEU": "L", "LYS": "K",
    "MET": "M", "PHE": "F", "PRO": "P", "SER": "S", "THR": "T", "TRP": "W",
    "TYR": "Y", "VAL": "V", "SEC": "U", "PYL": "O", "MSE": "M",
}
# Average residue masses (Da, residue = amino acid minus water)
RESIDUE_MASS = {
    "A": 71.0788, "R": 156.1875, "N": 114.1038, "D": 115.0886, "C": 103.1388,
    "E": 129.1155, "Q": 128.1307, "G": 57.0519, "H": 137.1411, "I": 113.1594,
    "L": 113.1594, "K": 128.1741, "M": 131.1926, "F": 147.1766, "P": 97.1167,
    "S": 87.0782, "T": 101.1051, "W": 186.2132, "Y": 163.1760, "V": 99.1326,
}
WATER = 18.01528

# Confidence bands used for predicted structures (pLDDT, 0-100)
BANDS = [
    ("Very high", 90, 101, "#0053D6"),
    ("Confident", 70, 90, "#65CBF3"),
    ("Low", 50, 70, "#FFDB13"),
    ("Very low", 0, 50, "#FF7D45"),
]


def band_of(plddt: float) -> str:
    for name, lo, hi, _ in BANDS:
        if lo <= plddt < hi:
            return name
    return "Very low"


# ----------------------------------------------------------------- sequence
@dataclass
class SequenceRecord:
    name: str
    sequence: str


def parse_sequence_input(text: str) -> list[SequenceRecord]:
    """Accept FASTA (one or more records) or a bare sequence."""
    text = text.strip()
    if not text:
        return []
    records: list[SequenceRecord] = []
    if text.startswith(">"):
        name, buf = None, []
        for line in text.splitlines():
            line = line.strip()
            if line.startswith(">"):
                if name is not None:
                    records.append(SequenceRecord(name, clean_sequence("".join(buf))))
                name, buf = line[1:].strip() or "query", []
            elif line:
                buf.append(line)
        if name is not None:
            records.append(SequenceRecord(name, clean_sequence("".join(buf))))
    else:
        records.append(SequenceRecord("query", clean_sequence(text)))
    return records


def clean_sequence(seq: str) -> str:
    return re.sub(r"[\s\d\*\-]", "", seq).upper()


def validate_protein(seq: str) -> list[str]:
    """Return a list of problems (empty list = OK)."""
    problems = []
    if not seq:
        return ["Sequence is empty."]
    bad = sorted({c for c in seq if c not in AA20 + "XUO"})
    if bad:
        problems.append("Invalid characters: " + ", ".join(bad))
    if set(seq) <= set("ACGTUN") and len(seq) > 10:
        problems.append("This looks like a DNA/RNA sequence. Please give a protein (amino acid) sequence.")
    if len(seq) < 10:
        problems.append("Sequence is too short (minimum 10 residues).")
    return problems


def molecular_weight(seq: str) -> float:
    return sum(RESIDUE_MASS.get(c, 110.0) for c in seq) + WATER


def composition(seq: str) -> dict[str, float]:
    n = len(seq) or 1
    return {aa: 100.0 * seq.count(aa) / n for aa in AA20}


# ---------------------------------------------------------------- structure
@dataclass
class Residue:
    chain: str
    number: int
    icode: str
    name: str
    plddt: float  # value of the B-factor column on the CA atom

    @property
    def one(self) -> str:
        return THREE_TO_ONE.get(self.name, "X")


@dataclass
class Structure:
    title: str
    pdb_text: str
    residues: list[Residue] = field(default_factory=list)
    source: str = ""           # "ESMFold", "AlphaFold DB", "File"
    meta: dict = field(default_factory=dict)
    pae: list[list[float]] | None = None
    is_prediction: bool = True

    @property
    def sequence(self) -> str:
        return "".join(r.one for r in self.residues)

    @property
    def chains(self) -> list[str]:
        out = []
        for r in self.residues:
            if r.chain not in out:
                out.append(r.chain)
        return out

    def plddt_values(self) -> list[float]:
        return [r.plddt for r in self.residues]


def _normalise_plddt(residues: list[Residue]) -> None:
    """Some servers store pLDDT as 0-1; convert to 0-100."""
    if residues and max(r.plddt for r in residues) <= 1.0001:
        for r in residues:
            r.plddt *= 100.0


def parse_pdb(text: str, title: str = "structure") -> Structure:
    residues: list[Residue] = []
    seen = set()
    model_count = 0
    for line in text.splitlines():
        rec = line[:6]
        if rec.startswith("MODEL"):
            model_count += 1
            if model_count > 1:
                break
        if rec not in ("ATOM  ", "HETATM"):
            continue
        if line[12:16].strip() != "CA":
            continue
        resname = line[17:20].strip()
        if rec == "HETATM" and resname not in THREE_TO_ONE:
            continue
        chain = line[21].strip() or "A"
        try:
            num = int(line[22:26])
        except ValueError:
            continue
        icode = line[26].strip()
        key = (chain, num, icode)
        if key in seen:
            continue  # alternate locations
        seen.add(key)
        try:
            b = float(line[60:66])
        except ValueError:
            b = 0.0
        residues.append(Residue(chain, num, icode, resname, b))
    if not residues:
        raise ValueError("No protein residues (CA atoms) found in this file.")
    _normalise_plddt(residues)
    return Structure(title=title, pdb_text=text, residues=residues)


def cif_to_pdb(text: str) -> str:
    """Minimal mmCIF -> PDB conversion (atom_site loop only), enough for viewing
    and analysis of single-model predicted structures."""
    lines = text.splitlines()
    cols: list[str] = []
    rows: list[list[str]] = []
    i = 0
    while i < len(lines):
        if lines[i].strip() == "loop_" and i + 1 < len(lines) and lines[i + 1].strip().startswith("_atom_site."):
            i += 1
            while i < len(lines) and lines[i].strip().startswith("_atom_site."):
                cols.append(lines[i].strip().split(".", 1)[1].split()[0])
                i += 1
            while i < len(lines):
                s = lines[i].strip()
                if not s or s.startswith("#") or s.startswith("loop_") or s.startswith("_"):
                    break
                rows.append(_cif_split(s))
                i += 1
            break
        i += 1
    if not cols:
        raise ValueError("No _atom_site table found in this mmCIF file.")
    ix = {c: k for k, c in enumerate(cols)}

    def g(row, *names, default=""):
        for n in names:
            if n in ix and ix[n] < len(row):
                v = row[ix[n]]
                return default if v in ("?", ".") else v
        return default

    out = []
    serial = 0
    first_model = None
    for row in rows:
        model = g(row, "pdbx_PDB_model_num", default="1")
        if first_model is None:
            first_model = model
        if model != first_model:
            break
        serial += 1
        group = g(row, "group_PDB", default="ATOM")
        atom = g(row, "auth_atom_id", "label_atom_id")
        resn = g(row, "auth_comp_id", "label_comp_id")
        chain = g(row, "auth_asym_id", "label_asym_id", default="A")[:1]
        resi = g(row, "auth_seq_id", "label_seq_id", default="0")
        icode = g(row, "pdbx_PDB_ins_code")[:1]
        x, y, z = (float(g(row, k, default="0")) for k in ("Cartn_x", "Cartn_y", "Cartn_z"))
        occ = float(g(row, "occupancy", default="1"))
        b = float(g(row, "B_iso_or_equiv", default="0"))
        el = g(row, "type_symbol")
        an = atom if len(atom) == 4 else " " + atom.ljust(3)
        out.append(
            f"{group:<6}{serial % 100000:>5} {an:<4} {resn:>3} {chain:1}{int(resi):>4}{icode:1}   "
            f"{x:>8.3f}{y:>8.3f}{z:>8.3f}{occ:>6.2f}{b:>6.2f}          {el:>2}"
        )
    out.append("END")
    return "\n".join(out) + "\n"


def _cif_split(s: str) -> list[str]:
    out, i, n = [], 0, len(s)
    while i < n:
        if s[i].isspace():
            i += 1
            continue
        if s[i] in "'\"":
            q = s[i]
            j = s.find(q, i + 1)
            j = n if j == -1 else j
            out.append(s[i + 1:j])
            i = j + 1
        else:
            j = i
            while j < n and not s[j].isspace():
                j += 1
            out.append(s[i:j])
            i = j
    return out


def load_structure_file(path: str) -> Structure:
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        text = fh.read()
    name = re.split(r"[\\/]", path)[-1]
    if path.lower().endswith((".cif", ".mmcif")):
        text = cif_to_pdb(text)
    st = parse_pdb(text, title=name)
    st.source = "File"
    # Heuristic: experimental structures have B-factors that are not pLDDT.
    vals = st.plddt_values()
    looks_pred = all(0 <= v <= 100 for v in vals) and ("ALPHAFOLD" in text.upper() or "ESMFOLD" in text.upper()
                                                         or name.upper().startswith("AF-") or _mostly_high(vals))
    st.is_prediction = looks_pred
    return st


def _mostly_high(vals: list[float]) -> bool:
    if not vals:
        return False
    return sum(vals) / len(vals) > 40 and max(vals) <= 100


# ---------------------------------------------------------------- PAE
def parse_pae(data) -> list[list[float]]:
    """Accept the different PAE JSON layouts used by AlphaFold DB / ColabFold."""
    if isinstance(data, (str, bytes)):
        data = json.loads(data)
    if isinstance(data, list) and data and isinstance(data[0], dict):
        data = data[0]
    if isinstance(data, list) and data and isinstance(data[0], list):
        return [[float(v) for v in row] for row in data]  # bare matrix
    if isinstance(data, dict):
        if "predicted_aligned_error" in data:
            return [[float(v) for v in row] for row in data["predicted_aligned_error"]]
        if "pae" in data:
            return [[float(v) for v in row] for row in data["pae"]]
        if "residue1" in data and "distance" in data:
            n = max(data["residue1"])
            m = [[0.0] * n for _ in range(n)]
            for a, b, d in zip(data["residue1"], data["residue2"], data["distance"]):
                m[a - 1][b - 1] = float(d)
            return m
    raise ValueError("Unrecognised PAE file format.")


# ---------------------------------------------------------------- analysis
def confidence_summary(st: Structure) -> dict:
    vals = st.plddt_values()
    n = len(vals)
    counts = {name: 0 for name, *_ in BANDS}
    for v in vals:
        counts[band_of(v)] += 1
    seq = st.sequence
    return {
        "residues": n,
        "chains": len(st.chains),
        "mean_plddt": sum(vals) / n if n else 0.0,
        "min_plddt": min(vals) if vals else 0.0,
        "max_plddt": max(vals) if vals else 0.0,
        "band_counts": counts,
        "band_percent": {k: 100.0 * c / n if n else 0 for k, c in counts.items()},
        "mw_kda": molecular_weight(seq) / 1000.0,
        "low_regions": low_confidence_regions(st),
    }


def low_confidence_regions(st: Structure, cutoff: float = 50.0, min_len: int = 5) -> list[tuple[str, int, int]]:
    """Stretches of residues below cutoff (often disordered regions)."""
    out = []
    start = prev = None
    chain = None
    for r in st.residues:
        low = r.plddt < cutoff
        if low and start is not None and r.chain == chain and r.number == prev + 1:
            prev = r.number
            continue
        if start is not None and prev - start + 1 >= min_len:
            out.append((chain, start, prev))
        start = prev = chain = None
        if low:
            start = prev = r.number
            chain = r.chain
    if start is not None and prev - start + 1 >= min_len:
        out.append((chain, start, prev))
    return out


def residues_csv(st: Structure) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    label = "pLDDT" if st.is_prediction else "B-factor"
    w.writerow(["Chain", "Residue_no", "Residue", "One_letter", label, "Confidence"])
    for r in st.residues:
        w.writerow([r.chain, f"{r.number}{r.icode}", r.name, r.one, f"{r.plddt:.2f}",
                    band_of(r.plddt) if st.is_prediction else ""])
    return buf.getvalue()


def to_fasta(name: str, seq: str, width: int = 60) -> str:
    return ">" + name + "\n" + "\n".join(seq[i:i + width] for i in range(0, len(seq), width)) + "\n"
