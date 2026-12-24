"""Guards on the build.

A packaging fault shows up in no other test: the suite imports from source,
where every data file is already on disk. The frozen application reads a lot
of that by path, and a spec that does not collect it raises before the window
appears.

Everything checked here is something that has actually gone wrong in this
project, which is why each test says what it is protecting against.
"""
import ast
import pathlib
import re
import struct

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
SPEC = ROOT / "packaging" / "BIOINTELLIGENCE.spec"
ISS = ROOT / "packaging" / "BIOINTELLIGENCE.iss"
BUILD = ROOT / "packaging" / "BUILD_WINDOWS.bat"
ICON = ROOT / "biointel" / "assets" / "biointel.ico"


# ---------------------------------------------------- one build, not three

def test_there_is_exactly_one_build_script_and_one_spec_and_one_installer():
    """Three competing chains is how a build becomes unrunnable.

    The project carried a top-level spec, a packaging spec, two Inno scripts
    and an NSIS one, and the top-level pair -- the ones a person reaches
    first -- were the broken ones. They are in packaging/retired/ now.
    """
    live = [p for p in ROOT.rglob("*.spec")
            if "retired" not in p.parts and ".venv" not in p.parts]
    assert live == [SPEC], [str(p.relative_to(ROOT)) for p in live]

    iss = [p for p in ROOT.rglob("*.iss") if "retired" not in p.parts]
    assert iss == [ISS], [str(p.relative_to(ROOT)) for p in iss]

    bats = sorted(p.name for p in ROOT.rglob("*.bat")
                  if "retired" not in p.parts and ".venv" not in p.parts)
    assert bats == ["BUILD_WINDOWS.bat", "RUN.bat", "run_from_source.bat"], bats


def test_the_retired_scripts_explain_themselves():
    readme = ROOT / "packaging" / "retired" / "README.md"
    assert readme.is_file(), "retired scripts with no note become live again"
    text = readme.read_text(encoding="utf-8")
    assert "build_windows.bat" in text and "pytest" in text


# ------------------------------------------------------------- the spec

def test_the_spec_exists_and_parses():
    assert SPEC.is_file()
    ast.parse(SPEC.read_text(encoding="utf-8"))


def test_the_spec_ships_every_non_python_file_in_the_package():
    """It used to list extensions, and so it silently dropped files.

    The list was .ui, .qss, .json, .csv, .png, .svg -- which leaves out
    3Dmol-min.js and viewer.html, so the structure viewer came up blank in
    the built application while working from source. It also named the data
    files one at a time, so a new one was missing the day it was added.
    """
    spec = SPEC.read_text(encoding="utf-8")
    assert "rglob" in spec, "the spec is listing files instead of walking them"
    # Only the data collection matters here. The hidden-import list walks
    # the package with glob("*.py") on purpose, and that is a different
    # question from which data files get shipped.
    data_part = spec.split("hiddenimports")[0]
    extensions = re.findall(r'"\*\.(\w+)"', data_part)
    assert not extensions, (
        f"the spec filters data by extension again ({extensions}); that is "
        f"what lost 3Dmol-min.js")

    # And run the walk the spec describes, to see it reaches the files that
    # were missed.
    package = ROOT / "biointel"
    shipped = {p.name for p in package.rglob("*")
               if p.is_file()
               and p.suffix.lower() not in {".py", ".pyc", ".pyo"}
               and "__pycache__" not in p.parts}
    for needed in ("3Dmol-min.js", "viewer.html", "biomni_tools.json",
                   "catalogue.json", "biointel.ico"):
        assert needed in shipped, needed


def test_biopython_runtime_data_is_collected():
    """PairwiseAligner loads its substitution matrices from disk on first use."""
    spec = SPEC.read_text(encoding="utf-8")
    assert "Bio.Align.substitution_matrices" in spec


def test_the_matrices_really_are_read_from_disk():
    """Confirms the reason for the test above rather than assuming it."""
    align = pytest.importorskip("Bio.Align")
    data = pathlib.Path(align.substitution_matrices.__file__).parent / "data"
    assert data.is_dir(), "Biopython layout changed; revisit what the spec collects"
    assert any(data.iterdir())


