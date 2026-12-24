"""PTM localization result handling for BIOINTELLIGENCE Module 08.

This module imports externally computed localization probabilities and performs
transparent site mapping/summary. It does not infer localization from spectra.
"""
from __future__ import annotations

from pathlib import Path
import re
import subprocess
import shutil
import xml.etree.ElementTree as ET
import pandas as pd
import numpy as np


COMMON_MODIFICATIONS = {
    "Phosphorylation": {"mass": 79.966331, "residues": "STY"},
    "Oxidation": {"mass": 15.994915, "residues": "MW"},
    "Acetylation": {"mass": 42.010565, "residues": "K"},
    "Methylation": {"mass": 14.015650, "residues": "KR"},
    "Dimethylation": {"mass": 28.031300, "residues": "KR"},
    "Trimethylation": {"mass": 42.046950, "residues": "K"},
    "Ubiquitination (diGly remnant)": {"mass": 114.042927, "residues": "K"},
    "Deamidation": {"mass": 0.984016, "residues": "NQ"},
    "Carbamidomethylation": {"mass": 57.021464, "residues": "C"},
}


def modification_string(modifications: list[str]) -> str:
    """Build PTMProphet mods syntax from names such as Phosphorylation,Oxidation."""
    tokens = []
    for name in modifications:
        key = name.strip()
        if key not in COMMON_MODIFICATIONS:
            raise ValueError(f"Unknown preset modification: {key}")
        item = COMMON_MODIFICATIONS[key]
        tokens.append(f"{item['residues']}:{item['mass']:.6f}")
    if not tokens:
        raise ValueError("Select at least one modification.")
    return ",".join(tokens)


def build_philosopher_command(executable: str, pepxml: str, modifications: list[str],
                              output_prefix: str | None = None, min_probability: float = 0.05,
                              em: int = 2, fragment_ppm_tolerance: float = 15.0,
                              extra_flags: list[str] | None = None) -> list[str]:
    exe = shutil.which(executable) or (str(Path(executable).resolve()) if Path(executable).is_file() else None)
    if not exe:
        raise FileNotFoundError("Philosopher executable not found. Install Philosopher and select its executable.")
    source = Path(pepxml)
    if not source.is_file():
        raise FileNotFoundError(pepxml)
    if not 0 <= min_probability <= 1 or em not in (0, 1, 2, 3) or fragment_ppm_tolerance <= 0:
        raise ValueError("Invalid PTMProphet probability, EM mode or fragment tolerance.")
    cmd = [exe, "ptmprophet", "--mods", modification_string(modifications),
           "--minprob", str(min_probability), "--em", str(em),
           "--fragppmtol", str(fragment_ppm_tolerance)]
    if output_prefix:
        cmd += ["--output", output_prefix]
    if extra_flags:
        allowed = {"--direct", "--autodirect", "--ifrags", "--lability", "--keepold", "--verbose"}
        for flag in extra_flags:
            if flag not in allowed:
                raise ValueError(f"Unsupported optional PTMProphet flag: {flag}")
            cmd.append(flag)
    cmd.append(str(source.resolve()))
    return cmd


