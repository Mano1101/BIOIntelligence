"""External peptide-spectrum search engine integration and PSM QC.

BIOINTELLIGENCE orchestrates separately installed search engines. It does not
reimplement spectral scoring, peptide-spectrum matching or protein inference.
"""
from __future__ import annotations

from pathlib import Path
import csv
import hashlib
import os
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET
import pandas as pd
import numpy as np


def parse_fasta(path: str) -> list[tuple[str, str]]:
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(path)
    records, header, chunks = [], None, []
    with p.open("r", encoding="utf-8", errors="replace") as handle:
        for line_no, line in enumerate(handle, 1):
            line = line.strip()
            if not line:
                continue
            if line.startswith(">"):
                if header is not None:
                    seq = "".join(chunks).upper()
                    if not seq:
                        raise ValueError(f"Empty FASTA sequence for '{header}'.")
                    records.append((header, seq))
                header, chunks = line[1:].strip(), []
                if not header:
                    raise ValueError(f"Empty FASTA header at line {line_no}.")
            else:
                if header is None:
                    raise ValueError("FASTA sequence data found before the first '>' header.")
                seq = re.sub(r"\s+", "", line).upper()
                if not re.fullmatch(r"[ACDEFGHIKLMNPQRSTVWYBXZJUO*.-]+", seq):
                    raise ValueError(f"Invalid amino-acid character at line {line_no}.")
                chunks.append(seq.replace("*", ""))
    if header is not None:
        seq = "".join(chunks).upper()
        if not seq:
            raise ValueError(f"Empty FASTA sequence for '{header}'.")
        records.append((header, seq))
    if not records:
        raise ValueError("No FASTA records found.")
    ids = [h.split()[0] for h, _ in records]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate FASTA identifiers found. Make headers unique before searching.")
    return records


def _reverse_preserve_terminus(sequence: str, enzyme: str = "trypsin") -> str:
    """Generate deterministic protein-level reverse decoy, preserving cleavage end."""
    if enzyme.lower() in {"trypsin", "trypsin/p"}:
        if sequence and sequence[-1] in "KR":
            return sequence[:-1][::-1] + sequence[-1]
        return sequence[::-1]
    if enzyme.lower() == "lys-c":
        if sequence and sequence[-1] == "K":
            return sequence[:-1][::-1] + "K"
        return sequence[::-1]
    if enzyme.lower() == "arg-c":
        if sequence and sequence[-1] == "R":
            return sequence[:-1][::-1] + "R"
        return sequence[::-1]
    # For other enzymes the search engine's own decoy generator is preferable.
    return sequence[::-1]


def create_target_decoy_fasta(input_fasta: str, output_fasta: str,
                              decoy_prefix: str = "DECOY_", enzyme: str = "trypsin") -> dict:
    """Write target+reversed-decoy database; preserve target headers and add decoy prefix."""
    if not decoy_prefix or any(c.isspace() for c in decoy_prefix):
        raise ValueError("Decoy prefix must be non-empty and contain no whitespace.")
    records = parse_fasta(input_fasta)
    out = Path(output_fasta)
    out.parent.mkdir(parents=True, exist_ok=True)
    target_ids = {h.split()[0] for h, _ in records}
    decoy_ids = set()
    with out.open("w", encoding="utf-8", newline="\n") as handle:
        for header, seq in records:
            handle.write(f">{header}\n")
            for i in range(0, len(seq), 60):
                handle.write(seq[i:i+60] + "\n")
        for header, seq in records:
            first, *rest = header.split(maxsplit=1)
            decoy_id = decoy_prefix + first
            if decoy_id in decoy_ids or decoy_id in target_ids:
                raise ValueError(f"Generated decoy identifier collides with an existing FASTA identifier: {decoy_id}")
            decoy_ids.add(decoy_id)
            decoy_header = " ".join([decoy_id] + rest)
            decoy = _reverse_preserve_terminus(seq, enzyme)
            handle.write(f">{decoy_header}\n")
            for i in range(0, len(decoy), 60):
                handle.write(decoy[i:i+60] + "\n")
    return {
        "target_records": len(records), "decoy_records": len(records),
        "total_records": len(records) * 2, "decoy_prefix": decoy_prefix,
        "enzyme": enzyme, "output_fasta": str(out),
        "sha256": hashlib.sha256(out.read_bytes()).hexdigest(),
        "note": "Protein-level reversed decoys. For non-tryptic enzymes, verify engine-specific decoy strategy.",
    }



