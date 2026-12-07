#!/usr/bin/env python3
"""Write fragment/agibot-g2-isaac.json from the committed listing of the USD.

    python scripts/build_fragment.py                       # the committed fragment
    python scripts/build_fragment.py --asset-root /path --out /tmp/x.json   # a local variant
"""

import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from g2sim import fragment, model  # noqa: E402

parser = argparse.ArgumentParser()
parser.add_argument("--asset-root", default=fragment.DEFAULT_ASSET_ROOT)
parser.add_argument("--variant", choices=sorted(fragment.VARIANTS), help="with --out: which fragment to build")
parser.add_argument("--out", help="write one variant here (default: every variant into fragment/)")
args = parser.parse_args()
listing = model.load_model()
if args.out:
    targets = {args.variant or "agibot-g2-isaac": pathlib.Path(args.out)}
else:
    targets = {name: ROOT / "fragment" / f"{name}.json" for name in fragment.VARIANTS}
for name, path in targets.items():
    built = fragment.build(listing, asset_root=args.asset_root, isaac=fragment.VARIANTS[name])
    path.write_text(json.dumps(built, indent=2) + "\n")
    print(f"wrote {path}: {name}, {len(built['components'])} components")
