"""Write every page of the application out as a Qt Designer file.

    python tools/export_ui.py              # into biointel/ui/
    python tools/export_ui.py --out FOLDER # somewhere else
    python tools/export_ui.py --page "Molecular Docking"

The application builds its pages in Python, so these files are generated from
the real, built pages rather than kept by hand: what comes out is what is on
screen, with every widget named. Edit one in Qt Designer, save it in
``biointel/ui``, and the application applies the editable properties the next
time it starts. Delete a file to go back to the shipped layout.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default="", help="folder to write into")
    parser.add_argument("--page", action="append", default=[],
                        help="only this page; may be given more than once")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args(argv)

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from biointel import shell as shell_module
    from biointel import ui_blueprint

    application = QApplication.instance() or QApplication([])
    # Export what the code builds, not what an existing file has already
    # rewritten. Without this the export reads the .ui file's own text back
    # out of the page and writes it into the same file, so a label the code
    # stopped producing is re-exported for ever.
    ui_blueprint.disable_apply()
    window = shell_module.Shell()
    destination = Path(args.out) if args.out else ui_blueprint.ui_directory()
    destination.mkdir(parents=True, exist_ok=True)

    wanted = set(args.page) if args.page else None
    written, skipped = [], []
    for index, title in enumerate(shell_module.NAV_ITEMS):
        if wanted is not None and title not in wanted:
            continue
        try:
            # The page is exported as it is when it is built, not after it has
            # been shown. Some pages add widgets the first time they are
            # displayed; exporting those would put names in the file that are
            # not there when the application reads it back, and every key
            # after them would shift onto the wrong widget.
            #
            # frame(), not pages.widget(index). Pages are built on demand, so
            # the stack holds a placeholder for every page nobody has opened.
            # A placeholder is not None, so asking the stack by position both
            # missed the guard below and exported the placeholder's own empty
            # blueprint -- which overwrote a real .ui file with a bare QWidget.
            # frame() builds the page first and returns the surround the file
            # is keyed from.
            page = window.frame(index)
            if page is None:
                skipped.append((title, "this page has no interface file"))
                continue
            text = ui_blueprint.export_page(page, title)
            target = destination / f"{ui_blueprint.slug(title)}.ui"
            target.write_text(text, encoding="utf-8")
            written.append(target)
            if not args.quiet:
                print(f"{title:28} -> {target.name}")
        except Exception as error:
            skipped.append((title, f"{type(error).__name__}: {error}"))

    if not args.quiet:
        print(f"\n{len(written)} page(s) written to {destination}")
        for title, reason in skipped:
            print(f"  skipped {title}: {reason}")
    window.close()
    return 0 if written else 1


if __name__ == "__main__":
    raise SystemExit(main())