def in_silico_digest(sequence: str, enzyme: str = "trypsin", missed_cleavages: int = 2,
                     min_length: int = 7, max_length: int = 60) -> list[dict]:
    """Simple sequence digest for QA/coverage planning; search engine performs actual digestion."""
    seq = re.sub(r"\s+", "", (sequence or "").upper())
    if not seq or not re.fullmatch(r"[ACDEFGHIKLMNPQRSTVWYBXZJUO]+", seq):
        raise ValueError("Enter a valid amino-acid sequence for in-silico digestion.")
    if missed_cleavages < 0 or min_length < 1 or max_length < min_length:
        raise ValueError("Invalid digestion length or missed-cleavage settings.")
    enzyme_key = enzyme.lower()
    if enzyme_key in {"trypsin", "trypsin/p"}:
        cuts = [i + 1 for i, aa in enumerate(seq[:-1]) if aa in "KR" and
                (enzyme_key == "trypsin/p" or seq[i + 1] != "P")]
    elif enzyme_key == "lys-c":
        cuts = [i + 1 for i, aa in enumerate(seq[:-1]) if aa == "K"]
    elif enzyme_key == "arg-c":
        cuts = [i + 1 for i, aa in enumerate(seq[:-1]) if aa == "R"]
    elif enzyme_key == "glu-c":
        cuts = [i + 1 for i, aa in enumerate(seq[:-1]) if aa == "E"]
    elif enzyme_key == "asp-n":
        cuts = [i for i, aa in enumerate(seq) if aa == "D" and i > 0]
    else:
        raise ValueError(f"Unsupported local digest enzyme: {enzyme}")
    boundaries = [0] + sorted(set(cuts)) + [len(seq)]
    peptides = []
    for i in range(len(boundaries) - 1):
        for missed in range(missed_cleavages + 1):
            j = i + missed + 1
            if j >= len(boundaries):
                break
            start, end = boundaries[i], boundaries[j]
            peptide = seq[start:end]
            if min_length <= len(peptide) <= max_length:
                peptides.append({"peptide": peptide, "start": start + 1, "end": end,
                                 "missed_cleavages": missed})
    return peptides

def patch_parameter_file(template_path: str, output_path: str, updates: dict[str, str],
                         comment_prefixes: tuple[str, ...] = ("#", ";")) -> str:
    """Patch key=value lines in an engine template while preserving other settings."""
    src = Path(template_path)
    if not src.exists():
        raise FileNotFoundError(template_path)
    lines = src.read_text(encoding="utf-8", errors="replace").splitlines()
    seen = set()
    out_lines = []
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith(comment_prefixes) or "=" not in line:
            out_lines.append(line)
            continue
        key = line.split("=", 1)[0].strip()
        if key in updates:
            out_lines.append(f"{key} = {updates[key]}")
            seen.add(key)
        else:
            out_lines.append(line)
    for key, value in updates.items():
        if key not in seen:
            out_lines.append(f"{key} = {value}")
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    Path(output_path).write_text("\n".join(out_lines) + "\n", encoding="utf-8")
    return str(output_path)


def build_comet_params(template_path: str, output_path: str, database: str,
                       threads: int = 4, decoy_prefix: str = "DECOY_") -> str:
    updates = {
        "database_name": str(Path(database).resolve()),
        "num_threads": str(max(1, int(threads))),
        "output_pepxmlfile": "1",
        "output_txtfile": "1",
        "decoy_search": "0",  # combined target-decoy FASTA supplied by BIOINTELLIGENCE
        "decoy_prefix": decoy_prefix,
    }
    return patch_parameter_file(template_path, output_path, updates)


def build_msfragger_params(template_path: str, output_path: str, database: str,
                           threads: int = 4, decoy_prefix: str = "DECOY_") -> str:
    updates = {
        "database_name": str(Path(database).resolve()),
        "num_threads": str(max(1, int(threads))),
        "output_format": "tsv_pepXML",
        "decoy_prefix": decoy_prefix,
    }
    return patch_parameter_file(template_path, output_path, updates)


