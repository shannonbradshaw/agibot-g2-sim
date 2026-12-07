#!/usr/bin/env python3
"""Write g2sim/data/g2_crsb_omnipicker.model.json from the fetched USD (needs usd-core)."""

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from g2sim import model  # noqa: E402

assets = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "assets"
listing = model.read_usd(assets / "G2_crsB_omnipicker" / "robot.usda", assets)
model.MODEL_PATH.parent.mkdir(exist_ok=True)
model.MODEL_PATH.write_text(json.dumps(listing, indent=1) + "\n")
print(f"wrote {model.MODEL_PATH}: {len(listing['links'])} links, {len(listing['joints'])} joints, {len(listing['cameras'])} cameras")
