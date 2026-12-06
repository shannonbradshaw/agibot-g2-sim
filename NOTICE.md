# Licenses and attribution

This repository holds three kinds of material under three licenses.

| Material | License | Where |
| --- | --- | --- |
| Code, tests, the fragment and docs written for this repository | MIT ([LICENSE](LICENSE)) | everything not listed below |
| AgiBot G2 robot files (USD geometry, physics and sensors), anything fetched from them, and anything derived from them (extracted meshes, converted files, the joint and link listing in `g2sim/data/`) | Creative Commons Attribution-NonCommercial-ShareAlike 4.0 International ([LICENSES/CC-BY-NC-SA-4.0.txt](LICENSES/CC-BY-NC-SA-4.0.txt)) | fetched into `assets/` by `scripts/fetch_assets.py`, never committed; `g2sim/data/` |
| AgiBot Genie Sim files (the G2 URDF) | Mozilla Public License 2.0 ([LICENSES/MPL-2.0.txt](LICENSES/MPL-2.0.txt)) | fetched into `assets/genie_sim/`, never committed |

## AgiBot G2 robot files (CC BY-NC-SA 4.0)

- Author: AgiBot (the `agibot-world` organization on Hugging Face).
- Source: the `GenieSimAssets` dataset, <https://huggingface.co/datasets/agibot-world/GenieSimAssets>, folder `robot/G2_crsB_omnipicker`, at commit `34e5a838eaf4a1fa69d947c395bc8f44bc0cda56`.
- License: <https://creativecommons.org/licenses/by-nc-sa/4.0/>.
- Changes: this repository uses the files unchanged. `g2sim/data/g2_base_root.usda` is a separate layer written for this repository (MIT). It references AgiBot's `robot.usda` and contains none of it. `g2sim/data/g2_crsb_omnipicker.model.json` is a listing of joint, link and camera names and poses that a script reads out of those files.

What the license requires of anyone who uses these files or anything made from them:

- Give credit to AgiBot, link the license, and say what you changed.
- No commercial use. Do not sell them or use them in a paid product or service.
- Share anything you make from them under the same license.

## AgiBot Genie Sim URDF (MPL-2.0)

- Author: AgiBot.
- Source: <https://github.com/AgibotTech/genie_sim>, file `source/data_collection/config/robot_cfg/G2/G2_crsB_omnipicker.urdf`, at commit `4b0790ead644863c380e7b9e2c1ea25b2a57087e`. The repository's `LICENSE` file at that commit places `source/data_collection` under the Mozilla Public License 2.0.
- This repository fetches the file unchanged and does not commit it.