def find_executable(name_or_path: str) -> str | None:
    if not name_or_path:
        return None
    candidate = shutil.which(name_or_path)
    if candidate:
        return candidate
    p = Path(name_or_path).expanduser()
    return str(p.resolve()) if p.is_file() else None


def run_comet(executable: str, spectra: list[str], params: str, output_dir: str) -> dict:
    exe = find_executable(executable)
    if not exe:
        raise FileNotFoundError("Comet executable not found. Select comet.exe/comet or add it to PATH.")
    files = [str(Path(x).resolve()) for x in spectra]
    if not files:
        raise ValueError("Select at least one mzML/mzXML/MGF/MS2 spectrum file.")
    for f in files:
        if not Path(f).is_file():
            raise FileNotFoundError(f)
    params_path = Path(params).resolve()
    if not params_path.is_file():
        raise FileNotFoundError(params)
    out = Path(output_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)
    # Comet reads comet.params from the working directory; copy the prepared
    # parameter file under that conventional name without modifying the source.
    local_params = out / "comet.params"
    if params_path.resolve() != local_params.resolve():
        shutil.copy2(params_path, local_params)
    commands = []
    logs = []
    for spectrum in files:
        cmd = [exe, str(Path(spectrum))]
        proc = subprocess.run(cmd, cwd=str(out), capture_output=True, text=True, check=False)
        commands.append(cmd)
        logs.append({"spectrum": spectrum, "returncode": proc.returncode,
                     "stdout": proc.stdout[-5000:], "stderr": proc.stderr[-5000:]})
        if proc.returncode != 0:
            raise RuntimeError(f"Comet failed for {Path(spectrum).name} (exit {proc.returncode}).\n{proc.stderr[-2000:]}")
    return {"engine": "Comet", "commands": commands, "logs": logs,
            "output_dir": str(out), "parameter_file": str(local_params)}


def run_msfragger(java_executable: str, jar_path: str, spectra: list[str],
                  params: str, output_dir: str, heap_gb: int = 8) -> dict:
    java = find_executable(java_executable or "java")
    jar = Path(jar_path).expanduser()
    par = Path(params).expanduser()
    if not java:
        raise FileNotFoundError("Java runtime not found. Install Java and select java.exe or add it to PATH.")
    if not jar.is_file():
        raise FileNotFoundError("MSFragger JAR not found.")
    if not par.is_file():
        raise FileNotFoundError("MSFragger parameter template not found.")
    files = [str(Path(x).resolve()) for x in spectra]
    if not files:
        raise ValueError("Select at least one mzML/mzXML spectrum file.")
    for f in files:
        if not Path(f).is_file():
            raise FileNotFoundError(f)
    out = Path(output_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)
    cmd = [java, f"-Xmx{max(2, int(heap_gb))}g", "-jar", str(jar.resolve()),
           str(par.resolve())] + files
    proc = subprocess.run(cmd, cwd=str(out), capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"MSFragger failed (exit {proc.returncode}).\n{proc.stderr[-3000:]}")
    return {"engine": "MSFragger", "command": cmd, "returncode": proc.returncode,
            "stdout": proc.stdout[-5000:], "stderr": proc.stderr[-5000:],
            "output_dir": str(out)}