def run_philosopher(executable: str, pepxml: str, modifications: list[str],
                    output_dir: str, min_probability: float = 0.05, em: int = 2,
                    fragment_ppm_tolerance: float = 15.0,
                    extra_flags: list[str] | None = None) -> dict:
    cmd = build_philosopher_command(executable, pepxml, modifications,
                                    output_prefix="ptm_localized",
                                    min_probability=min_probability, em=em,
                                    fragment_ppm_tolerance=fragment_ppm_tolerance,
                                    extra_flags=extra_flags)
    out = Path(output_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(cmd, cwd=str(out), capture_output=True, text=True, check=False)
    if proc.returncode:
        raise RuntimeError(f"Philosopher PTMProphet failed (exit {proc.returncode}).\n{proc.stderr[-3000:]}")
    return {"command": cmd, "output_dir": str(out), "stdout": proc.stdout[-5000:],
            "stderr": proc.stderr[-5000:], "returncode": proc.returncode}


def _local_tag(element) -> str:
    return element.tag.rsplit("}", 1)[-1]


def _parse_ptm_peptide(encoded: str, peptide: str, modification_name: str,
                       probability_threshold: float = 0.0) -> list[dict]:
    """Parse PTMProphet-style residue(probability) annotations.

    PTMProphet writes per-site probabilities into PTM_PEPTIDE strings, e.g.
    S(0.000)EM(0.780)M(0.220)... The probability sequence is aligned to
    candidate residues, not treated as an experimentally observed raw spectrum.
    """
    if not encoded or not peptide:
        return []
    residues = []
    i = 0
    while i < len(encoded):
        aa = encoded[i]
        if aa.isalpha() and aa.isupper():
            i += 1
            prob = None
            if i < len(encoded) and encoded[i] == "(":
                j = encoded.find(")", i + 1)
                if j != -1:
                    raw = encoded[i + 1:j]
                    try: prob = float(raw)
                    except ValueError: prob = None
                    i = j + 1
            residues.append((aa, prob))
        else:
            i += 1
    # Some output encodes only the candidate residues with probabilities.
    rows = []
    peptide_letters = re.sub(r"[^A-Z]", "", peptide.upper())
    cursor = 0
    for aa, prob in residues:
        if prob is None or aa not in peptide_letters:
            continue
        while cursor < len(peptide_letters) and peptide_letters[cursor] != aa:
            cursor += 1
        if cursor >= len(peptide_letters):
            continue
        position = cursor + 1
        cursor += 1
        if prob >= probability_threshold:
            rows.append({"peptide": peptide_letters, "peptide_position": position,
                         "residue": aa, "localization_probability": prob,
                         "modification": modification_name})
    return rows


def parse_ptmprophet_pepxml(path: str, probability_threshold: float = 0.0) -> pd.DataFrame:
    """Extract PTMProphet PTM_PEPTIDE probability annotations from pepXML.

    Parses analysis_result/ptmprophet_result and compatible userParam variants.
    Does not invent probabilities when the localization annotation is absent.
    """
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(path)
    if not 0 <= probability_threshold <= 1:
        raise ValueError("Probability threshold must be between 0 and 1.")
    rows = []
    for _, query in ET.iterparse(str(p), events=("end",)):
        if _local_tag(query) != "spectrum_query":
            continue
        spectrum = query.attrib.get("spectrum", "")
        scan = query.attrib.get("start_scan", "")
        charge = query.attrib.get("assumed_charge", "")
        for hit in query.iter():
            if _local_tag(hit) != "search_hit":
                continue
            peptide = hit.attrib.get("peptide", "")
            protein_ids = [hit.attrib.get("protein", "")]
            protein_ids += [x.attrib.get("protein", "") for x in hit if _local_tag(x) == "alternative_protein"]
            for analysis in hit.iter():
                if _local_tag(analysis) not in {"analysis_result", "ptmprophet_result"}:
                    continue
                analysis_name = analysis.attrib.get("analysis", "").lower()
                if _local_tag(analysis) == "analysis_result" and analysis_name not in {"ptmprophet", ""}:
                    continue
                for node in analysis.iter():
                    tag = _local_tag(node)
                    if tag not in {"ptmprophet_result", "ptmprophet", "parameter", "userParam"}:
                        continue
                    attrs = {str(k).lower(): str(v) for k, v in node.attrib.items()}
                    name = attrs.get("name", attrs.get("ptm", attrs.get("modification", "")))
                    value = attrs.get("value", attrs.get("ptm_peptide", attrs.get("ptm_pep", "")))
                    if name.lower() in {"ptm_peptide", "ptm_pep"} and not value:
                        value, name = name, "PTM"
                    if name and value and ("(" in value):
                        parsed = _parse_ptm_peptide(value, peptide, name, probability_threshold)
                        for item in parsed:
                            rows.append({
                                "spectrum": spectrum, "scan": scan, "charge": charge,
                                "protein_ids": ";".join(x for x in protein_ids if x),
                                **item, "source_file": p.name,
                                "localization_source": "PTMProphet pepXML annotation",
                            })
            # Generic PTMProphet XML schema: mod_aminoacid_probability with
            # position/probability and modification mass attributes.
            for node in hit.iter():
                if _local_tag(node) not in {"mod_aminoacid_probability", "mod_amino_acid_probability"}:
                    continue
                attrs = {str(k).lower(): str(v) for k, v in node.attrib.items()}
                try:
                    pos = int(attrs.get("position", "0"))
                    prob = float(attrs.get("probability", attrs.get("prob", "nan")))
                except ValueError:
                    continue
                if 1 <= pos <= len(peptide) and np.isfinite(prob) and prob >= probability_threshold:
                    rows.append({
                        "spectrum": spectrum, "scan": scan, "charge": charge,
                        "protein_ids": ";".join(x for x in protein_ids if x),
                        "peptide": peptide, "peptide_position": pos,
                        "residue": peptide[pos-1], "localization_probability": prob,
                        "modification": attrs.get("mass", attrs.get("modification", "PTM")),
                        "source_file": p.name, "localization_source": "PTMProphet pepXML annotation",
                    })
        query.clear()
    return pd.DataFrame(rows, columns=[
        "spectrum", "scan", "charge", "protein_ids", "peptide", "peptide_position",
        "residue", "localization_probability", "modification", "source_file", "localization_source"])


def map_peptide_sites_to_protein(localized: pd.DataFrame,
                                 protein_sequences: dict[str, str]) -> pd.DataFrame:
    """Map peptide positions to protein coordinates; ambiguous mappings are retained."""
    required = {"peptide", "peptide_position", "residue", "protein_ids"}
    if not required.issubset(localized.columns):
        raise ValueError(f"Localization table requires: {', '.join(sorted(required))}")
    rows = []
    for _, row in localized.iterrows():
        peptide = str(row["peptide"]).upper()
        pos = int(row["peptide_position"])
        for protein_id in str(row["protein_ids"]).split(";"):
            protein_id = protein_id.strip()
            sequence = protein_sequences.get(protein_id)
            if not protein_id or not sequence:
                continue
            sequence = sequence.upper()
            starts, offset = [], 0
            while True:
                found = sequence.find(peptide, offset)
                if found < 0: break
                starts.append(found)
                offset = found + 1
            for start in starts:
                protein_pos = start + pos
                if 1 <= pos <= len(peptide) and protein_pos <= len(sequence):
                    item = row.to_dict()
                    item.update({"protein_id": protein_id, "protein_position": protein_pos,
                                 "protein_residue": sequence[protein_pos-1],
                                 "mapping_count_for_protein": len(starts)})
                    rows.append(item)
    return pd.DataFrame(rows)


def aggregate_site_evidence(localized: pd.DataFrame, probability_cutoff: float = 0.75,
                            group_columns: tuple[str, ...] = ("protein_id", "protein_position", "modification")) -> pd.DataFrame:
    """Summarise repeated PSM observations; report counts and probability summaries."""
    if not 0 <= probability_cutoff <= 1:
        raise ValueError("Probability cutoff must be between 0 and 1.")
    if not {"localization_probability", *group_columns}.issubset(localized.columns):
        raise ValueError("Localization data lacks required site/probability columns.")
    df = localized.copy()
    df["localization_probability"] = pd.to_numeric(df["localization_probability"], errors="coerce")
    df = df[df["localization_probability"].notna()]
    if df.empty:
        return pd.DataFrame(columns=[*group_columns, "psm_count", "mean_probability",
                                     "median_probability", "min_probability", "high_confidence_psms"])
    grouped = df.groupby(list(group_columns), dropna=False)["localization_probability"]
    out = grouped.agg(psm_count="count", mean_probability="mean",
                      median_probability="median", min_probability="min").reset_index()
    high = (df.assign(_high=df["localization_probability"] >= probability_cutoff)
              .groupby(list(group_columns), dropna=False)["_high"].sum().rename("high_confidence_psms").reset_index())
    return out.merge(high, on=list(group_columns), how="left").sort_values(
        ["mean_probability", "psm_count"], ascending=False).reset_index(drop=True)


def classify_localization(probability: float | None) -> str:
    if probability is None or pd.isna(probability):
        return "Not assessed"
    p = float(probability)
    if p >= 0.95: return "High (≥0.95)"
    if p >= 0.75: return "Moderate (0.75–0.949)"
    return "Low (<0.75)"


def export_localization(localized: pd.DataFrame, path: str) -> None:
    localized.to_csv(path, index=False)
