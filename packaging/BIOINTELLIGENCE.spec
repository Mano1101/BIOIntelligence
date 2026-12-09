# PyInstaller spec for a Windows onedir build of BIOINTELLIGENCE 1.0.0.
#
# Build it with packaging\BUILD_WINDOWS.bat, which is the only supported way.
#
# The entry point is run_biointelligence.py, which opens the catalogue.
# PyInstaller ships only what it is told to ship, and this application reads
# a great deal from disk by path: the catalogue, 157 pictures, the skills and
# Biomni registries, 36 Qt Designer files, the stylesheets, the logo, and the
# 3Dmol viewer that the structure pages load into a web view.
#
# An earlier version of this file listed those by extension. It listed .ui,
# .qss, .json, .csv, .png and .svg -- and so it quietly left out
# 3Dmol-min.js and viewer.html, and the structure viewer came up blank in
# the built application while working perfectly from source. It also named
# the data files one by one, so biomni_tools.json was missing the day it was
# added.
#
# Both mistakes have the same shape: a list that has to be kept in step with
# the tree by hand. So this walks the package instead and ships every file
# that is not Python. tests/test_packaging.py checks that nothing is missed.
import os
from pathlib import Path

root = Path(SPECPATH).parent
package = root / "biointel"

SKIP_DIRS = {"__pycache__", ".pytest_cache"}
SKIP_SUFFIXES = {".py", ".pyc", ".pyo"}

datas = []
for found in package.rglob("*"):
    if not found.is_file():
        continue
    if SKIP_DIRS.intersection(found.parts):
        continue
    if found.suffix.lower() in SKIP_SUFFIXES:
        continue
    datas.append((str(found), str(found.parent.relative_to(root))))

# Read beside the application by the About and Build Status pages.
for name in ("BUILD_AND_RUN.md", "LICENSES.md", "THIRD_PARTY_NOTICES.md"):
    if (root / name).exists():
        datas.append((str(root / name), "."))

binaries = []

# Every module of this package, by name.
#
# PyInstaller finds what to ship by reading import statements, and the
# shell no longer has any for its pages: it imports them by name when a
# page is opened, so that start-up does not pay for thirty pages nobody
# asked for. Static analysis cannot see that, and the first build after
# the change produced an application whose catalogue loaded and whose
# every page then failed with ModuleNotFoundError.
#
# Listing them is not optional and must not be a hand-written list either,
# or the next module added goes missing the day it is added. The package
# is walked instead.
hiddenimports = ["biointel.catalogue_ui", "biointel.shell"]
for found in sorted(package.glob("*.py")):
    if found.stem != "__init__":
        hiddenimports.append(f"biointel.{found.stem}")

# Packages that read their own data by path. Each is wrapped because the
# optional ones may not be installed on the machine doing the build, and a
# build must not stop over a feature the user may never open; what is absent
# here is absent in the built application too, and its page says so.
from PyInstaller.utils.hooks import collect_all, collect_data_files

for name in ("Bio.Align.substitution_matrices",):
    try:
        datas += collect_data_files(name)
    except Exception:
        pass

for name in ("rdkit", "skimage", "openmm", "biotite", "flowkit"):
    try:
        extra_datas, extra_binaries, extra_hidden = collect_all(name)
    except Exception:
        continue
    datas += extra_datas
    binaries += extra_binaries
    hiddenimports += extra_hidden

# -- lean or full ----------------------------------------------------------
#
# Set BIOINTEL_BUILD=full to bundle every optional package installed on the
# build machine. The default is lean, and the difference is large.
#
# The deep-learning stack is why. Nothing in this application imports torch:
# tools/probe_startup_imports.py opens all 34 pages and torch never appears.
# It arrives through the single-cell packages, and PyInstaller follows the
# chain and ships about 2 GB of it, most of that one file. A lean build
# leaves it out, and the pages that would have needed it report their
# package missing -- the same thing they do from source when it is not
# installed, and the same thing the variant pages already do for pysam.
#
# A full build is the right choice if those pages matter more than the size
# of the installer. Nothing is removed from the source either way.
HEAVY = [
    "torch", "torchvision", "torchaudio", "triton", "tensorflow", "jax",
    "jaxlib", "transformers", "scvi", "scvi_tools", "lightning",
    "pytorch_lightning", "nvidia",
    # The single-cell stack that reaches for them.
    "scanpy", "cellxgene_census", "tiledbsoma", "pydeseq2",
    # And the JIT they pull in. The Windows build reported
    #   Library not found: could not resolve 'tbb12.dll', dependency of
    #   numba\np\ufunc\tbbpool.cp312-win_amd64.pyd
    # A .pyd whose DLL is missing does not raise on import: the Windows
    # loader fails the process, with no traceback and no exit message,
    # which is what the built application did. Nothing here imports numba.
    "numba", "llvmlite",
]
lean = os.environ.get("BIOINTEL_BUILD", "lean").lower() != "full"
excludes = ["tkinter", "pytest", "_pytest"] + (HEAVY if lean else [])
print(f"BIOINTELLIGENCE spec: {'lean' if lean else 'full'} build; "
      f"{len(excludes)} excluded packages")

icon = root / "biointel" / "assets" / "biointel.ico"

a = Analysis(
    [str(root / "run_biointelligence.py")],
    pathex=[str(root)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="BIOINTELLIGENCE",
    console=False,
    disable_windowed_traceback=False,
    icon=str(icon) if icon.exists() else None,
)
coll = COLLECT(
    exe, a.binaries, a.datas,
    strip=False, upx=False,
    name="BIOINTELLIGENCE",
)
