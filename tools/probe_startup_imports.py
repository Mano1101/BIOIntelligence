"""Which third-party packages the application really needs in order to open.

requirements.txt is split into what must install and what need not, and the
split has to be a measurement rather than a reading of the source: an import
written at the top of a module costs nothing until something imports that
module, and most of this application's heavy imports sit inside the function
that uses them.

So this launches the application, opens every page, and records what was
imported along the way, by wrapping ``__import__`` before anything else is
loaded. Run it after adding a page or moving an import:

    QT_QPA_PLATFORM=offscreen python -I tools/probe_startup_imports.py

Anything it prints under "needed to start" belongs in requirements.txt.
Anything under "never imported" belongs in requirements-optional.txt.
"""
import builtins
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS",
                      "--no-sandbox --disable-gpu-compositing")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

#: Every third-party package named in either requirements file.
WATCHED = {
    "PySide6", "numpy", "pandas", "scipy", "matplotlib", "Bio", "PIL",
    "skimage", "sklearn", "statsmodels", "networkx", "rdkit", "requests",
    "psutil",
    "biotite", "mdtraj", "RNA", "tifffile", "cv2", "anndata", "scanpy",
    "pydeseq2", "h5py", "cellxgene_census", "tiledbsoma", "pyteomics",
    "psims", "flowkit", "libsbml", "openpyxl", "openai",
    "openmm", "openbabel", "pysam", "pdbfixer",
}


def main() -> int:
    real = builtins.__import__
    used = set()

    def spy(name, *args, **kwargs):
        top = name.split(".")[0]
        if top in WATCHED:
            used.add(top)
        return real(name, *args, **kwargs)

    builtins.__import__ = spy
    try:
        from PySide6.QtWidgets import QApplication
        app = QApplication([])
        from biointel.shell import Shell, PAGE_INDEX
        at_import = sorted(used)
        window = Shell()
        for index in sorted(PAGE_INDEX.values()):
            window.go(index)
            app.processEvents()
    finally:
        builtins.__import__ = real

    print("needed to start:")
    print("  " + ", ".join(at_import))
    extra = sorted(used - set(at_import))
    print("needed to open a page:")
    print("  " + (", ".join(extra) if extra else "(none beyond the above)"))
    print("never imported (optional):")
    print("  " + ", ".join(sorted(WATCHED - used)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
