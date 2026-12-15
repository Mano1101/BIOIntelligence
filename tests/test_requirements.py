"""requirements.txt has to match what the code actually imports.

An installer built from a short requirements file starts and then fails at
the first module that needs anything else, which looks to the user like a
broken application rather than a missing package.
"""
import ast
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = ROOT / "biointel"

#: import name -> the name that installs it. Only where they differ.
INSTALLS = {
    "Bio": "biopython", "PIL": "pillow", "skimage": "scikit-image",
    "sklearn": "scikit-learn", "cv2": "opencv-python", "RNA": "ViennaRNA",
    "libsbml": "python-libsbml", "cellxgene_census": "cellxgene-census",
}

#: Recorded although nothing imports it: pyteomics imports without psims and
#: then refuses to read mzML, so an installation without it is broken in a
#: way no import scan can see.
NEEDED_BUT_NOT_IMPORTED = {"psims"}

#: Imports installed from conda-forge instead; requirements.txt names them in
#: a comment and environment.yml installs them.
FROM_CONDA = {"openmm", "rdkit", "openbabel", "pysam", "pdbfixer"}


def third_party_imports():
    standard = set(sys.stdlib_module_names)
    local = {p.stem for p in PACKAGE.glob("*.py")}
    found = set()
    for path in PACKAGE.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                found |= {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                found.add(node.module.split(".")[0])
            # biointel.lazy_import defers an import until first use; the
            # module it names is still one the code imports.
            elif isinstance(node, ast.Call) and getattr(node.func, "id", "") in (
                    "lazy_module", "lazy_attr") and node.args \
                    and isinstance(node.args[0], ast.Constant):
                found.add(str(node.args[0].value).split(".")[0])
    return {name for name in found
            if name not in standard and name not in local
            and name != "biointel"}


#: Measured by tools/probe_startup_imports.py: what the application imports
#: when it opens and when every page is visited. These belong in
#: requirements.txt; everything else belongs in requirements-optional.txt.
CORE = {
    "PySide6", "numpy", "pandas", "scipy", "matplotlib", "Bio", "PIL",
    "skimage", "sklearn", "statsmodels", "networkx", "rdkit", "requests",
    "psutil",
}


def recorded(filename="requirements.txt"):
    text = (ROOT / filename).read_text(encoding="utf-8")
    names = set()
    for line in text.splitlines():
        line = line.split("#")[0].strip()
        if line:
            names.add(line.split(">=")[0].split("==")[0].strip().lower())
    return names, text


def both():
    core, core_text = recorded("requirements.txt")
    extra, extra_text = recorded("requirements-optional.txt")
    return core | extra, core_text + "\n" + extra_text


def test_the_core_file_holds_exactly_what_the_application_needs_to_start():
    """Split measured, not guessed — see tools/probe_startup_imports.py.

    A package in the core file that the application does not need to open
    makes the build fail over a feature nobody asked for, which is how this
    build broke. One missing from it means the application will not start.
    """
    listed, _ = recorded("requirements.txt")
    expected = {INSTALLS.get(name, name).lower() for name in CORE}
    assert listed == expected


def test_the_two_files_do_not_overlap():
    core, _ = recorded("requirements.txt")
    extra, _ = recorded("requirements-optional.txt")
    assert not (core & extra), f"listed in both files: {sorted(core & extra)}"


def test_every_import_is_recorded_somewhere():
    listed, text = both()
    missing = []
    for name in sorted(third_party_imports()):
        install = INSTALLS.get(name, name)
        if name in FROM_CONDA:
            assert name in text, f"{name} installs from conda but is not named"
            continue
        if install.lower() not in listed:
            missing.append(f"{name} (installs as {install})")
    assert not missing, "requirements.txt does not record: " + ", ".join(missing)


def test_nothing_is_recorded_that_the_code_never_imports():
    listed, _ = both()
    imports = third_party_imports()
    provided = {INSTALLS.get(n, n).lower() for n in imports}
    extra = sorted(listed - provided - NEEDED_BUT_NOT_IMPORTED)
    assert not extra, ("requirements.txt lists packages nothing imports: "
                       + ", ".join(extra))


def test_the_conda_environment_covers_the_same_ground():
    text = (ROOT / "environment.yml").read_text(encoding="utf-8").lower()
    for name in sorted(third_party_imports()):
        install = INSTALLS.get(name, name).lower()
        assert install in text or name.lower() in text, (
            f"environment.yml does not install {install}")