def parse_pepxml(path: str) -> pd.DataFrame:
    """Parse pepXML search_hit records into normalized PSM rows."""
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(path)
    rows = []
    for _, elem in ET.iterparse(str(p), events=("end",)):
        if elem.tag.rsplit("}", 1)[-1] != "spectrum_query":
            continue
        spectrum = elem.attrib.get("spectrum", "")
        scan = elem.attrib.get("start_scan", "")
        charge = elem.attrib.get("assumed_charge", "")
        rt = elem.attrib.get("retention_time_sec", "")
        search_result = next((x for x in elem if x.tag.rsplit("}",1)[-1] == "search_result"), None)
        if search_result is None:
            elem.clear()
            continue
        hits = [x for x in search_result if x.tag.rsplit("}",1)[-1] == "search_hit"]
        for hit in hits:
            scores = {}
            for child in hit:
                tag = child.tag.rsplit("}",1)[-1]
                if tag == "search_score":
                    try:
                        scores[child.attrib.get("name", "")] = float(child.attrib.get("value", "nan"))
                    except ValueError:
                        pass
            proteins = [hit.attrib.get("protein", "")]
            proteins.extend(x.attrib.get("protein", "") for x in hit
                            if x.tag.rsplit("}",1)[-1] == "alternative_protein")
            mods = []
            for child in hit:
                if child.tag.rsplit("}",1)[-1] == "modification_info":
                    for aa in child:
                        if aa.tag.rsplit("}",1)[-1] == "mod_aminoacid_mass":
                            mods.append(f"{aa.attrib.get('position')}:{aa.attrib.get('mass')}")
            rows.append({
                "spectrum": spectrum, "scan": scan, "charge": charge, "retention_time_sec": rt,
                "rank": hit.attrib.get("hit_rank", ""),
                "peptide": hit.attrib.get("peptide", ""),
                "modified_peptide": ";".join(mods),
                "protein_ids": ";".join(dict.fromkeys(x for x in proteins if x)),
                "num_missed_cleavages": hit.attrib.get("num_missed_cleavages", ""),
                "massdiff": hit.attrib.get("massdiff", ""),
                **{f"score_{k}": v for k, v in scores.items()},
                "source_file": p.name,
            })
        elem.clear()
    return pd.DataFrame(rows)


def parse_comet_txt(path: str) -> pd.DataFrame:
    """Parse Comet tab-delimited text output with a metadata preamble."""
    p = Path(path)
    lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
    header_idx = next((i for i, line in enumerate(lines)
                       if "scan" in line.lower().split() and "xcorr" in line.lower().split()), None)
    if header_idx is None:
        raise ValueError("Could not locate the Comet tabular column header (expected scan and xcorr).")
    from io import StringIO
    df = pd.read_csv(StringIO("\n".join(lines[header_idx:])), sep="\t", dtype=str)
    rename = {
        "scan": "scan", "charge": "charge",
        "plain_peptide": "peptide", "peptide": "modified_peptide",
        "protein": "protein_ids", "xcorr": "score_xcorr",
        "e-value": "score_expect", "expect": "score_expect",
        "exp_neutral_mass": "experimental_mass", "calc_neutral_mass": "calculated_mass",
    }
    df = df.rename(columns={k: v for k, v in rename.items() if k in df.columns})
    df["spectrum"] = df["scan"].astype(str)
    df["source_file"] = p.name
    return df


def parse_msfragger_tsv(path: str) -> pd.DataFrame:
    """Read MSFragger tabular output and map common PSM fields without assuming all versions match."""
    p = Path(path)
    df = pd.read_csv(p, sep="\t", dtype=str)
    lower = {c.lower(): c for c in df.columns}
    def pick(*names):
        for n in names:
            if n.lower() in lower:
                return lower[n.lower()]
        return None
    mapping = {
        "spectrum": pick("Spectrum", "Spectrum ID", "SpectrumID", "SpecId"),
        "peptide": pick("Peptide", "Peptide Sequence"),
        "modified_peptide": pick("Modified Peptide", "Assigned Modifications", "Modified sequence"),
        "protein_ids": pick("Protein", "Protein ID", "Protein IDs"),
        "charge": pick("Charge", "Precursor Charge"),
        "score_hyperscore": pick("Hyperscore", "HyperScore"),
        "score_expect": pick("Expectation", "E-value", "Expect"),
        "scan": pick("Scan", "Scan Number"),
    }
    out = pd.DataFrame()
    for target, source in mapping.items():
        if source:
            out[target] = df[source]
    if "spectrum" not in out and "scan" in out:
        out["spectrum"] = out["scan"]
    out["source_file"] = p.name
    if out.empty or "peptide" not in out:
        raise ValueError("This MSFragger TSV schema was not recognised. Use pepXML output instead.")
    return out


