#!/usr/bin/env python3
"""Fetch AgiBot's G2 files into assets/ at the commits in assets.lock.json.

    python scripts/fetch_assets.py                 # both sources
    python scripts/fetch_assets.py --source g2_usd # only the USD route's files
    python scripts/fetch_assets.py --verify-only   # check what is on disk, download nothing

Every file is checked against the sha256 in the lock before it is put in place.
The files are AgiBot's, under CC BY-NC-SA 4.0 (USD) and MPL-2.0 (URDF): see NOTICE.md.
"""

import argparse
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from g2sim import assets  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dest", default=str(assets.LOCK_PATH.parent / "assets"))
    parser.add_argument("--source", action="append", help="lock source name; repeat for several (default: all)")
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    lock = assets.load_lock()
    if not args.verify_only:
        for dest, what in assets.fetch(lock, args.dest, sources=args.source):
            print(f"{what:10} {dest}")
        print(f"{'wrote':10} {assets.install_wrapper(args.dest).name} (this repository's layer)")
    problems = assets.verify(lock, args.dest, sources=args.source)
    for dest, problem in problems:
        print(f"MISMATCH   {dest}: {problem}", file=sys.stderr)
    if not problems:
        print(f"ok: every file in {args.dest} matches assets.lock.json")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