def test_collecting_an_optional_package_cannot_stop_the_build():
    """The machine doing the build may not have the optional packages.

    If collect_all raises, the build must carry on without that package,
    exactly as the application does at runtime.
    """
    spec = SPEC.read_text(encoding="utf-8")
    tree = ast.parse(spec)
    guarded = any(isinstance(node, ast.Try)
                  and "collect_all" in ast.dump(node)
                  for node in ast.walk(tree))
    assert guarded, "collect_all is not wrapped, so a missing optional package stops the build"


def test_the_spec_points_at_an_icon_that_exists():
    spec = SPEC.read_text(encoding="utf-8")
    assert "biointel.ico" in spec
    assert ICON.is_file()


# ------------------------------------------------------------- the icon

def test_the_icon_has_no_png_compressed_entries():
    """Inno Setup's SetupIconFile refuses a PNG-compressed .ico.

    Every one of this icon's seven entries was PNG-compressed. Windows reads
    that happily, so the icon looked right in Explorer while the installer
    build stopped on it. tools/make_icon.py writes BMP entries.
    """
    raw = ICON.read_bytes()
    reserved, kind, count = struct.unpack("<HHH", raw[:6])
    assert reserved == 0 and kind == 1 and count
    png = []
    for index in range(count):
        entry = raw[6 + index * 16:22 + index * 16]
        width, *_rest, offset = struct.unpack("<BBBBHHII", entry)
        if raw[offset:offset + 8] == b"\x89PNG\r\n\x1a\x0a":
            png.append(width or 256)
    assert not png, f"sizes {png} are PNG-compressed; Inno Setup will refuse the file"


# -------------------------------------------------------- the installer

def test_the_installer_version_matches_the_application():
    from biointel.shell import APP_VERSION
    found = re.search(r'#define AppVersion "([^"]+)"',
                      ISS.read_text(encoding="utf-8"))
    assert found, "the installer script has no AppVersion"
    assert found.group(1) == APP_VERSION


def test_the_installer_has_a_fixed_appid():
    """Without one, an upgrade installs beside the old copy instead of over it."""
    text = ISS.read_text(encoding="utf-8")
    assert re.search(r"^AppId=\{\{[0-9A-F-]{36}\}", text, re.M | re.I), \
        "the installer needs a fixed AppId GUID"


def test_the_installer_does_not_use_a_directive_older_inno_rejects():
    """"x64compatible" arrived in Inno Setup 6.3.

    On 6.0 to 6.2 the compiler stops with "Value of [Setup] section
    directive is invalid" and writes nothing, which is one of the ways this
    script refused to build. The newer spelling is allowed, but only behind
    a version check.
    """
    text = ISS.read_text(encoding="utf-8")
    if "x64compatible" in text:
        assert "EncodeVer(6,3,0)" in text, (
            "x64compatible is used without a #if VER guard, so Inno Setup "
            "6.0-6.2 cannot compile this script")


def test_the_installer_points_at_files_that_exist():
    text = ISS.read_text(encoding="utf-8")
    found = re.search(r"^SetupIconFile=(.+)$", text, re.M)
    assert found, "no SetupIconFile"
    target = (ISS.parent / found.group(1).strip().replace("\\", "/")).resolve()
    assert target.is_file(), f"SetupIconFile points at {target}, which is not there"


def test_the_installer_says_where_it_writes_and_the_build_agrees():
    text = ISS.read_text(encoding="utf-8")
    out = re.search(r"^OutputDir=(.+)$", text, re.M)
    assert out, "no OutputDir"
    folder = (ISS.parent / out.group(1).strip().replace("\\", "/")).resolve()
    assert folder.name == "installer"
    # The build script must name the same place, or it tells the user to
    # look somewhere empty -- which it used to.
    assert "installer\\BIOINTELLIGENCE_Setup" in BUILD.read_text(encoding="utf-8")


# ----------------------------------------------------- the build script

def commands(path):
    """The script with its REM comments removed.

    The header comment describes the whole build, PyInstaller included, so
    an order check against the raw text reads the comment rather than the
    script.
    """
    lines = []
    for line in path.read_bytes().decode().split("\r\n"):
        stripped = line.strip()
        if stripped.upper().startswith("REM") or stripped.startswith("::"):
            continue
        lines.append(line)
    return "\n".join(lines)


def balance(line):
    """Parentheses in a line, ignoring the ones escaped for echo as ^( ^)."""
    opens = line.count("(") - line.count("^(")
    closes = line.count(")") - line.count("^)")
    return opens - closes


