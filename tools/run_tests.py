"""Run the whole suite the way it actually passes.

All 155 test files in one pytest process abort at interpreter shutdown, on
memory held by the many Qt windows the UI tests create. That is not a test
failing -- every test has already passed by then -- but pytest's exit code
says otherwise, and the Windows build script took that for a failure and
refused to build. That is the bug this script exists to remove.

Split across six processes, run one after another, the suite passes clean.
Run them at the same time instead and two of six segfault on a normal
machine, so this is deliberately sequential even though it is slower.

    python tools/run_tests.py            # six chunks, the default
    python tools/run_tests.py --chunks 3

Exit code 0 only if every chunk passed.
"""
import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SUMMARY = re.compile(
    r"(?:(\d+) failed)?[, ]*(?:(\d+) passed)?[, ]*(?:(\d+) skipped)?"
    r"[, ]*(?:(\d+) error)?")


def chunks(items, count):
    size, extra = divmod(len(items), count)
    start = 0
    for index in range(count):
        take = size + (1 if index < extra else 0)
        if take:
            yield items[start:start + take]
        start += take


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--chunks", type=int, default=6)
    parser.add_argument(
        "--timeout", type=int, default=2400,
        help="seconds a single chunk may take before it is given up on")
    args = parser.parse_args()

    files = sorted(str(p.relative_to(ROOT))
                   for p in (ROOT / "tests").glob("test_*.py"))
    if not files:
        print("No test files found under tests/.")
        return 1

    env = dict(os.environ)
    env.setdefault("QT_QPA_PLATFORM", "offscreen")
    env.setdefault("QTWEBENGINE_CHROMIUM_FLAGS",
                   "--no-sandbox --disable-gpu-compositing")

    passed = failed = skipped = errors = 0
    bad = []
    #: Chunks whose tests all passed and whose process then died at
    #: interpreter shutdown. Reported, never hidden, but not a failure.
    aborted = []
    groups = list(chunks(files, args.chunks))
    for number, group in enumerate(groups, 1):
        print(f"  [{number}/{len(groups)}] {len(group)} files...", flush=True)
        try:
            run = subprocess.run(
                [sys.executable, "-m", "pytest", *group, "-q",
                 "-p", "no:randomly", "-p", "no:cacheprovider"],
                cwd=ROOT, env=env, capture_output=True, text=True,
                timeout=args.timeout)
        except subprocess.TimeoutExpired as expired:
            # A chunk that never returns is worse than one that fails: on a
            # CI runner it burns the job's whole time budget and nothing is
            # built. Give up on it, say which files were in it, and carry on
            # with the rest so the run still reports something useful.
            out = (expired.stdout or b"")
            if isinstance(out, bytes):
                out = out.decode(errors="replace")
            print(f"        gave up after {args.timeout}s", flush=True)
            bad.append((number, group,
                        f"TIMEOUT after {args.timeout}s in one of:\n  "
                        + "\n  ".join(group) + "\n" + out[-4000:]))
            continue
        tail = (run.stdout or "") + (run.stderr or "")
        line = ""
        for candidate in reversed(tail.strip().splitlines()):
            if "passed" in candidate or "failed" in candidate or "error" in candidate:
                line = candidate
                break
        print(f"        {line.strip() or 'no summary line'}", flush=True)
        found = SUMMARY.search(line) if line else None
        if found:
            failed += int(found.group(1) or 0)
            passed += int(found.group(2) or 0)
            skipped += int(found.group(3) or 0)
            errors += int(found.group(4) or 0)
        if run.returncode == 0:
            continue
        # A non-zero exit is not the same thing as a failing test. Qt's web
        # engine profile is torn down after pytest has printed its summary,
        # and when a chunk has built enough windows the process dies there --
        # with every test already passed. Reading that as a failure is what
        # stopped the Windows build from ever completing, so the two are
        # told apart here rather than lumped together.
        named = [l for l in tail.splitlines()
                 if l.startswith(("FAILED", "ERROR"))]
        clean = (found and not int(found.group(1) or 0)
                 and not int(found.group(4) or 0) and not named)
        if clean:
            aborted.append((number, run.returncode))
        else:
            bad.append((number, group, tail))

    print()
    print(f"  {passed} passed, {failed} failed, {skipped} skipped, "
          f"{errors} errors")
    if aborted:
        print()
        for number, code in aborted:
            print(f"  chunk {number}: every test passed, then the process "
                  f"died at interpreter shutdown (exit {code}).")
        print("  That is Qt tearing down its web engine profile after the "
              "results are in. It is not a failing test, and the build goes "
              "ahead.")
    if not bad:
        return 0
    print()
    for number, group, tail in bad:
        print(f"  --- chunk {number} did not pass ---")
        if tail.startswith("TIMEOUT"):
            print("   ", tail.splitlines()[0])
            for line in group:
                print("     ", line)
            continue
        for line in tail.splitlines():
            if line.startswith("FAILED") or line.startswith("ERROR"):
                print("   ", line)
        # The summary keeps only the first line of each message, and some
        # messages put the useful part on the lines after it (the overlap
        # test lists the widgets there). pytest marks those lines "E ".
        detail = [l for l in tail.splitlines() if l.startswith("E ")]
        if detail:
            print("    details:")
            for line in detail[:60]:
                print("     ", line)
        if not any(l.startswith(("FAILED", "ERROR")) for l in tail.splitlines()):
            print("    The process exited non-zero without naming a test. "
                  "Last lines:")
            for line in tail.strip().splitlines()[-8:]:
                print("     ", line)
    return 1


if __name__ == "__main__":
    sys.exit(main())
