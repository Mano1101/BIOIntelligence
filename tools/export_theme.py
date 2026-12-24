"""Write the built-in stylesheets back out as editable theme files.

    python tools/export_theme.py              # into biointel/theme/
    python tools/export_theme.py --out FOLDER
    python tools/export_theme.py --sheet dark

The application reads ``biointel/theme/*.qss`` when they are there and falls
back to the stylesheets built into ``widgets.py`` when they are not. This tool
writes the built-in ones out, which is how to start again after an edit that
did not work out: delete the file, or overwrite it from here.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

HEADER = """/* BIOINTELLIGENCE theme: {name}.qss
 *
 * This file is the application's stylesheet. Edit it and restart the
 * application to see the change -- no Python, no rebuild. It is ordinary
 * Qt Style Sheet syntax, which is CSS with Qt's widget names, so Qt
 * Designer's stylesheet editor will open it too.
 *
 * If this file is deleted or cannot be parsed, the application falls back
 * to the stylesheet built into widgets.py and carries on, so a mistake
 * here cannot stop the program starting.
 *
 * To start again from the shipped version: python tools/export_theme.py
 */

"""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default="")
    parser.add_argument("--sheet", action="append", default=[])
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args(argv)

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from biointel import core_theme_files, widgets

    destination = (Path(args.out) if args.out
                   else core_theme_files.theme_directory())
    destination.mkdir(parents=True, exist_ok=True)
    wanted = set(args.sheet) if args.sheet else set(core_theme_files.SHEETS)
    written = 0
    for name, attribute in sorted(core_theme_files.SHEETS.items()):
        if name not in wanted:
            continue
        text = getattr(widgets, attribute)
        target = destination / f"{name}.qss"
        target.write_text(HEADER.format(name=name) + text.strip() + "\n",
                          encoding="utf-8")
        written += 1
        if not args.quiet:
            print(f"{name:16} -> {target}")
    if not args.quiet:
        print(f"\n{written} stylesheet(s) written to {destination}")
    return 0 if written else 1


if __name__ == "__main__":
    raise SystemExit(main())
