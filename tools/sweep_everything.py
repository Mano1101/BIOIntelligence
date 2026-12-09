"""Open every part of the application and report what breaks.

Nothing here asserts that a screen is correct -- only that opening it does
not raise. A screen that opens with the wrong content is a separate problem
and is not what this script claims to find.
"""
import faulthandler
import os
import sys
import traceback

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS",
                      "--no-sandbox --disable-gpu-compositing")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
faulthandler.enable()

from PySide6.QtWidgets import QApplication   # noqa: E402

FAILURES = []
COUNTS = {"categories": 0, "subcategories": 0, "methods": 0,
          "tabs": 0, "shell_pages": 0}


def step(what, fn):
    try:
        fn()
        return True
    except Exception as error:                 # noqa: BLE001 - this is the point
        FAILURES.append((what, f"{type(error).__name__}: {error}",
                         traceback.format_exc()))
        return False


def sweep_catalogue(app):
    from biointel.catalogue_ui import MainWindow
    window = MainWindow()
    cat = window.catalogue
    if cat.error:
        FAILURES.append(("catalogue load", cat.error, ""))
        return window
    step("overview", window.show_overview)
    for index, category in enumerate(cat.categories):
        COUNTS["categories"] += 1
        if not step(f"category {category['name']!r}",
                    lambda i=index: window.open_category(i)):
            continue
        app.processEvents()
        for sub in category["subs"]:
            COUNTS["subcategories"] += 1
            for method in sub["methods"]:
                COUNTS["methods"] += 1
                mid = method.get("id", "?")
                if not step(f"method {mid}",
                            lambda m=method: window.open_method(m)):
                    continue
                # open_method now goes straight to the page that runs the
                # method, so the record is reached directly to be sure both
                # paths still draw.
                window.workspace.show_method(
                    method, [category["name"], sub["name"]])
                for tab in range(len(window.workspace.TABS)):
                    COUNTS["tabs"] += 1
                    step(f"method {mid} tab {window.workspace.TABS[tab]}",
                         lambda t=tab: window.workspace._switch(t))
                app.processEvents()
        step(f"back from {category['name']!r}", window.back_to_category)
    step("overview (return)", window.show_overview)
    return window


def sweep_shell(app):
    try:
        from biointel.shell import Shell, PAGE_INDEX
    except Exception as error:                 # noqa: BLE001
        FAILURES.append(("shell import", f"{type(error).__name__}: {error}",
                         traceback.format_exc()))
        return None
    shell = Shell()
    for name, index in sorted(PAGE_INDEX.items(), key=lambda kv: kv[1]):
        COUNTS["shell_pages"] += 1
        step(f"shell page {name!r}", lambda i=index: shell.go(i))
        app.processEvents()
    return shell


def main():
    app = QApplication(sys.argv)
    window = sweep_catalogue(app)
    shell = sweep_shell(app)
    print("=" * 72)
    for key, value in COUNTS.items():
        print(f"{key:>15}: {value}")
    print(f"{'failures':>15}: {len(FAILURES)}")
    print("=" * 72)
    seen = {}
    for what, message, _tb in FAILURES:
        seen.setdefault(message, []).append(what)
    for message, wheres in sorted(seen.items(), key=lambda kv: -len(kv[1])):
        print(f"\n[{len(wheres)}x] {message}")
        for where in wheres[:6]:
            print(f"    - {where}")
        if len(wheres) > 6:
            print(f"    ... and {len(wheres) - 6} more")
    if FAILURES:
        print("\n--- first traceback ---")
        print(FAILURES[0][2])
    del window, shell
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