def test_the_build_script_runs_the_tests_before_building():
    script = commands(BUILD)
    assert "run_tests.py" in script
    assert script.index("run_tests.py") < script.index("PyInstaller")


def test_the_build_script_does_not_run_the_whole_suite_in_one_process():
    """This is the fault that made the build impossible to complete.

    `python -m pytest -q` over all 155 files aborts at interpreter shutdown
    on memory held by the many Qt windows -- after every test has passed.
    pytest returns non-zero, and the script concluded the suite had failed
    and refused to build.
    """
    script = BUILD.read_text(encoding="utf-8")
    assert not re.search(r"pytest\s+-q\s*$", script, re.M), \
        "the whole suite in one process aborts at shutdown; use tools/run_tests.py"


def test_a_failing_optional_package_does_not_stop_the_build():
    """Several have no Windows wheel; one of them used to stop everything."""
    script = BUILD.read_text(encoding="utf-8")
    assert "install_optional.py" in script
    assert "requirements-optional.txt" not in script.replace(
        "install_optional.py", ""), \
        "the optional packages must not be handed to pip in one command"
    helper = (ROOT / "tools" / "install_optional.py").read_text(encoding="utf-8")
    assert "return 0" in helper, "the helper must never fail the build"


def test_the_build_script_can_be_told_to_skip_the_tests_and_says_so():
    """A blocked user needs a way through that does not hide what it cost."""
    script = BUILD.read_text(encoding="utf-8")
    assert "nocheck" in script
    assert "tests were skipped" in script.lower()


# ------------------------------------------------------ batch file rules

BATCH_FILES = ["packaging/BUILD_WINDOWS.bat", "packaging/RUN.bat",
               "run_from_source.bat"]


@pytest.mark.parametrize("name", BATCH_FILES)
def test_batch_files_use_windows_line_endings(name):
    """A .bat with bare newlines can mis-parse labels."""
    data = (ROOT / name).read_bytes()
    assert b"\r\n" in data, f"{name} has no CRLF line endings"
    assert b"\n" not in data.replace(b"\r\n", b""), f"{name} mixes LF with CRLF"


@pytest.mark.parametrize("name", BATCH_FILES)
def test_batch_parentheses_balance(name):
    text = (ROOT / name).read_bytes().decode()
    depth = 0
    for line in text.split("\r\n"):
        stripped = line.strip()
        if stripped.upper().startswith("REM") or stripped.startswith("::"):
            continue
        depth += balance(line)
    assert depth == 0, f"{name} has unbalanced parentheses ({depth})"


@pytest.mark.parametrize("name", BATCH_FILES)
def test_program_files_x86_is_never_expanded_inside_a_block(name):
    """cmd parses an if-block before expanding variables.

    The ')' inside %ProgramFiles(x86)% then closes the block early.
    """
    text = (ROOT / name).read_bytes().decode()
    depth, bad = 0, []
    for number, line in enumerate(text.split("\r\n"), start=1):
        stripped = line.strip()
        if stripped.upper().startswith("REM") or stripped.startswith("::"):
            continue
        if "ProgramFiles(x86)" in line and depth > 0:
            bad.append(number)
        depth += balance(line)
    assert not bad, f"{name} expands ProgramFiles(x86) inside a block at {bad}"


@pytest.mark.parametrize("name", BATCH_FILES)
def test_every_goto_has_a_label(name):
    text = (ROOT / name).read_bytes().decode()
    labels = set(re.findall(r"^:(\w+)", text, re.M))
    for target in re.findall(r"goto :(\w+)", text):
        assert target == "eof" or target in labels, \
            f"{name} jumps to :{target}, which does not exist"


def test_every_exit_path_pauses_so_errors_stay_readable():
    """Double-clicked from Explorer, the window closes instantly without this."""
    text = BUILD.read_bytes().decode()
    assert text.count("pause") >= 2
    assert "build_log.txt" in text, "the user needs a log file to send"


# ------------------------------------------------------- the entry points

def test_the_entry_point_and_module_launch_both_exist():
    assert (ROOT / "run_biointelligence.py").is_file()
    assert (ROOT / "biointel" / "__main__.py").is_file(), \
        "run_from_source.bat calls `python -m biointel`, which needs __main__.py"


