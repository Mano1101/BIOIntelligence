"""What is installed, what is missing, and what that costs you.

Run it to find out why a page says a feature is unavailable:

    python tools/doctor.py              # report to the screen
    python tools/doctor.py --json       # machine-readable
    python tools/doctor.py --tests      # also run the regression suite

Nothing here installs anything or changes the machine. Every row says what
the thing is for, so a missing entry is a decision ("I do not need docking")
rather than a mystery.
"""
from __future__ import annotations

import argparse
import importlib
import importlib.metadata as metadata
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

APPLICATION = "BIOINTELLIGENCE"

#: (display name, import name, distribution name, what stops working without it)
PACKAGES = [
    ("PySide6", "PySide6", "PySide6", "The application itself. Nothing runs without it."),
    ("NumPy", "numpy", "numpy", "Every numerical page."),
    ("SciPy", "scipy", "scipy", "Statistics, curve fitting, simulation and docking search."),
    ("pandas", "pandas", "pandas", "Table reading and every data page."),
    ("Matplotlib", "matplotlib", "matplotlib", "Every plot."),
    ("Biopython", "Bio", "biopython", "Sequence parsing, alignment and structure reading."),
    ("RDKit", "rdkit", "rdkit", "Chemistry, ligand conformers and the docking search."),
    ("scikit-learn", "sklearn", "scikit-learn", "Clustering, PCA and the omics pages."),
    ("scikit-image", "skimage", "scikit-image", "Microscopy segmentation and measurement."),
    ("Pillow", "PIL", "pillow", "Reading and writing images."),
    ("statsmodels", "statsmodels", "statsmodels", "Power, sample size and multiple testing."),
    ("requests", "requests", "requests", "Every online lookup."),
    ("pysam", "pysam", "pysam", "BAM reading on the Genome Variants page."),
    ("OpenMM", "openmm", "openmm", "Molecular dynamics."),
    ("h5py", "h5py", "h5py", "HDF5 and backed single-cell files."),
    ("anndata", "anndata", "anndata", "Single-cell matrices (.h5ad)."),
    ("scanpy", "scanpy", "scanpy", "Single-cell normalisation, clustering and UMAP."),
    ("zarr", "zarr", "zarr", "Chunked arrays for large images and matrices."),
    ("tifffile", "tifffile", "tifffile", "OME-TIFF microscopy files."),
    ("networkx", "networkx", "networkx", "Pathway and interaction networks."),
    ("openpyxl", "openpyxl", "openpyxl", "Reading and writing Excel files."),
    ("Open Babel", "openbabel", "openbabel-wheel",
     "Places polar hydrogens for the interaction chemistry. Without it, "
     "hydrogen bonds are judged on heavy-atom geometry and the report says so."),
    ("PLIP", "plip", "plip",
     "Optional. An independently written interaction profiler, used only to "
     "cross-check this application's own results."),
    ("ProLIF", "prolif", "prolif",
     "Optional. A second independent interaction profiler, used the same way."),
]

#: (display name, executable, what it adds, where it comes from)
EXECUTABLES = [
    ("AutoDock Vina", "vina", "An alternative docking engine. The Dock tab does not need it.",
     "https://vina.scripps.edu/"),
    ("GROMACS", "gmx", "Molecular dynamics outside OpenMM.", "https://www.gromacs.org/"),
    ("GATK", "gatk", "Variant calling beyond the built-in caller.",
     "https://gatk.broadinstitute.org/"),
    ("STAR", "STAR", "Spliced RNA-seq alignment.", "https://github.com/alexdobin/STAR"),
    ("samtools", "samtools", "Sorting and indexing BAM files.", "https://www.htslib.org/"),
    ("bcftools", "bcftools", "VCF handling.", "https://www.htslib.org/"),
    ("BWA", "bwa", "Short-read alignment.", "https://github.com/lh3/bwa"),
    ("minimap2", "minimap2", "Long-read alignment.", "https://github.com/lh3/minimap2"),
    ("salmon", "salmon", "Transcript quantification without alignment.",
     "https://combine-lab.github.io/salmon/"),
    ("Nextflow", "nextflow", "Running the RNA-seq pipeline end to end.",
     "https://www.nextflow.io/"),
    ("Open Babel", "obabel", "Chemical format conversion, including PDBQT for Vina.",
     "https://openbabel.org/"),
    ("BLAST+", "blastn", "Local sequence search without the internet.",
     "https://blast.ncbi.nlm.nih.gov/"),
]


