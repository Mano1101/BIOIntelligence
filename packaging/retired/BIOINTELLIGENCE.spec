# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for BIOINTELLIGENCE.

The suite imports modules from source, where every data file is already on
disk. A frozen build reads some of them by path, so anything loaded that way
has to be collected here or the application raises before its window appears.
That has happened in this project once already, which is why
tests/test_packaging.py guards this file.
"""
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

datas = []
# PairwiseAligner reads its substitution matrices from disk on first use.
datas += collect_data_files("Bio.Align.substitution_matrices")
# RDKit's data directory is read by path too.
datas += collect_data_files("rdkit", includes=["Data/**"])
# The application's own non-Python files.
datas += [("biointel/assets", "biointel/assets")] if __import__("os").path.isdir("biointel/assets") else []

hiddenimports = []
hiddenimports += collect_submodules("biointel")
hiddenimports += ["scipy._lib.array_api_compat.numpy.fft", "sklearn.utils._typedefs"]

block_cipher = None

a = Analysis(
    ["run_biointelligence.py"],
    pathex=["."],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    # pysam has no Windows wheel and pydeseq2 drags in a large stack. Both
    # are detected at runtime and their pages say so when missing, so the
    # frozen build must not try to bundle either.
    excludes=["pysam", "pydeseq2", "tkinter", "pytest"],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="BIOINTELLIGENCE",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon="installer/biointelligence.ico" if __import__("os").path.isfile(
        "installer/biointelligence.ico") else None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="BIOINTELLIGENCE",
)
