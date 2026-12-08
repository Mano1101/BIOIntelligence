"""Start BIOINTELLIGENCE.

Opens the catalogue: twelve categories, sixty-five subcategories, 394 methods.
Choosing a method that has an implementation opens the application page that
serves it; the rest say plainly that nothing implements them yet.

    python run_biointelligence.py              the catalogue
    python run_biointelligence.py --shell      straight to the working pages
    python run_biointelligence.py --self-check build both windows and exit
"""
import os
import sys
from pathlib import Path


def _report_path():
    """Where the self-check writes, decided before anything can go wrong.

    ``--self-check-log PATH`` overrides it. Otherwise it sits beside the
    executable, which for a frozen build is the folder the build script
    looks in.
    """
    if "--self-check-log" in sys.argv:
        try:
            return Path(sys.argv[sys.argv.index("--self-check-log") + 1])
        except IndexError:
            pass
    if getattr(sys, "frozen", False):
        folder = Path(sys.executable).resolve().parent
    else:
        folder = Path(__file__).resolve().parent
    return folder / "self_check.txt"


def _writer():
    """Somewhere to write the self-check report that survives a GUI build.

    The packaged application is built with ``console=False``, so Windows
    gives it no console: ``sys.stdout`` is ``None`` and the first ``print``
    raises before anything is reported. The build then failed with no
    message at all, which is the opposite of what a self-check is for.

    So the report goes to a file beside the executable as well as to the
    console when there is one, and the caller is told where it went.
    """
    lines = []
    target = _report_path()
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.touch(exist_ok=True)
    except OSError:
        # A read-only install folder is not a reason to fail the check.
        import tempfile
        target = Path(tempfile.gettempdir()) / "biointelligence_self_check.txt"
        try:
            target.touch(exist_ok=True)
        except OSError:
            pass

    def say(text=""):
        # Written out on every line, not at the end. A frozen build can die
        # hard -- Qt's web engine taking the process down with it leaves no
        # traceback and runs no cleanup -- and a report assembled in memory
        # dies with it. Rewriting a handful of lines costs nothing and turns
        # "it failed, no message" into "it failed after this line".
        lines.append(str(text))
        stream = sys.stdout if sys.stdout is not None else sys.stderr
        if stream is not None:
            try:
                stream.write(str(text) + "\n")
                stream.flush()
            except Exception:                    # noqa: BLE001
                pass
        try:
            target.write_text("\n".join(lines) + "\n", encoding="utf-8")
        except OSError:
            pass

    def finish():
        lines.append(f"  report written to {target}")
        try:
            target.write_text("\n".join(lines) + "\n", encoding="utf-8")
        except OSError:
            pass
        return target

    return say, finish


def _attach_console():
    """Show the report in the terminal that launched a windowed build.

    Cosmetic. Windows gives a GUI subsystem process no console of its own,
    but it can borrow its parent's. If that does not work, the file written
    by _writer still has everything.
    """
    if os.name != "nt" or sys.stdout is not None:
        return
    try:
        import ctypes
        if ctypes.windll.kernel32.AttachConsole(-1):
            sys.stdout = open("CONOUT$", "w", encoding="utf-8", buffering=1)
            sys.stderr = sys.stdout
    except Exception:                            # noqa: BLE001
        pass


def self_check():
    """Build both windows, report what was found, and exit.

    This is what the build scripts run against the frozen application. A
    packaged build can be missing a data file that the source tree has, and
    the failure shows up as a window that never appears -- so the check has
    to go further than "the process is still alive", which is all the
    Windows workflow could do before this existed.
    """
    _attach_console()
    say, finish = _writer()
    problems = []

    # Qt's web engine can abort the process rather than raise, and then
    # there is no traceback and no exit message -- which is exactly how
    # this check failed on a Windows runner twice. faulthandler writes the
    # C-level stack into the same report, so a hard crash says where.
    import faulthandler
    try:
        crash_log = open(str(_report_path()) + ".crash", "w",
                         encoding="utf-8", buffering=1)
        faulthandler.enable(file=crash_log)
    except OSError:
        faulthandler.enable()

    say(f"  report: {_report_path()}")
    say(f"  python: {sys.version.split()[0]}  frozen: "
        f"{bool(getattr(sys, 'frozen', False))}")

    try:
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance() or QApplication(sys.argv)

        from biointel.catalogue_ui import MainWindow
        window = MainWindow()
        catalogue = window.catalogue
        if catalogue.error:
            problems.append(f"catalogue did not load: {catalogue.error}")
        methods = sum(len(sub["methods"])
                      for category in catalogue.categories
                      for sub in category["subs"])
        say(f"  catalogue: {len(catalogue.categories)} categories, "
            f"{methods} methods")
        if methods == 0:
            problems.append("the catalogue is empty; its data file is "
                            "missing from this build")

        say("  importing the working pages...")
        from biointel.shell import Shell, PAGE_INDEX
        say(f"  importing Qt web engine ({len(PAGE_INDEX)} pages to build)...")
        try:
            from PySide6 import QtWebEngineWidgets
            say(f"    web engine module: {QtWebEngineWidgets.__name__}")
            view = QtWebEngineWidgets.QWebEngineView()
            say("    a web engine view was created")
            view.deleteLater()
        except Exception as error:               # noqa: BLE001
            say(f"    the web engine would not start: "
                f"{type(error).__name__}: {error}")
            problems.append(f"Qt web engine: {type(error).__name__}: {error}")
        say("  building the window...")
        shell = Shell()
        say(f"  pages: {len(PAGE_INDEX)}")
        for name, index in sorted(PAGE_INDEX.items(), key=lambda kv: kv[1]):
            try:
                shell.go(index)
            except Exception as error:           # noqa: BLE001
                problems.append(f"page {name!r} raised "
                                f"{type(error).__name__}: {error}")
        say(f"  opened all {len(PAGE_INDEX)} pages")

        import biointel
        assets = Path(biointel.__file__).resolve().parent / "assets"
        for needed in ("3Dmol-min.js", "viewer.html", "biointel.ico"):
            if not (assets / needed).is_file():
                problems.append(f"{needed} is missing from this build")
        say(f"  assets: {assets}")

        app.processEvents()
        del shell, window
    except Exception as error:                   # noqa: BLE001
        import traceback
        say("  the self-check could not finish:")
        for line in traceback.format_exc().splitlines():
            say(f"    {line}")
        problems.append(f"{type(error).__name__}: {error}")

    if problems:
        say()
        for problem in problems:
            say(f"  FAILED: {problem}")
        finish()
        return 1
    say("  self-check passed")
    finish()
    return 0


def main():
    if "--self-check" in sys.argv:
        return self_check()
    if "--shell" in sys.argv:
        from biointel.shell import main as shell_main
        return shell_main()
    from biointel.catalogue_ui import main as catalogue_main
    return catalogue_main()


if __name__ == "__main__":
    raise SystemExit(main())
