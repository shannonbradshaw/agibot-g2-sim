# agibot-g2-sim

An AgiBot G2 (a wheeled humanoid with two 7-joint arms) for Viam's Isaac Sim module, `viam-labs:isaac-sim`. You add one fragment to a machine and get the G2 as ordinary Viam components: arms, grippers, a base, cameras, a lidar and an IMU. Code written against them uses the same Viam APIs it would use on a real robot.

Two licenses apply here, whatever one-word label a site shows for this repository. The code is MIT. AgiBot's robot files, and everything in this repository made from them (the fragment, the robot listing, the USD layer, the camera images), are CC BY-NC-SA 4.0: non-commercial use only. Read [NOTICE.md](NOTICE.md) before you use this.

## What is in here

| Path | What it is |
| --- | --- |
| [fragment/agibot-g2-isaac.json](fragment/agibot-g2-isaac.json) | The fragment: one Isaac world, 12 components on one simulated robot, and one overview camera |
| [g2sim/fragment.py](g2sim/fragment.py) | Builds the fragment from a listing of AgiBot's USD file |
| [g2sim/data/g2_crsb_omnipicker.model.json](g2sim/data/g2_crsb_omnipicker.model.json) | The listing: every joint, link and camera in the USD |
| [g2sim/data/g2_base_root.usda](g2sim/data/g2_base_root.usda) | A layer over AgiBot's `robot.usda` that makes `base_link` the articulation root |
| [assets.lock.json](assets.lock.json), [scripts/fetch_assets.py](scripts/fetch_assets.py) | Fetch AgiBot's files at pinned commits and check each sha256 |
| [module/](module/), [meta.json](meta.json) | The registry module `shannon:agibot-g2-sim`. It carries the robot files to the machine and serves no models |
| [tests/offline/](tests/offline/) | Checks that need no GPU and no network |
| [tests/live/](tests/live/) | Checks against a running machine |
| [fragment/agibot-g2-isaac-linkbase.json](fragment/agibot-g2-isaac-linkbase.json) | The same robot on a private build of the module that fixes the torso's kinematics; see [docs/linkbase-build.md](docs/linkbase-build.md) |
| [docs/asset-delivery.md](docs/asset-delivery.md) | How the robot files reach a machine |
| [docs/live-run.md](docs/live-run.md) | The live run on Isaac Sim 5.0.0: results, boot times, what it changed |
| [evidence/live/](evidence/live/) | Test output, logs, measurements and camera images from the live runs, one folder per run |
| [scripts/live_evidence.py](scripts/live_evidence.py), [g2sim/live.py](g2sim/live.py) | Record measurements from a live machine; describe what a machine is running |

The robot is the `G2_crsB_omnipicker` variant from AgiBot's `GenieSimAssets` dataset. AgiBot's files are used unchanged. This repository does not contain AgiBot's files. `scripts/fetch_assets.py` downloads them.

## Components

All of them are models of `viam-labs:isaac-sim`, pinned to version `0.0.7-rc4`. Joint names are AgiBot's.

| Component | API | What it drives or reads |
| --- | --- | --- |
| `world` | generic | The Isaac Sim world. Reset, pause and play are DoCommands on it |
| `torso` | arm | 5 joints, `idx01_body_joint1` to `idx05_body_joint5`. This component loads the robot file |
| `head` | arm | 3 joints, `idx11_head_joint1` to `idx13_head_joint3` |
| `left-arm` | arm | 7 joints, `idx21_arm_l_joint1` to `idx27_arm_l_joint7` |
| `right-arm` | arm | 7 joints, `idx61_arm_r_joint1` to `idx67_arm_r_joint7` |
| `left-gripper` | gripper | OmniPicker, one driven joint, `idx41_gripper_l_outer_joint1` |
| `right-gripper` | gripper | OmniPicker, one driven joint, `idx81_gripper_r_outer_joint1` |
| `base` | base | Four swerve modules: steer joints `idx1x1`, wheel joints `idx1x2` |
| `head-cam` | camera | Color and depth, 640x400, at the pose and lens of AgiBot's `Head_Front_Camera` |
| `left-wrist-cam` | camera | Color, 640x480, at the pose and lens of AgiBot's `Left_Camera` |
| `right-wrist-cam` | camera | Color, 640x480, at the pose and lens of AgiBot's `Right_Camera` |
| `lidar` | camera (point clouds) | A stand-in: the module's `ouster_os1_32` preset, 450 mm ahead of the chassis centre, outside the chassis shell |
| `imu` | movement sensor | A stand-in: readings from `chassis_link` |
| `overview-cam` | camera | Color, 1280x720. Not on the robot: it stands in the world in front of the robot and to its right, aimed at it, so a person can watch the whole robot from the machine's Control tab. In the frame system it has a position and no rotation: the simulator aims it with `target`, and the module refuses a frame orientation together with `target`. Do not transform its image through the frame system |

AgiBot counts 26 degrees of freedom on the G2: 14 in the arms, 3 in the neck, 5 in the waist and legs, and 4 in the chassis (one per wheel module). The USD drives 32 joints: the 22 limb joints, a steer joint and a roll joint in each of the 4 wheel modules, and one joint in each gripper. The fragment gives each of the 32 to exactly one component.

