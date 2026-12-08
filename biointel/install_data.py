"""Fetch a profile's source files from the command line.

This exists so the Windows installer can download the data as part of
installing, rather than leaving the user to find a button afterwards. It
prints one line per step, which the installer shows in its details pane.

    python -m biointel.install_data --profile research --folder D:\\BIO_Data

Run again after an interrupted attempt and it carries on: a file already
there with the right size is skipped, and a half-finished one resumes.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

from . import core_data_catalogue as catalogue
from . import core_data_download as download

CONFIG_NAME = "data_location.json"


def config_path() -> str:
    """Where the chosen folder is recorded, so the application finds it."""
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    folder = os.path.join(base, "BIOINTELLIGENCE")
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, CONFIG_NAME)


def remember(folder: str, profile: str, edition: str = "") -> str:
    path = config_path()
    try:
        with open(path, encoding="utf-8") as handle:
            saved = json.load(handle)
    except (OSError, ValueError):
        saved = {}
    saved.update({"folder": os.path.abspath(folder), "profile": profile,
                  "recorded_at": time.strftime("%Y-%m-%d %H:%M:%S")})
    if edition:
        saved["edition"] = edition
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(saved, handle, indent=2)
    return path


def remembered() -> dict:
    try:
        with open(config_path(), encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return {}


def _human(count) -> str:
    try:
        count = float(count)
    except (TypeError, ValueError):
        return "unknown size"
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if count < 1024 or unit == "TB":
            return f"{count:,.1f} {unit}"
        count /= 1024.0
    return f"{count:,.1f} TB"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="biointel.install_data",
        description="Download the source files for a profile.")
    parser.add_argument("--profile", default="essential",
                        choices=sorted(catalogue.PROFILES),
                        help="which set of sources to fetch")
    parser.add_argument("--folder", required=True,
                        help="where to put them, e.g. D:\\BIOINTELLIGENCE_Data")
    parser.add_argument("--replace", action="store_true",
                        help="re-download a file that is already there")
    parser.add_argument("--edition", default="",
                        help="recorded alongside the folder, for the application")
    parser.add_argument("--plan-only", action="store_true",
                        help="report what would be fetched and stop")
    parser.add_argument("--allow-partial", action="store_true",
                        help="keep going when a single source fails")
    args = parser.parse_args(argv)

    folder = os.path.abspath(os.path.expanduser(args.folder))
    print(f"Profile: {args.profile}")
    print(f"Folder:  {folder}")

    summary = catalogue.profile_summary(args.profile)
    print(f"{summary.get('label', args.profile)}: "
          f"{summary.get('downloads', '?')} file(s) to keep on this disk, "
          f"about {summary.get('size_total_gb', '?')} GB "
          f"({summary.get('size_verified_gb', 0)} GB of that measured, the "
          "rest estimated). "
          f"{summary.get('fetched_on_demand', 0)} more are fetched when "
          f"first used and {summary.get('live_only', 0)} are read from the "
          "internet each time.")

    try:
        plan = catalogue.plan(args.profile, folder, replace=args.replace)
    except Exception as problem:
        print(f"Could not plan the download: {problem}")
        return 2
    for warning in plan.get("warnings") or []:
        print(f"  note: {warning}")
    to_fetch = plan.get("to_download") or []
    print(f"{plan.get('download_count', len(to_fetch))} file(s) to fetch "
          f"(about {plan.get('estimated_download_gb', '?')} GB); "
          f"{plan.get('skip_count', 0)} already there.")
    disk = plan.get("disk") or {}
    if disk.get("free_gb") is not None:
        print(f"Disk: {disk['free_gb']:,.1f} GB free, "
              f"{plan.get('free_after_gb', '?')} GB left afterwards.")
    if not disk.get("measured_at_is_the_folder", True):
        print(f"  note: the folder does not exist yet, so free space was "
              f"measured at {disk.get('measured_at')}.")
    if args.plan_only:
        return 0
    if not to_fetch:
        remember(folder, args.profile, args.edition)
        print("Nothing to download. The folder is recorded; "
              "the application will use it.")
        return 0
    if not plan.get("fits", True):
        print("Not enough free space on that disk for this profile.")
        print("Choose a different disk, or a smaller profile, and run again.")
        return 3

    state = {"name": "", "last": 0.0}

    def progress(name, done, total, index, count):
        now = time.time()
        changed = name != state["name"]
        if changed:
            state["name"] = name
            print(f"[{index}/{count}] {name}")
        if changed or now - state["last"] > 2.0:
            state["last"] = now
            if total:
                print(f"    {_human(done)} of {_human(total)} "
                      f"({100.0 * done / total:.0f}%)")
            else:
                print(f"    {_human(done)}")

    started = time.time()
    try:
        outcome = download.install(args.profile, folder,
                                   replace=args.replace, progress=progress)
    except Exception as problem:
        print(f"The download failed: {problem}")
        print("Run the installer again, or use Research Hub -> Data packs "
              "inside the application. A partly fetched file resumes.")
        return 4

    done = outcome.get("fetched") or []
    failed = outcome.get("failed") or []
    skipped = outcome.get("skipped") or []
    print(f"\nFetched {len(done)}, skipped {len(skipped)}, "
          f"failed {len(failed)} in {time.time() - started:,.0f} s.")
    for item in failed:
        print(f"  failed: {item.get('name', '?')}: {item.get('error', '')}")
    remember(folder, args.profile, args.edition)
    if failed and not args.allow_partial:
        print("Some sources did not arrive. The application works without "
              "them; the pages that need them will say so. Retry from "
              "Research Hub -> Data packs.")
        return 5
    return 0


if __name__ == "__main__":
    sys.exit(main())