def test_requirements_do_not_list_a_package_with_no_windows_build():
    lines = [line.split("#")[0].strip()
             for line in (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines()]
    for line in filter(None, lines):
        assert not line.lower().startswith("pysam"), (
            "pysam has no Windows wheel; it belongs in the conda note, not "
            "in the file a Windows build installs from")


# ------------------------------------------------------- the cloud build

def test_the_github_workflow_builds_checks_and_packages():
    """The cloud build is where the Windows installer actually comes from.

    It is two jobs rather than one. They were chained, suite first, and the
    suite is slow enough on a Windows runner that the job hit its limit
    before anything was built -- so nothing was ever produced. The artifact
    is now gated on the frozen application's own self-check, which catches
    the packaging faults a test run cannot see, and the suite runs beside
    it with a result on the same page.
    """
    candidates = sorted((ROOT / ".github" / "workflows").glob("*windows*.yml"))
    assert len(candidates) == 1, [p.name for p in candidates]
    yaml = pytest.importorskip("yaml")
    spec = yaml.safe_load(candidates[0].read_text(encoding="utf-8"))
    jobs = spec["jobs"]
    assert set(jobs) == {"build", "test"}, list(jobs)

    build = jobs["build"]
    assert build["runs-on"].startswith("windows"), \
        "PyInstaller does not cross-compile"
    names = [step.get("name", step.get("uses", "")) for step in build["steps"]]
    joined = " | ".join(names).lower()
    for needed in ("build the application", "starts", "installer"):
        assert needed in joined, f"the build job does not {needed}"
    # The self-check has to come after the build and before the upload, or
    # it is gating nothing.
    at = lambda text: next(i for i, n in enumerate(names)
                           if text in n.lower())                 # noqa: E731
    assert at("build the application") < at("starts") < at("upload the installer")

    test = jobs["test"]
    assert test["runs-on"].startswith("windows")
    assert "run_tests.py" in candidates[0].read_text(encoding="utf-8")
    assert test["timeout-minutes"] >= build["timeout-minutes"], \
        "the suite is the slow job; it needs at least as long as the build"


def test_the_workflow_gives_each_test_chunk_a_time_limit():
    """A chunk that never returns used to burn the whole job."""
    body = (ROOT / ".github" / "workflows" / "windows-build.yml").read_text(encoding="utf-8")
    assert "--timeout" in body
    runner = (ROOT / "tools" / "run_tests.py").read_text(encoding="utf-8")
    assert "TimeoutExpired" in runner
    assert "gave up" in runner


def test_the_cloud_build_uses_the_same_chain_as_the_local_one():
    """Two chains drift, and the one nobody runs locally is the one that
    breaks."""
    body = (ROOT / ".github" / "workflows" / "windows-build.yml").read_text(encoding="utf-8")
    assert "packaging/BIOINTELLIGENCE.spec" in body
    assert "tools/run_tests.py" in body
    assert "install_optional.py" in body
    assert "--self-check" in body
    runs = "\n".join(line for line in body.splitlines()
                     if not line.lstrip().startswith("#"))
    assert not re.search(r"pytest\s+-q", runs), \
        "the workflow aborts at shutdown the same way the batch file did"


# ------------------------------------------------------------- documents

def test_the_guide_tells_an_installed_user_what_they_need():
    text = (ROOT / "START_HERE.txt").read_bytes().decode()
    assert "SmartScreen" in text
    assert "Start menu" in text
    assert "Uninstall" in text


def test_the_build_route_is_documented():
    readme = (ROOT / "README.md").read_bytes().decode()
    assert "BUILD_WINDOWS.bat" in readme, "nothing documents how to build"
    assert "run_from_source.bat" in readme


def test_third_party_work_is_credited_with_its_licence():
    notices = (ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
    assert "SynthID Bio" in notices
    assert "Apache License 2.0" in notices
    assert "github.com/google-deepmind/synthidbio" in notices


# --------------------------------------------- the built application works

def test_the_build_script_checks_the_application_it_just_built():
    """An .exe can be produced and still never open a window.

    If a data file did not get packaged the application dies before its
    window appears, and nothing else in the build would notice.
    """
    script = commands(BUILD)
    assert "--self-check" in script
    assert script.index("PyInstaller") < script.index("--self-check")


def test_the_entry_point_offers_a_self_check():
    source = (ROOT / "run_biointelligence.py").read_text(encoding="utf-8")
    assert "--self-check" in source
    assert "def self_check" in source


def test_the_self_check_actually_checks_something(qapp):
    """A self-check that passes on an empty build is worse than none."""
    import run_biointelligence
    source = (ROOT / "run_biointelligence.py").read_text(encoding="utf-8")
    for needed in ("catalogue", "PAGE_INDEX", "3Dmol-min.js"):
        assert needed in source, f"the self-check does not look at {needed}"
    assert run_biointelligence.self_check() == 0


def test_the_lean_build_leaves_out_the_deep_learning_stack():
    """Nothing here imports torch, and PyInstaller ships about 2 GB of it.

    tools/probe_startup_imports.py opens all 34 pages and torch never
    appears. It arrives through the single-cell packages. A full build is
    still available with BIOINTEL_BUILD=full.
    """
    spec = SPEC.read_text(encoding="utf-8")
    assert "BIOINTEL_BUILD" in spec
    assert '"torch"' in spec
    assert "full" in spec


def test_the_runner_tells_a_shutdown_crash_from_a_failing_test():
    """The distinction is the whole reason the build can complete.

    Qt tears its web engine profile down after pytest has printed its
    summary, and a chunk that built enough windows dies there with every
    test already passed. Reading that as a failure is what stopped the
    build; hiding it would be worse.
    """
    source = (ROOT / "tools" / "run_tests.py").read_text(encoding="utf-8")
    assert "aborted" in source
    assert "interpreter shutdown" in source
    # It must still fail on a real failure.
    assert "bad.append" in source
    assert "FAILED" in source


def test_the_self_check_reports_even_with_no_console(qapp, tmp_path, monkeypatch):
    """The packaged application is windowed, so Windows gives it no console.

    sys.stdout is None there, and the first print raised before anything was
    reported: the Windows build failed its self-check with no message at
    all. The report has to reach a file as well.
    """
    import io
    import run_biointelligence

    monkeypatch.setattr("sys.stdout", None)
    monkeypatch.setattr("sys.stderr", None)
    code = run_biointelligence.self_check()
    # Restore before asserting, or a failure cannot be printed either.
    monkeypatch.undo()
    assert code == 0
    report = ROOT / "self_check.txt"
    assert report.is_file(), "the self-check wrote no report"
    text = report.read_text(encoding="utf-8")
    # Counted, not typed: this said "pages: 34" and had to be edited by hand
    # the first time a page was retired.
    from biointel.shell import NAV_ITEMS
    assert f"pages: {len(NAV_ITEMS)}" in text
    assert "self-check passed" in text


def test_the_windows_checks_wait_for_a_windowed_executable():
    """A GUI-subsystem binary is not waited for by default.

    The application is built with console=False, so PowerShell's "&" and a
    bare path in cmd both return immediately: the exit code is whatever was
    there before, and the check reports on a process that is still
    starting. Four CI runs failed that way with nothing wrong with the
    build.
    """
    workflow = (ROOT / ".github" / "workflows" / "windows-build.yml").read_text(encoding="utf-8")
    assert "Start-Process" in workflow and "WaitForExit" in workflow, \
        "the workflow does not wait for the application it is checking"
    assert '& "dist\\BIOINTELLIGENCE\\BIOINTELLIGENCE.exe" --self-check' not in workflow

    script = commands(BUILD)
    found = [line for line in script.splitlines() if "--self-check" in line]
    assert found, "the build script does not run the self-check"
    assert any("start /wait" in line for line in found), \
        "the build script does not wait for the windowed executable"


def test_the_spec_ships_every_module_of_the_package():
    """The shell imports its pages by name, which static analysis cannot see.

    The first build after that change produced an application whose
    catalogue loaded and whose every page then failed with
    ModuleNotFoundError. The list must be walked, not written by hand, or
    the next module added goes missing the day it is added.
    """
    spec = SPEC.read_text(encoding="utf-8")
    assert "hiddenimports" in spec
    assert 'package.glob("*.py")' in spec, \
        "the hidden imports are not walked from the package"
    import re
    shell = (ROOT / "biointel" / "shell.py").read_text(encoding="utf-8")
    referenced = set(re.findall(r'"(mod_\w+)"', shell))
    assert len(referenced) >= 25, "the page modules are no longer named here"
    on_disk = {p.stem for p in (ROOT / "biointel").glob("*.py")}
    assert referenced <= on_disk, referenced - on_disk
