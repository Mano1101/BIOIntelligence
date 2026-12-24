"""Genome workflow adapters with explicit external-tool provenance."""
from __future__ import annotations
import gzip, hashlib, json, shutil, subprocess
from pathlib import Path
from datetime import datetime, timezone


GENOME_TOOLS = ("bwa", "minimap2", "samtools", "bcftools", "gatk")


def tool_inventory() -> list[dict]:
    rows = []
    for name in GENOME_TOOLS:
        path = shutil.which(name)
        version = None
        if path:
            args = [path, "--version"] if name in {"minimap2", "bcftools"} else (
                [path, "version"] if name == "gatk" else
                [path, "--version"] if name == "samtools" else [path])
            try:
                p = subprocess.run(args, capture_output=True, text=True, timeout=8)
                version = (p.stdout or p.stderr).strip().splitlines()[0][:240]
            except Exception as exc:
                version = f"Detected; version query failed: {exc}"
        rows.append({"tool": name, "path": path, "available": bool(path), "version": version})
    return rows


def sha256_file(path: str, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def reference_manifest(fasta_path: str, assembly: str, species: str = "",
                       index_paths: list[str] | None = None) -> dict:
    p = Path(fasta_path)
    if not p.is_file():
        raise FileNotFoundError(f"Reference FASTA not found: {fasta_path}")
    if not assembly.strip():
        raise ValueError("Assembly/build identifier is required (for example GRCh38).")
    return {
        "fasta": str(p.resolve()), "filename": p.name, "assembly": assembly.strip(),
        "species": species.strip(), "size_bytes": p.stat().st_size,
        "sha256": sha256_file(str(p)),
        "indexes": [{"path": str(Path(x).resolve()), "exists": Path(x).exists()}
                    for x in (index_paths or [])],
        "registered_utc": datetime.now(timezone.utc).isoformat(),
        "warning": "Confirm assembly and contig naming match every input dataset."
    }


def save_reference_manifest(manifest: dict, output_path: str) -> str:
    p = Path(output_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return str(p)


def _require(tool: str) -> str:
    path = shutil.which(tool)
    if not path:
        raise RuntimeError(f"Required executable '{tool}' is not installed or not on PATH.")
    return path


def fastq_qc(path: str, max_records: int = 100000) -> dict:
    """Streaming FASTQ structural and base-composition QC (first max_records reads)."""
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(path)
    opener = gzip.open if p.suffix.lower() == ".gz" else open
    n = 0
    lengths, bases = [], {b: 0 for b in "ACGTN"}
    quality_min, quality_max = 127, 0
    with opener(p, "rt", encoding="ascii", errors="replace") as fh:
        while n < max_records:
            head = fh.readline()
            if not head:
                break
            seq, plus, qual = fh.readline().rstrip(), fh.readline(), fh.readline().rstrip()
            if not seq and not plus and not qual:
                break
            if not head.startswith("@") or not plus.startswith("+") or len(seq) != len(qual):
                raise ValueError(f"Malformed FASTQ record near read {n + 1}.")
            n += 1
            lengths.append(len(seq))
            upper = seq.upper()
            for b in bases:
                bases[b] += upper.count(b)
            if qual:
                quality_min = min(quality_min, min(map(ord, qual)))
                quality_max = max(quality_max, max(map(ord, qual)))
    if n == 0:
        raise ValueError("No FASTQ records found.")
    total = sum(bases.values())
    return {"path": str(p.resolve()), "reads_examined": n, "mean_read_length": sum(lengths)/n,
            "min_read_length": min(lengths), "max_read_length": max(lengths),
            "base_counts": bases, "gc_percent": 100*(bases["G"]+bases["C"])/max(total, 1),
            "quality_ascii_min": quality_min, "quality_ascii_max": quality_max,
            "sampling_note": f"First {n} reads only; this is a structural/base-composition check, not full FastQC."}


def build_minimap2_command(reference: str, reads: list[str], output_sam: str,
                           preset: str = "sr") -> list[str]:
    if not Path(reference).is_file():
        raise FileNotFoundError(reference)
    if not reads or any(not Path(x).is_file() for x in reads):
        raise FileNotFoundError("All input read files must exist.")
    if preset not in {"sr", "map-ont", "map-pb", "asm5", "asm10", "asm20"}:
        raise ValueError("Unsupported minimap2 preset.")
    return [_require("minimap2"), "-t", "4", "-ax", preset, reference, *reads, "-o", output_sam]


def build_bwa_mem_command(reference_prefix: str, reads: list[str], output_sam: str,
                          threads: int = 4) -> list[str]:
    if not reads or any(not Path(x).is_file() for x in reads):
        raise FileNotFoundError("All input read files must exist.")
    # BWA-MEM writes SAM to stdout; use run_bwa_mem() to direct it safely to a file.
    return [_require("bwa"), "mem", "-t", str(max(1, threads)), reference_prefix, *reads]


def run_bwa_mem(reference_prefix: str, reads: list[str], output_sam: str,
                threads: int = 4, timeout: int = 86400) -> dict:
    """Run BWA-MEM and stream SAM stdout to the requested file."""
    command = build_bwa_mem_command(reference_prefix, reads, output_sam, threads)
    with open(output_sam, "w", encoding="utf-8") as out:
        proc = subprocess.run(command, stdout=out, stderr=subprocess.PIPE,
                              text=True, timeout=timeout)
    result = {"command": command, "output_sam": str(Path(output_sam).resolve()),
              "returncode": proc.returncode, "stderr": proc.stderr[-20000:]}
    if proc.returncode:
        raise RuntimeError(json.dumps(result, indent=2))
    return result


def build_samtools_sort_command(input_sam: str, output_bam: str, threads: int = 4) -> list[str]:
    if not Path(input_sam).is_file():
        raise FileNotFoundError(input_sam)
    return [_require("samtools"), "sort", "-@", str(max(1, threads)), "-o", output_bam, input_sam]


def build_bcftools_call_commands(reference: str, bam: str, output_vcf_gz: str,
                                 threads: int = 4) -> list[list[str]]:
    if not Path(reference).is_file() or not Path(bam).is_file():
        raise FileNotFoundError("Reference FASTA and BAM must exist.")
    return [
        [_require("bcftools"), "mpileup", "-Ou", "-f", reference, "-a", "FORMAT/DP,FORMAT/AD",
         "-q", "20", "-Q", "20", bam],
        [_require("bcftools"), "call", "-mv", "-Oz", "-o", output_vcf_gz]
    ]


def run_command(command: list[str], cwd: str | None = None, timeout: int = 86400) -> dict:
    """Run one argument-vector command (never through a shell)."""
    if not command or not isinstance(command, list):
        raise ValueError("Command must be a non-empty argument list.")
    proc = subprocess.run(command, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    result = {"command": command, "cwd": cwd, "returncode": proc.returncode,
              "stdout": proc.stdout[-20000:], "stderr": proc.stderr[-20000:]}
    if proc.returncode:
        raise RuntimeError(json.dumps(result, indent=2))
    return result


def run_bcftools_pipeline(commands: list[list[str]], timeout: int = 86400) -> dict:
    """Run mpileup | call using subprocess pipes without shell interpolation."""
    if len(commands) != 2:
        raise ValueError("Expected exactly two bcftools commands.")
    first = subprocess.Popen(commands[0], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=False)
    try:
        second = subprocess.run(commands[1], stdin=first.stdout, capture_output=True, timeout=timeout)
        first.stdout.close()
        stderr1 = first.stderr.read().decode(errors="replace") if first.stderr else ""
        rc1 = first.wait(timeout=timeout)
    except Exception:
        first.kill()
        raise
    if rc1 or second.returncode:
        raise RuntimeError(f"bcftools pipeline failed: mpileup={rc1}, call={second.returncode}; "
                           f"{stderr1[-8000:]} {second.stderr.decode(errors='replace')[-8000:]}")
    return {"commands": commands, "returncodes": [rc1, second.returncode],
            "stderr": (stderr1 + second.stderr.decode(errors="replace"))[-16000:]}