def check_packages() -> list[dict]:
    """Which Python packages are importable, and their versions."""
    rows = []
    for name, module, distribution, purpose in PACKAGES:
        version, present, note = "", False, ""
        try:
            importlib.import_module(module)
            present = True
        except Exception as problem:          # ImportError, and anything a
            note = str(problem)[:160]          # broken install raises on import
        if present:
            try:
                version = metadata.version(distribution)
            except Exception:
                version = getattr(importlib.import_module(module),
                                  "__version__", "") or "installed"
        rows.append({"name": name, "import": module,
                     "distribution": distribution, "installed": present,
                     "version": version, "purpose": purpose, "note": note})
    return rows


def check_executables() -> list[dict]:
    """Which external programs are on PATH. None of them is required."""
    rows = []
    for name, command, purpose, homepage in EXECUTABLES:
        path = shutil.which(command)
        rows.append({"name": name, "command": command,
                     "installed": bool(path), "path": path or "",
                     "purpose": purpose, "homepage": homepage})
    return rows


def check_data(root: Path) -> dict:
    """Where the reference data is, and whether anything is in it."""
    try:
        sys.path.insert(0, str(root))
        from biointel.install_data import remembered
        from biointel import core_data_catalogue as catalogue
    except Exception as problem:
        return {"known": False, "note": f"Could not read the data settings: {problem}"}
    saved = remembered()
    folder = saved.get("folder") or ""
    installed = {}
    if folder and os.path.isdir(folder):
        try:
            installed = catalogue.read_manifest(folder)
        except Exception:
            installed = {}
    return {"known": bool(folder), "folder": folder,
            "profile": saved.get("profile", ""),
            "edition": saved.get("edition", ""),
            "folder_exists": bool(folder) and os.path.isdir(folder),
            "sources_installed": len(installed),
            "note": ("" if installed else
                     "No source is recorded as installed in that folder. "
                     "Research Hub -> Data packs downloads them.")}


def run_regression_tests(root: Path) -> dict:
    """Run the suite. Slow, so it is off unless asked for."""
    started = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "--timeout=600"],
        cwd=str(root), capture_output=True, text=True)
    tail = (started.stdout or "").strip().splitlines()
    return {"skipped": False, "returncode": started.returncode,
            "passed": started.returncode == 0,
            "summary": tail[-1] if tail else "",
            "stderr_tail": (started.stderr or "").strip()[-400:]}


def check_interface_files() -> dict:
    """Which editable theme and page files are in place.

    Worth reporting because a theme read from file and a theme built into the
    program look identical until something is wrong with the file, and then
    the difference is the whole question.
    """
    try:
        from biointel import core_theme_files, ui_blueprint
    except Exception as error:
        return {"available": False, "reason": f"{type(error).__name__}: {error}"}
    theme = core_theme_files.status()
    pages = ui_blueprint.status()
    return {
        "available": True,
        "theme_directory": theme["directory"],
        "stylesheets_from_file": sorted(
            name for name, entry in theme["sheets"].items() if entry["present"]),
        "stylesheets_built_in": sorted(
            name for name, entry in theme["sheets"].items() if not entry["present"]),
        "page_directory": pages["directory"],
        "page_files": pages["file_count"],
        "edited_pages": pages["edited_pages"][:40],
        "method": ("Reads the folders only; it does not start the interface, "
                   "so it reports which files are there and not whether every "
                   "name in them still matches a control."),
    }