What the fragment does not model:

- The three fisheye cameras and the head stereo pair. The module's cameras are pinhole only.
- The real lidars and IMU. AgiBot's USD has no lidar or IMU, so their position here is a placeholder.
- Ultrasonic sensors and joint torque sensing.
- A start pose. The robot starts at the USD's zero pose, with both arms straight out to the sides.
- A lidar that returns points on every read. In the fragment's empty world, 3 of 6 scans came back empty right after a reset, and 1 of 6 with two boxes in view. The cause is not known. Code that reads `lidar` should read again when a scan is empty; see [docs/live-run.md](docs/live-run.md).
- A base frame that follows the robot. Viam's frame system keeps `base` where the robot spawned; read the IMU for where the robot is.

## Add the fragment to a machine

You need a machine that can run `viam-labs:isaac-sim`: Linux x86_64 with an NVIDIA GPU, or a hosted simulation sandbox in the Viam app.

1. The module `shannon:agibot-g2-sim` and the fragment `agibot-g2-isaac` are private to one organization for now. The machine must be in that organization.
2. Add the fragment `agibot-g2-isaac` to the machine, or paste the `modules` and `components` of [fragment/agibot-g2-isaac.json](fragment/agibot-g2-isaac.json) into the machine's JSON config.
3. Save the config. `viam-server` downloads both modules. The first start of `viam-labs:isaac-sim` installs Isaac Sim, which is more than 10 GB.
4. Wait for the `world` component. On the first start it can fail once with "Timeout while adding resource" after 5 minutes while Isaac is still starting; `viam-server` builds it again by itself.
5. Drive the robot through the Viam SDKs or the app.

Measured boot times and what the first live run found are in [docs/live-run.md](docs/live-run.md). How the robot files get onto the machine is in [docs/asset-delivery.md](docs/asset-delivery.md).

One limit of `viam-labs:isaac-sim` 0.0.7-rc4: the `torso` arm reports its end position against the place the robot started, not against the moving base, and serves no kinematics. The other arms are not affected. A fix is proposed upstream and not released. The fragment `agibot-g2-isaac-linkbase` runs a private build that has it; see [docs/linkbase-build.md](docs/linkbase-build.md).

To run against robot files that are already on the machine, build a variant of the fragment that points at them:

```sh
python scripts/fetch_assets.py --dest /opt/g2/assets
python scripts/build_fragment.py --asset-root /opt/g2/assets --out my-config.json
```

Then remove the `shannon:agibot-g2-sim` entry from `modules` in `my-config.json`. The fetch script also writes `g2_base_root.usda` into that folder; the config points at it.

## Run the tests

Offline tests need Python 3.11 or later and `pytest`. They need no network, GPU or Viam account.

```sh
pip install pytest pytest-asyncio
make test
```

One more check compares the committed listing with AgiBot's real files. It runs when the files are present and `usd-core` is installed:

```sh
pip install usd-core
make fetch
make test
```

Live tests run against a machine that has the fragment and is online. Give them the machine's address and an API key for it:

```sh
pip install viam-sdk pillow
export G2_MACHINE_ADDRESS=<machine address>
export G2_API_KEY_ID=<key id>
export G2_API_KEY=<key>
python -m pytest tests/live -v
```

Without those variables the live tests are skipped. They reset the world and check the robot stands where it was placed, move every limb, open and close both grippers, drive the base about half a metre and turn it, and read every camera and sensor. The report header names the machine and, with `G2_PART_ID` set, its module versions and fragment id. Images go to `evidence/live/<run id>/`; set `G2_RUN_ID` to name the run.

`python scripts/live_evidence.py setup pose lidar imu link-base` records the measurements that [docs/live-run.md](docs/live-run.md) reports, one file each, in the same folder.

## Rebuild the generated files

```sh
make fetch                       # AgiBot's files into assets/
python scripts/build_model.py    # the listing, from the USD (needs usd-core)
make fragment                    # the fragment, from the listing
make module.tar.gz               # the registry module archive (needs Go)
```

## Licenses

Two licenses apply to what is committed here. [NOTICE.md](NOTICE.md) has the full table and the credit to AgiBot.

- MIT ([LICENSE](LICENSE)): the code, tests and build files written for this repository. They use AgiBot's joint and link names, which come from AgiBot's files; MIT gives no rights to those files.
- CC BY-NC-SA 4.0 ([LICENSES/CC-BY-NC-SA-4.0.txt](LICENSES/CC-BY-NC-SA-4.0.txt)): everything made from AgiBot's robot files or showing them. That is the listing and the wrapper layer in `g2sim/data/`, the fragment in `fragment/`, the camera images and run output in `evidence/live/`, and the module archive. Credit AgiBot, do not use them commercially, and share anything you make from them under the same license.

AgiBot's own files are fetched, not committed: the USD under CC BY-NC-SA 4.0 and the Genie Sim URDF under MPL-2.0.
