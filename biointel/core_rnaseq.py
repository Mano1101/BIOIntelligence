"""RNA-seq sample-sheet validation and external pipeline adapters."""
from __future__ import annotations
from pathlib import Path
import shutil, subprocess
import pandas as pd


SAMPLE_COLUMNS = {"sample", "fastq_1", "fastq_2", "strandedness"}


def validate_nfcore_samplesheet(path: str, require_files: bool = True) -> pd.DataFrame:
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(
            2, "Sample sheet not found", str(path))
    df = pd.read_csv(p)
    missing = SAMPLE_COLUMNS - set(df.columns)
    if missing:
        raise ValueError("nf-core/rnaseq sample sheet missing columns: " + ", ".join(sorted(missing)))
    if df.empty:
        raise ValueError("Sample sheet has no rows.")
    if df["sample"].isna().any() or df["sample"].astype(str).str.strip().eq("").any():
        raise ValueError("Sample names cannot be blank.")
    if df["sample"].astype(str).duplicated().any():
        raise ValueError("Sample names must be unique.")
    allowed = {"auto", "unstranded", "forward", "reverse"}
    bad = sorted(set(df.strandedness.astype(str)) - allowed)
    if bad:
        raise ValueError("Invalid strandedness values: " + ", ".join(bad))
    for col in ("fastq_1", "fastq_2"):
        for value in df[col].dropna().astype(str):
            if value.strip() in {"", "NA", "nan"}:
                continue
            if require_files and not Path(value).is_file():
                raise FileNotFoundError(f"{col} file not found: {value}")
    if df.fastq_1.isna().any():
        raise ValueError("fastq_1 is required for every sample.")
    return df


def tool_inventory() -> list[dict]:
    out = []
    for tool, args in (("nextflow", ["-version"]), ("docker", ["--version"]),
                       ("STAR", ["--version"]), ("salmon", ["--version"]),
                       ("Rscript", ["--version"])):
        path = shutil.which(tool)
        version = None
        if path:
            try:
                proc = subprocess.run([path, *args], capture_output=True, text=True, timeout=8)
                version = (proc.stdout or proc.stderr).strip().splitlines()[0][:200]
            except Exception as exc:
                version = f"Detected; version check failed: {exc}"
        out.append({"tool": tool, "path": path, "available": bool(path), "version": version})
    return out


def build_nfcore_rnaseq_command(samplesheet: str, outdir: str, fasta: str, gtf: str,
                                genome: str | None = None, profile: str = "docker",
                                pipeline_version: str = "3.19.0") -> list[str]:
    for f in (samplesheet, fasta, gtf):
        if not Path(f).is_file():
            raise FileNotFoundError(f)
    if not shutil.which("nextflow"):
        raise RuntimeError("Nextflow is not installed or not on PATH.")
    if profile not in {"docker", "singularity", "apptainer", "conda"}:
        raise ValueError("Choose a supported nf-core execution profile.")
    cmd = ["nextflow", "run", "nf-core/rnaseq", "-r", pipeline_version, "-profile", profile,
           "--input", samplesheet, "--outdir", outdir, "--fasta", fasta, "--gtf", gtf]
    if genome:
        cmd.extend(["--genome", genome])
    return cmd


def build_salmon_quant_command(index: str, fastq1: str, output_dir: str,
                               fastq2: str | None = None, threads: int = 4) -> list[str]:
    if not shutil.which("salmon"):
        raise RuntimeError("Salmon is not installed or not on PATH.")
    for f in (index, fastq1, fastq2):
        if f and not Path(f).exists():
            raise FileNotFoundError(f)
    cmd = ["salmon", "quant", "-i", index, "-l", "A", "-r", fastq1,
           "-p", str(max(1, threads)), "-o", output_dir]
    if fastq2:
        cmd[cmd.index("-r")] = "-1"
        cmd.extend(["-2", fastq2])
    return cmd