def add_target_decoy_qvalues(psms: pd.DataFrame, score_column: str,
                             higher_better: bool, decoy_prefix: str = "DECOY_",
                             protein_column: str = "protein_ids") -> pd.DataFrame:
    """Calculate rank-1 PSM q-values by target-decoy competition.

    Shared target/decoy protein mappings are excluded from the running target/
    decoy counts. This is a PSM-level estimator, not protein-level FDR.
    """
    if score_column not in psms.columns or protein_column not in psms.columns:
        raise ValueError("PSM table needs score and protein identifier columns.")
    df = psms.copy()
    if "rank" in df.columns:
        rank = pd.to_numeric(df["rank"], errors="coerce")
        df = df[rank.eq(1) | rank.isna()].copy()
    score = pd.to_numeric(df[score_column], errors="coerce")
    df = df.loc[score.notna()].copy()
    if df.empty:
        raise ValueError("No numeric rank-1 PSM scores were available for FDR calculation.")
    df["_score"] = pd.to_numeric(df[score_column])
    protein_lists = df[protein_column].fillna("").astype(str).apply(
        lambda value: [x.strip() for x in value.split(";") if x.strip()])
    has_decoy = protein_lists.apply(lambda xs: any(x.startswith(decoy_prefix) for x in xs))
    has_target = protein_lists.apply(lambda xs: any(not x.startswith(decoy_prefix) for x in xs))
    df["is_shared_target_decoy"] = has_decoy & has_target
    df["is_decoy"] = has_decoy & ~has_target
    df["is_target"] = has_target & ~has_decoy
    df = df.sort_values("_score", ascending=not higher_better, kind="mergesort").reset_index(drop=True)
    valid = ~(df["is_shared_target_decoy"])
    decoys = (df["is_decoy"] & valid).astype(int).cumsum().to_numpy()
    targets = (df["is_target"] & valid).astype(int).cumsum().to_numpy()
    raw = np.minimum(1.0, (decoys + 1.0) / np.maximum(targets, 1))
    q = np.minimum.accumulate(raw[::-1])[::-1]
    q = q.astype(float)
    q[~valid.to_numpy()] = np.nan
    df["q_value"] = q
    df["fdr_method"] = "Rank-1 PSM target-decoy cumulative ratio with +1 correction; shared mappings excluded"
    return df.drop(columns=["_score"])

def protein_evidence_summary(psms: pd.DataFrame, q_threshold: float = 0.01,
                             protein_column: str = "protein_ids") -> pd.DataFrame:
    """Descriptive protein evidence summary from q-filtered PSMs; not protein-level FDR."""
    if "q_value" not in psms.columns or protein_column not in psms.columns:
        raise ValueError("Import and FDR-score PSMs first.")
    accepted = psms[pd.to_numeric(psms["q_value"], errors="coerce") <= q_threshold]
    if "is_shared_target_decoy" in accepted.columns:
        accepted = accepted[~accepted["is_shared_target_decoy"].fillna(False)]
    rows = {}
    for _, row in accepted.iterrows():
        peptide = str(row.get("peptide", ""))
        for protein in str(row.get(protein_column, "")).split(";"):
            protein = protein.strip()
            if not protein or protein.startswith("DECOY_"):
                continue
            item = rows.setdefault(protein, {"protein_id": protein, "psm_count": 0, "peptides": set()})
            item["psm_count"] += 1
            if peptide:
                item["peptides"].add(peptide)
    return pd.DataFrame([
        {"protein_id": x["protein_id"], "psm_count": x["psm_count"],
         "distinct_peptide_count": len(x["peptides"]),
         "peptides": ";".join(sorted(x["peptides"]))}
        for x in rows.values()
    ]).sort_values(["distinct_peptide_count", "psm_count"], ascending=False).reset_index(drop=True) if rows else pd.DataFrame(
        columns=["protein_id", "psm_count", "distinct_peptide_count", "peptides"])


def import_psm_results(path: str, engine: str) -> pd.DataFrame:
    suffix = Path(path).suffix.lower()
    if suffix in {".pep.xml", ".pepxml", ".xml"}:
        return parse_pepxml(path)
    if engine.lower() == "comet":
        return parse_comet_txt(path)
    if engine.lower() == "msfragger" and suffix == ".tsv":
        return parse_msfragger_tsv(path)
    if suffix in {".tsv", ".txt"}:
        return pd.read_csv(path, sep="\t")
    raise ValueError("Unsupported search result. Import pepXML or a supported TSV/TXT result.")


def export_psms(psms: pd.DataFrame, path: str) -> None:
    psms.to_csv(path, index=False)
