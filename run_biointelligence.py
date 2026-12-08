"""Start BIOINTELLIGENCE.

Opens the catalogue: twelve categories, sixty-five subcategories, 394 methods.
Choosing a method that has an implementation opens the application page that
serves it; the rest say plainly that nothing implements them yet.

    python run_biointelligence.py              the catalogue
    python run_biointelligence.py --shell      straight to the working pages
    python run_biointelligence.py --self-check build both windows and exit
"""
import sys


def self_check():
    """Build both windows, print what was found, and exit.

    This is what the build scripts run against the frozen application. A
    packaged build can be missing a data file that the source tree has, and
    the failure shows up as a window that never appears -- so the check has
    to go further than "the process is still alive", which is all the
    Windows workflow could do before this existed.

    Prints a line per thing checked and returns non-zero on the first one
    that fails, so the build log says which.
    """
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication(sys.argv)
    problems = []

    from biointel.catalogue_ui import MainWindow
    window = MainWindow()
    catalogue = window.catalogue
    if catalogue.error:
        problems.append(f"catalogue did not load: {catalogue.error}")
    methods = sum(len(sub["methods"])
                  for category in catalogue.categories
                  for sub in category["subs"])
    print(f"  catalogue: {len(catalogue.categories)} categories, "
          f"{methods} methods")
    if methods == 0:
        problems.append("the catalogue is empty; its data file is missing "
                        "from this build")

    from biointel.shell import Shell, PAGE_INDEX
    shell = Shell()
    print(f"  pages: {len(PAGE_INDEX)}")
    for name, index in sorted(PAGE_INDEX.items(), key=lambda kv: kv[1]):
        try:
            shell.go(index)
        except Exception as error:               # noqa: BLE001
            problems.append(f"page {name!r} raised "
                            f"{type(error).__name__}: {error}")

    from pathlib import Path
    import biointel
    assets = Path(biointel.__file__).resolve().parent / "assets"
    for needed in ("3Dmol-min.js", "viewer.html", "biointel.ico"):
        if not (assets / needed).is_file():
            problems.append(f"{needed} is missing from this build")
    print(f"  assets: {assets}")

    app.processEvents()
    del shell, window

    if problems:
        print()
        for problem in problems:
            print(f"  FAILED: {problem}")
        return 1
    print("  self-check passed")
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