def build_report(root: Path, run_tests: bool = False) -> dict:
    """Everything, in one dictionary."""
    root = Path(root)
    packages = check_packages()
    executables = check_executables()
    return {
        "application": APPLICATION,
        "version": _version(root),
        "root": str(root),
        "python": {"version": platform.python_version(),
                   "executable": sys.executable,
                   "implementation": platform.python_implementation()},
        "platform": {"system": platform.system(),
                     "release": platform.release(),
                     "machine": platform.machine()},
        "python_packages": packages,
        "external_executables": executables,
        "reference_data": check_data(root),
        "missing_packages": [row["name"] for row in packages
                             if not row["installed"]],
        "missing_executables": [row["name"] for row in executables
                                if not row["installed"]],
        "regression_tests": (run_regression_tests(root) if run_tests
                             else {"skipped": True}),
    }


def _version(root: Path) -> str:
    try:
        text = (root / "biointel" / "shell.py").read_text(encoding="utf-8")
    except OSError:
        return "unknown"
    for line in text.splitlines():
        if line.startswith("APP_VERSION"):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    return "unknown"


def _render(report: dict) -> str:
    out = [f"{report['application']} {report['version']}",
           f"Python {report['python']['version']} on "
           f"{report['platform']['system']} {report['platform']['release']} "
           f"({report['platform']['machine']})", ""]

    out.append("Python packages")
    out.append("-" * 70)
    for row in report["python_packages"]:
        mark = "yes" if row["installed"] else "NO "
        version = f" {row['version']}" if row["version"] else ""
        out.append(f"  [{mark}] {row['name']}{version}")
        if not row["installed"]:
            out.append(f"         without it: {row['purpose']}")
            out.append(f"         install:    pip install {row['distribution']}")

    out.append("")
    out.append("External programs (none of these is required)")
    out.append("-" * 70)
    for row in report["external_executables"]:
        mark = "yes" if row["installed"] else "no "
        out.append(f"  [{mark}] {row['name']}")
        if not row["installed"]:
            out.append(f"         adds: {row['purpose']}")
            out.append(f"         from: {row['homepage']}")

    data = report["reference_data"]
    out.append("")
    out.append("Reference data")
    out.append("-" * 70)
    if not data.get("known"):
        out.append("  No data folder is recorded yet.")
        if data.get("note"):
            out.append(f"  {data['note']}")
    else:
        out.append(f"  folder:  {data['folder']}")
        out.append(f"  profile: {data.get('profile') or 'not recorded'}")
        out.append(f"  sources installed: {data.get('sources_installed', 0)}")
        if data.get("note"):
            out.append(f"  {data['note']}")

    tests = report["regression_tests"]
    out.append("")
    if tests.get("skipped"):
        out.append("Regression tests: not run (pass --tests to run them).")
    else:
        out.append(f"Regression tests: {tests.get('summary', '')}")

    missing = report["missing_packages"]
    out.append("")
    if missing:
        out.append("Missing packages: " + ", ".join(missing))
        out.append("All at once:  pip install "
                   + " ".join(row["distribution"]
                              for row in report["python_packages"]
                              if not row["installed"]))
    else:
        out.append("Every Python package this application uses is installed.")
    return "\n".join(out)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="doctor", description="Report what is installed and what is not.")
    parser.add_argument("--json", action="store_true",
                        help="print the report as JSON")
    parser.add_argument("--tests", action="store_true",
                        help="also run the regression suite (slow)")
    parser.add_argument("--root", default=str(Path(__file__).resolve().parents[1]),
                        help="the application folder to inspect")
    args = parser.parse_args(argv)

    report = build_report(Path(args.root), run_tests=args.tests)
    print(json.dumps(report, indent=2) if args.json else _render(report))
    # A missing optional program is not a failure; a missing package is.
    return 1 if report["missing_packages"] else 0


if __name__ == "__main__":
    sys.exit(main())
