"""Install the optional packages one at a time, and do not stop on failure.

The point is that a build must not fail because a feature the user may never
open could not be installed. Several of these have no Windows wheel.

Each is installed on its own, so one failure does not take the rest with it,
which is what happens when they are all handed to pip in one command. What
did not install is printed at the end and written to the log, so the gap is
visible rather than discovered later by a page that will not open.

    python tools/install_optional.py [requirements-optional.txt]

Always exits 0: nothing here is fatal.
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def wanted(path: Path) -> list[str]:
    names = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.split("#")[0].strip()
        if line:
            names.append(line)
    return names


def main() -> int:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "requirements-optional.txt"
    if not path.exists():
        print(f"  {path} is not there; no optional packages to install.")
        return 0
    names = wanted(path)
    print(f"  {len(names)} optional packages to try.")
    failed = []
    for name in names:
        run = subprocess.run(
            [sys.executable, "-m", "pip", "install", name, "--quiet"],
            capture_output=True, text=True)
        if run.returncode == 0:
            print(f"    ok        {name}")
        else:
            failed.append(name)
            reason = (run.stderr or run.stdout or "").strip().splitlines()
            why = reason[-1][:100] if reason else "no message"
            print(f"    skipped   {name}  ({why})")
    print()
    if failed:
        print(f"  {len(failed)} optional package(s) did not install: "
              f"{', '.join(failed)}")
        print("  The application still builds and runs. Each page that needs "
              "one of these says so when you open it.")
    else:
        print("  All optional packages installed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
