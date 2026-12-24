"""BIOINTELLIGENCE — table loading and tidy-data helpers.

Reads the file formats a lab actually produces (CSV, TSV, Excel, pasted text),
and reshapes them into the long/wide forms the analysis modules expect.
"""
from __future__ import annotations

import io
import os
import re

import numpy as np
import pandas as pd


def load_table(path: str, sheet=0) -> pd.DataFrame:
    """Read CSV / TSV / TXT / Excel into a DataFrame, guessing the delimiter."""
    ext = os.path.splitext(path)[1].lower()
    if ext in (".xlsx", ".xlsm", ".xls"):
        return pd.read_excel(path, sheet_name=sheet)
    if ext in (".tsv", ".tab"):
        return pd.read_csv(path, sep="\t")
    # csv / txt / unknown: let pandas sniff the separator
    try:
        return pd.read_csv(path, sep=None, engine="python")
    except Exception:
        return pd.read_csv(path)


def excel_sheets(path: str) -> list[str]:
    try:
        return pd.ExcelFile(path).sheet_names
    except Exception:
        return []


def parse_pasted(text: str) -> pd.DataFrame:
    """Parse text pasted from Excel (tabs) or a CSV."""
    text = (text or "").strip("\n")
    if not text.strip():
        raise ValueError("Nothing pasted.")
    sep = "\t" if "\t" in text.splitlines()[0] else ","
    df = pd.read_csv(io.StringIO(text), sep=sep)
    if df.shape[1] == 1 and sep == ",":
        df = pd.read_csv(io.StringIO(text), sep=r"\s+", engine="python")
    return df


def parse_numbers(text: str) -> list[float]:
    """Pull numbers out of free text — commas, spaces or newlines all work."""
    out = []
    for tok in re.split(r"[,\s;]+", (text or "").strip()):
        if not tok:
            continue
        try:
            out.append(float(tok))
        except ValueError:
            continue
    return out


def numeric_columns(df: pd.DataFrame) -> list[str]:
    return [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]


def text_columns(df: pd.DataFrame) -> list[str]:
    return [c for c in df.columns if not pd.api.types.is_numeric_dtype(df[c])]


def to_matrix(df: pd.DataFrame, id_col: str, sample_cols: list[str]):
    """Wide table -> (row labels, numeric matrix). Non-numeric cells become NaN."""
    labels = df[id_col].astype(str).tolist()
    mat = df[sample_cols].apply(pd.to_numeric, errors="coerce").to_numpy(dtype=float)
    return labels, mat


def groups_from_long(df: pd.DataFrame, group_col: str, value_col: str) -> dict[str, list[float]]:
    """Long table -> {group: [values]}, preserving the order groups first appear."""
    out: dict[str, list[float]] = {}
    for g, v in zip(df[group_col].astype(str), pd.to_numeric(df[value_col], errors="coerce")):
        out.setdefault(g, []).append(float(v))
    return {g: [x for x in vals if np.isfinite(x)] for g, vals in out.items()}


def guess_groups(sample_names: list[str]) -> list[str]:
    """Guess a group label per sample by stripping trailing replicate numbers.

    'Control_1', 'Control-2', 'Control 3' all become 'Control'. This is only a
    starting point; the user confirms or edits it in the UI.
    """
    out = []
    for s in sample_names:
        g = re.sub(r"[\s_.\-]*(rep(licate)?)?[\s_.\-]*\d+$", "", str(s).strip(), flags=re.I)
        out.append(g if g else str(s))
    return out


def df_to_csv(df: pd.DataFrame) -> str:
    return df.to_csv(index=False)


def rows_to_csv(headers: list[str], rows: list[list]) -> str:
    import csv
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(headers)
    w.writerows(rows)
    return buf.getvalue()


DEMO_QPCR = """Sample,Group,Target_Ct,Reference_Ct
S1,Control,25.1,20.0
S2,Control,25.3,20.2
S3,Control,24.9,19.9
S4,Treated,23.2,20.1
S5,Treated,23.0,19.8
S6,Treated,23.4,20.2
"""

DEMO_ELISA = """Concentration,Signal
0,0.052
1.56,0.118
3.12,0.191
6.25,0.342
12.5,0.611
25,1.045
50,1.580
100,2.090
200,2.420
400,2.580
"""
