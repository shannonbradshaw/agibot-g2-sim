# Licenses and attribution

This repository holds three kinds of material under three licenses.

| Material | License | Where |
| --- | --- | --- |
| Code, tests and build files written for this repository | MIT ([LICENSE](LICENSE)) | `g2sim/*.py`, `scripts/`, `tests/`, `module/`, `Makefile`, `meta.json`, `pyproject.toml`, `.github/`, and the prose in `README.md` and `docs/`. These files name AgiBot's joints and links (for example `idx21_arm_l_joint1`) and quote a few values from AgiBot's files; those names and values come from the CC BY-NC-SA files below. MIT covers what was written here, the code and text, and gives no rights to AgiBot's robot files |
| AgiBot's G2 robot files, and everything made from them or showing them | Creative Commons Attribution-NonCommercial-ShareAlike 4.0 International ([LICENSES/CC-BY-NC-SA-4.0.txt](LICENSES/CC-BY-NC-SA-4.0.txt)) | `assets/` (fetched by `scripts/fetch_assets.py`, never committed), `g2sim/data/` (the listing and the wrapper layer), `fragment/` (the fragment), `evidence/live/` (camera images and other output of the simulated robot), and the module archive `make module.tar.gz` builds |
| AgiBot Genie Sim files (the G2 URDF) | Mozilla Public License 2.0 ([LICENSES/MPL-2.0.txt](LICENSES/MPL-2.0.txt)) | fetched into `assets/genie_sim/`, never committed |

If a file is not named in this table: a file that contains, shows or changes AgiBot's geometry, or that is a set of numbers read out of AgiBot's files, is under CC BY-NC-SA 4.0. Anything else is MIT.

GitHub's sidebar and `pyproject.toml` can show only a short license label. The table above is what applies.

## AgiBot G2 robot files (CC BY-NC-SA 4.0)

- Author: AgiBot (the `agibot-world` organization on Hugging Face).
- Source: the `GenieSimAssets` dataset, <https://huggingface.co/datasets/agibot-world/GenieSimAssets>, folder `robot/G2_crsB_omnipicker`, at commit `34e5a838eaf4a1fa69d947c395bc8f44bc0cda56`.
- License: <https://creativecommons.org/licenses/by-nc-sa/4.0/>.
- AgiBot's files are used unchanged and are not committed here.

Files in this repository that are adaptations of AgiBot's files, each under CC BY-NC-SA 4.0 with the credit above:

| File | What was done |
| --- | --- |
| `g2sim/data/g2_crsb_omnipicker.model.json` | A script (`scripts/build_model.py`) read joint, link and camera names, limits and poses out of AgiBot's USD |
| `g2sim/data/g2_base_root.usda` | A USD layer that references AgiBot's `robot.usda` and moves the articulation root from `/genie` to `base_link`. It only works on top of AgiBot's file |
| `fragment/agibot-g2-isaac.json`, `fragment/agibot-g2-isaac-linkbase.json` | Viam configs whose joint names, link names and frame poses were computed from the listing above (`scripts/build_fragment.py`). The two differ only in which build of the simulator module they name. Names and numbers may not be protected by copyright at all; this repository treats the files as adaptations so that there is one answer |
| `evidence/live/*/*.png` | Images rendered by Isaac Sim from the simulated robot's cameras, one folder per run. The wrist images show AgiBot's gripper meshes; the `overview-cam` images show the whole robot |
| `evidence/live/` text files | Test and log output from the simulated robot |

What the license requires of anyone who uses these files or anything made from them:

- Give credit to AgiBot, link the license, and say what you changed.
- No commercial use. Do not sell them or use them in a paid product or service.
- Share anything you make from them under the same license.

## AgiBot Genie Sim URDF (MPL-2.0)

- Author: AgiBot.
- Source: <https://github.com/AgibotTech/genie_sim>, file `source/data_collection/config/robot_cfg/G2/G2_crsB_omnipicker.urdf`, at commit `4b0790ead644863c380e7b9e2c1ea25b2a57087e`. The repository's `LICENSE` file at that commit places `source/data_collection` under the Mozilla Public License 2.0.
- This repository fetches the file unchanged and does not commit it.
