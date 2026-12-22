"""Small checks on what a caller handed in, shared rather than repeated.

``_looks_like_path`` was written out in full in two core modules. Neither
could import the other -- core_interaction_chemistry runs the chemistry
import-order guard that CLAUDE.md section 6 describes, and pulling that in
to borrow a twelve-line helper would be a worse bug than the duplication.
A module that imports nothing but pathlib can be imported from anywhere.
"""
from __future__ import annotations

from pathlib import Path


def looks_like_path(value) -> bool:
    """True when `value` could be a filesystem path rather than file content.

    A PDB block handed in as a string is longer than any path the operating
    system will accept, and asking the filesystem about it raises rather than
    returning False, so the length and newline checks come first.
    """
    text = str(value)
    if "\n" in text or len(text) > 1000:
        return False
    try:
        return Path(text).exists()
    except OSError:
        return False
