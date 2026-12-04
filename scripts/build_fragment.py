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
parser.add_argument("--out", default=str(ROOT / "fragment" / "agibot-g2-isaac.json"))
args = parser.parse_args()
built = fragment.build(model.load_model(), asset_root=args.asset_root)
pathlib.Path(args.out).write_text(json.dumps(built, indent=2) + "\n")
print(f"wrote {args.out}: {len(built['components'])} components")