def run_pipeline(command: list[str], cwd: str | None = None, timeout: int = 7*24*3600) -> dict:
    proc = subprocess.run(command, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    result = {"command": command, "cwd": cwd, "returncode": proc.returncode,
              "stdout": proc.stdout[-30000:], "stderr": proc.stderr[-30000:]}
    if proc.returncode:
        raise RuntimeError(str(result))
    return result


# ---------------------------------------------------------------------------
# Multi-file FASTQ discovery and nf-core sample-sheet construction
import re

_READ_PATTERNS = [
    re.compile(r"^(?P<sample>.+?)(?:[_\.-]S\d+)?(?:[_\.-]L\d{3})?[_\.-](?P<read>R[12])(?:[_\.-]\d+)?(?:\.fastq|\.fq)(?:\.gz)?$", re.I),
    re.compile(r"^(?P<sample>.+?)[_\.-](?P<read>[12])(?:\.fastq|\.fq)(?:\.gz)?$", re.I),
]

def discover_fastq_pairs(directory: str, recursive: bool = True, strandedness: str = "auto") -> pd.DataFrame:
    """Discover R1/R2 FASTQs by common Illumina filename conventions.

    Files that cannot be assigned unambiguously are returned as warnings rather
    than silently entered into the pipeline sheet.
    """
    root = Path(directory).expanduser().resolve()
    if not root.is_dir():
        raise NotADirectoryError(str(root))
    files = sorted(root.rglob('*') if recursive else root.iterdir())
    pairs: dict[str, dict[str, str]] = {}
    warnings: list[str] = []
    for f in files:
        if not f.is_file() or not re.search(r"\.(fastq|fq)(\.gz)?$", f.name, re.I):
            continue
        match = next((m.match(f.name) for m in _READ_PATTERNS if m.match(f.name)), None)
        if not match:
            warnings.append(f"Unmatched FASTQ filename: {f.relative_to(root)}")
            continue
        sample = match.group('sample').strip('_.-')
        read = match.group('read').upper()
        key = f"{f.parent.relative_to(root)}::{sample}"
        bucket = pairs.setdefault(key, {'sample': sample, 'fastq_1': '', 'fastq_2': ''})
        col = 'fastq_1' if read in {'R1', '1'} else 'fastq_2'
        if bucket[col]:
            warnings.append(f"Duplicate {read} file for sample {sample}: {f}")
        else:
            bucket[col] = str(f)
    rows=[]
    for key, item in sorted(pairs.items()):
        if not item['fastq_1']:
            warnings.append(f"Sample {item['sample']} has no R1/read-1 file.")
            continue
        if item['fastq_2'] and Path(item['fastq_1']).resolve() == Path(item['fastq_2']).resolve():
            warnings.append(f"Sample {item['sample']} has the same file assigned to both reads.")
            continue
        rows.append({'sample': item['sample'], 'fastq_1': item['fastq_1'],
                     'fastq_2': item['fastq_2'] or pd.NA,
                     'strandedness': strandedness})
    if not rows:
        raise ValueError('No usable FASTQ samples were discovered. Expected names such as sample_R1.fastq.gz and sample_R2.fastq.gz.')
    df=pd.DataFrame(rows, columns=['sample','fastq_1','fastq_2','strandedness'])
    if df['sample'].duplicated().any():
        dup=sorted(df.loc[df['sample'].duplicated(False),'sample'].unique())
        raise ValueError('Sample names are duplicated across folders: ' + ', '.join(dup) + '. Rename samples before building the sheet.')
    df.attrs['warnings']=warnings
    return df


def write_nfcore_samplesheet(df: pd.DataFrame, destination: str, strandedness: str = 'auto') -> str:
    """Write a validated nf-core/rnaseq CSV from discovered/edited rows."""
    out=df.copy()
    if 'strandedness' not in out.columns:
        out['strandedness']=strandedness
    out['strandedness']=out['strandedness'].fillna(strandedness)
    validate_columns = {'sample','fastq_1','fastq_2','strandedness'}
    missing=validate_columns-set(out.columns)
    if missing: raise ValueError('Missing sample-sheet columns: '+', '.join(sorted(missing)))
    out=out[['sample','fastq_1','fastq_2','strandedness']]
    if out['fastq_2'].isna().all(): out=out.drop(columns=['fastq_2'])
    else: out['fastq_2']=out['fastq_2'].fillna('')
    # Validate rows while allowing single-end libraries.
    if out['sample'].astype(str).str.strip().eq('').any() or out['sample'].astype(str).duplicated().any():
        raise ValueError('Sample IDs must be non-empty and unique.')
    if not out['strandedness'].astype(str).isin({'auto','unstranded','forward','reverse'}).all():
        raise ValueError('Strandedness must be auto, unstranded, forward or reverse.')
    for col in ('fastq_1','fastq_2'):
        if col in out:
            for value in out[col].dropna().astype(str):
                if value and not Path(value).is_file(): raise FileNotFoundError(value)
    out.to_csv(destination,index=False)
    return str(Path(destination).resolve())


def find_nfcore_count_matrices(output_dir: str) -> list[str]:
    """Find likely nf-core/rnaseq gene-count outputs for downstream DE import."""
    root = Path(output_dir).expanduser().resolve()
    if not root.is_dir():
        raise NotADirectoryError(str(root))
    candidates = []
    for p in root.rglob('*'):
        if p.is_file() and p.suffix.lower() in {'.tsv', '.csv', '.txt'}:
            name = p.name.lower()
            if any(token in name for token in ('gene_counts', 'featurecounts', 'raw_counts', 'counts')):
                candidates.append(str(p))
    return sorted(candidates)


def import_nfcore_counts(path: str) -> pd.DataFrame:
    """Normalize common featureCounts/Salmon gene-count tables to genes × samples.

    This deliberately does not merge transcript TPM with integer counts. For DESeq2,
    use raw integer gene counts and provide the sample design separately.
    """
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(path)
    sep = '\t' if p.suffix.lower() in {'.tsv', '.txt'} else ','
    df = pd.read_csv(p, sep=sep, comment='#')
    if df.empty or len(df.columns) < 2:
        raise ValueError('Count output must contain a gene identifier and at least one sample column.')
    gene_candidates = [c for c in df.columns if str(c).lower() in {'geneid','gene_id','gene','gene_name','id'}]
    gene_col = gene_candidates[0] if gene_candidates else df.columns[0]
    out = df.rename(columns={gene_col: 'Gene'}).copy()
    out['Gene'] = out['Gene'].astype(str)
    # Remove featureCounts annotation columns; they are not sample counts.
    annotation = {'chr','start','end','strand','length','gene_name','gene_biotype'}
    sample_cols = [c for c in out.columns if c != 'Gene' and str(c).lower() not in annotation]
    if not sample_cols:
        raise ValueError('No sample count columns found in this file.')
    for col in sample_cols:
        out[col] = pd.to_numeric(out[col], errors='coerce')
    out = out[['Gene', *sample_cols]].dropna(subset=sample_cols)
    if out[sample_cols].isna().any().any() or (out[sample_cols] < 0).any().any():
        raise ValueError('Counts contain missing or negative values.')
    if not (out[sample_cols].to_numpy() % 1 == 0).all():
        raise ValueError('This file contains non-integer values. Do not use TPM/FPKM as raw DESeq2 counts.')
    if out.Gene.duplicated().any():
        raise ValueError('Duplicate gene identifiers found; aggregate them using a documented method before DE.')
    return out
