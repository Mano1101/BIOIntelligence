"""Failures must be reported in words the user can act on.

Panels report with ``QMessageBox.warning(..., str(exc))``. That is right for
the ValueErrors they raise themselves, whose text is written for the user, and
wrong for everything else: driving every panel with generated data surfaced
"Protein site mapping: 'localization_probability'" (a bare KeyError) and
"RNA-seq sample sheet: GGGGAAACCCC..." (a FileNotFoundError carrying only the
path) as the entire explanation of what had gone wrong.
"""
import pathlib
import re

import pytest

import biointel
from biointel.widgets import explain_error, missing_modules, optional_dependency_message

PACKAGE = pathlib.Path(biointel.__file__).parent


# -- the explainer ----------------------------------------------------------

def test_a_key_error_names_the_missing_column_in_a_sentence():
    message = explain_error(KeyError("localization_probability"))
    assert "localization_probability" in message
    assert len(message.split()) > 6, f"not a sentence: {message!r}"


def test_a_file_not_found_says_so():
    message = explain_error(FileNotFoundError(2, "Sample sheet not found", "/tmp/x.csv"))
    assert message.startswith("File not found:")
    assert "/tmp/x.csv" in message


def test_a_permission_error_says_what_to_do():
    message = explain_error(PermissionError(13, "Permission denied", "/tmp/locked.csv"))
    assert "Permission denied" in message and "another" in message


@pytest.mark.parametrize("exc", [
    ValueError("Choose two different groups to compare."),
    RuntimeError("Could not reach PubMed (ConnectionError). Check your connection."),
])
def test_messages_written_for_the_user_pass_through_unchanged(exc):
    """These are already written for the reader; wrapping them would be worse."""
    assert explain_error(exc) == str(exc)


def test_an_exception_with_no_message_still_explains_itself():
    assert explain_error(IndexError()) == "IndexError with no message."


def test_an_unexpected_type_is_named():
    """The user cannot act on it, but a bug report can."""
    assert explain_error(TypeError("unsupported operand")) == "TypeError: unsupported operand"


def test_explainer_never_returns_an_empty_string():
    for exc in (KeyError(""), ValueError(""), RuntimeError(""), OSError(),
                TypeError(), Exception()):
        assert explain_error(exc).strip(), f"{type(exc).__name__} explained as nothing"


# -- the panels use it ------------------------------------------------------

RAW = re.compile(r"QMessageBox\.(?:warning|critical|information)\([^;\n]*?\bstr\((?:exc|e|err|error)\)")


@pytest.mark.parametrize("path", sorted(PACKAGE.glob("mod_*.py")), ids=lambda p: p.stem)
def test_no_panel_shows_a_raw_exception_as_its_whole_message(path):
    offenders = [f"{path.name}:{n}" for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
                 if RAW.search(line)]
    assert not offenders, (
        "these pass a raw exception straight to the user; use explain_error(): "
        + ", ".join(offenders))


def test_the_sample_sheet_error_carries_a_message_not_just_a_path():
    """It raised FileNotFoundError(path), so the user saw only their own input."""
    from biointel import core_rnaseq
    with pytest.raises(FileNotFoundError) as caught:
        core_rnaseq.validate_nfcore_samplesheet("definitely-not-a-file", True)
    assert caught.value.strerror, "the exception carries no message at all"
    assert "not found" in explain_error(caught.value).lower()


# -- optional dependencies --------------------------------------------------

def test_missing_modules_reports_only_what_is_absent():
    assert missing_modules("sys", "os") == []
    assert missing_modules("sys", "definitely_not_installed_xyz") == \
        ["definitely_not_installed_xyz"]


def test_a_satisfied_feature_produces_no_message():
    assert optional_dependency_message("Anything", "sys", "os") == ""


def test_a_missing_feature_names_every_package_and_the_install_line():
    message = optional_dependency_message("Reading mzML files",
                                          "nosuchpkg_a", "nosuchpkg_b")
    assert "Reading mzML files" in message
    assert "nosuchpkg_a" in message and "nosuchpkg_b" in message
    assert "pip install nosuchpkg_a nosuchpkg_b" in message


def test_mzml_import_checks_psims_as_well_as_pyteomics():
    """pyteomics imports fine without psims, then refuses to parse mzML."""
    source = (PACKAGE / "mod_discovery.py").read_text(encoding="utf-8")
    gate = re.search(r"optional_dependency_message\(([^)]*)\)", source)
    assert gate, "the mzML button no longer checks its dependencies"
    assert "pyteomics" in gate.group(1) and "psims" in gate.group(1), (
        "checking pyteomics alone leaves mzML import broken with a "
        "PyteomicsError the user cannot act on")


def test_requirements_record_psims():
    # It lives in requirements-optional.txt: mzML import is a feature, not
    # something the application needs in order to open. What matters is that
    # it is written down somewhere a build will install from, so the feature
    # is not quietly broken.
    root = PACKAGE.parent
    text = "\n".join(
        (root / name).read_text(encoding="utf-8")
        for name in ("requirements.txt", "requirements-optional.txt")
        if (root / name).exists())
    assert "psims" in text, "psims is needed to parse mzML but is not recorded"
