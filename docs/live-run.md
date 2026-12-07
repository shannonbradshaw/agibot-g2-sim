# Live runs on Isaac Sim 5.0.0, 2026-12-06

Where: a Google Cloud VM, g2-standard-8 with one NVIDIA L4 (driver 580.173.02), Ubuntu 24.04, `viam-server` 1.18.0. One Viam machine, `g2-sim-1`.

There were two sessions that day. The first (21:25Z to 21:57Z) found and fixed the problems below; its saved output is in [evidence/live/round3-2026-12-06/](../evidence/live/round3-2026-12-06/). The second (22:29Z to 22:39Z) repeated every measurement and saved one file per number, in folders named `r4-*`. Each number on this page links to the file it comes from. Where a number from the first session has no file, this page says so.

Identifiers were redacted from these files on 2026-12-07: the organization, location, machine, part and fragment ids, API key ids, and the machine's address are replaced by placeholders such as `<org-id>`, `<part-id>`, `<fragment-id>` and `<machine-address>`. Nothing else in the files was changed, and a test (`tests/offline/test_no_org_identifiers.py`) keeps them out. One consequence: a `g2 config sha256` line in a test header is the hash of the machine's real config, which the redacted `setup.json` no longer reproduces.

Every `r4-*` folder has a `boot.log` (taken on the VM from the `viam-server` journal: restart time, module packages on disk, build time of each component, errors) and a `setup.json` (the machine's saved config as the Viam app returned it, reduced to modules, versions and fragment id).

## Result

AgiBot's `G2_crsB_omnipicker` USD (GenieSimAssets `34e5a838`) loads in Isaac Sim 5.0.0 through `viam-labs:isaac-sim` and simulates. The 17 live tests pass on both setups:

| Setup | Test output | Its header says |
| --- | --- | --- |
| The machine holds only a reference to the fragment `agibot-g2-isaac` | [r4-registry-fragment/pytest.txt](../evidence/live/r4-registry-fragment/pytest.txt) | fragment `<fragment-id>`, `viam-labs:isaac-sim` 0.0.7-rc4, `shannon:agibot-g2-sim` 0.1.1 |
| The module built from the fork branch with the `link_base` fix, robot files at a path on the VM | [r4-fork-local-module/pytest.txt](../evidence/live/r4-fork-local-module/pytest.txt) | local module `/opt/g2/viam-isaac-sim/run.sh`; its commit, `3e6b7ea`, is in that folder's `boot.log` |

Camera images from those two runs: [head-cam.png](../evidence/live/r4-registry-fragment/head-cam.png), [left-wrist-cam.png](../evidence/live/r4-registry-fragment/left-wrist-cam.png), [right-wrist-cam.png](../evidence/live/r4-registry-fragment/right-wrist-cam.png), and the head camera's depth image in Viam's raw depth format, `head-cam.depth.dep`, in the same folder.

## Boot time

All times are read from `viam-server` log lines.

- Warm, the fragment from the registry: the world was built in 15.9 s, and all 13 components were built within 30 s of the `viam-server` restart ([r4-registry-fragment/boot.log](../evidence/live/r4-registry-fragment/boot.log)). That restart also downloaded `shannon:agibot-g2-sim` 0.1.1. Isaac Sim was already installed and its shader cache was present.
- Warm, the fork as a local module: the world was built in 15.5 to 20.5 s in ten restarts across the two sessions (`boot.log` in each `r4-*` folder; first session in the journal excerpt).
- Cold, the first start of `viam-labs:isaac-sim` 0.0.7-rc4 from the registry on that VM: `viam-server` started at 21:45:57Z and the last component was built at 21:54:05Z, 8 minutes 8 seconds later. The world's first build attempt ended at 21:51:04Z, after 5 minutes, with "Timeout while adding resource". Isaac kept starting inside the module and the next attempt took 2 minutes 37 seconds. Source: [viam-server-journal-excerpt.txt](../evidence/live/round3-2026-12-06/viam-server-journal-excerpt.txt). The same excerpt shows the same 5-minute timeout at 21:30:39Z, on the very first start of the fork module, followed by a 3-minute world build.

## What the first session changed

The first load put the robot in the wrong place. Two causes, both fixed in this repository without changing AgiBot's files:

1. **Root link.** `robot.usda` puts the articulation root on the `/genie` prim, not on a link, and PhysX then picks the root link itself. The module poses a robot by its root link, so it put the link PhysX picked at the spawn point, and that link was not `base_link`. [g2_base_root.usda](../g2sim/data/g2_base_root.usda) is a layer that references `robot.usda` and moves the articulation root to `base_link`, where AgiBot's own `configuration/robot_physics.usd` has it.
2. **Spawn height.** AgiBot's file lifts its root prim 40 mm so the wheels touch the ground. The module overwrites that with the configured position. The fragment now gives the torso (the component that loads the file) the position (0, 0, 0.04) m.

Measured in the second session:

- Without the two fixes ([r4-tumble-repro-robot-usda-direct/pose.json](../evidence/live/r4-tumble-repro-robot-usda-direct/pose.json)): 0.17 s after a world reset the chassis was at z = -0.94 m, under the floor. It was pushed out, rose to z = 0.20 m, and came to rest about 0.1 m from the spawn point, turned 26 degrees.
- With them ([r4-registry-fragment/pose.json](../evidence/live/r4-registry-fragment/pose.json)): after a reset the chassis read x = 0.0007 m, y = 0, z = 0.04 m, with roll, pitch and yaw 0, in all eight samples.

In the first session the wrong placement looked different: the chassis read roll 91 degrees and y = 1.34 m right after a reset, and the robot tumbled. Those numbers were read from a terminal and no file was saved.

Why the two sessions differ is open. Both readings fit one root link, `arm_base_link`, which sits at (0.102, 0, 1.3415) m in the robot's root, turned 90 degrees about x. The module passes an orientation to the simulator only when the config gives one (`sim_manager.py` at fork commit `3e6b7ea`, lines 3139 to 3148). Put `arm_base_link` at the spawn point and keep its orientation, and the chassis lands at (-0.102, 0, -1.34) m: the second session read x = -0.106 m and z = -0.94 m at 0.17 s, rising. Force the identity orientation as well, and the chassis lands at (-0.102, 1.342, 0) m rolled 90 degrees: the first session's reading. The first session's fragment (commit `18f19b0`) framed the torso in the world with an identity orientation; the second session's repro config framed it under `base`, so no orientation was passed. That fits, but no run read which link PhysX had chosen, and the first session's config was not saved with its readings. What the files do show: without the wrapper layer the root link is not `base_link`, and the robot does not start where it is placed.

Two more changes came from the first session:

3. **IMU link.** With `base_link` as the root link, the movement sensor failed on `base_link` with "Failed to get rigid body velocities from backend" (the error line is in the journal excerpt, at 21:40:56Z). The IMU now reads `chassis_link`, which a fixed joint holds on `base_link` with no offset.
4. **Lidar position.** The lidar stand-in was first placed at (300, 0, 150) mm on `base_link`, inside the chassis shell. There a scan holds about 100 points ([r4-lidar-inside-chassis-shell/lidar.json](../evidence/live/r4-lidar-inside-chassis-shell/lidar.json)). At (450, 0, 100) mm a scan holds about 12,800 points with two 1 m boxes in the world ([r4-lidar-with-two-boxes/lidar.json](../evidence/live/r4-lidar-with-two-boxes/lidar.json)) and about 9,060 in the fragment's empty world, where only the ground is in view ([r4-registry-fragment/lidar.json](../evidence/live/r4-registry-fragment/lidar.json)). Known issue: some scans come back empty, 1 of 6 with the boxes and 3 of 6 in the empty world right after a reset. The cause is not known. The live test reads again until it gets points; code written against `lidar` needs to do the same. An earlier version of this page said the lidar inside the shell returned 0 points; that reading was taken while the robot was still misplaced, and it did not repeat.

## The frame tree

`base` is framed in the world at (0, 0, 40) mm, which is `base_link` where the robot spawns. `torso` hangs off `base` with no offset, because the torso's first joint hangs off `base_link`. The head and arms hang off `torso`, the grippers and wrist cameras off their arm, and the lidar and IMU off `base`. Every frame reaches the world through `base`, so the frames stay related to each other when the base drives.

The module takes a spawn position from a frame only when the frame's parent is the world. `torso` is not framed in the world, so the fragment gives the spawn position in the torso's `position` attribute. The module logs a warning about a frame whose parent is not the world; the first session showed it for `head` and the arms. It is expected.

Viam's frame system does not move the `base` frame when the base drives. To place the robot in the world, read the IMU (`sim_position_m`, `yaw_deg`).

## The `link_base` gap in 0.0.7-rc4

In 0.0.7-rc4, the arm that loads a robot from a USD file reports its end position against the spawn point and serves no kinematics. Measured on this robot before and after driving 0.5 m and turning 90 degrees:

| Module | `torso` end position before | after | `torso` kinematics |
| --- | --- | --- | --- |
| 0.0.7-rc4 (commit `2afbf53`), [r4-registry-fragment/link-base.json](../evidence/live/r4-registry-fragment/link-base.json) | (101, 0, 1033) mm | (509, 98, 1033) mm | error: "no kinematics file known for arm torso" |
| fork branch `76-usd-loader-link-base` (commit `3e6b7ea`), [r4-fork-module-with-registry-assets/link-base.json](../evidence/live/r4-fork-module-with-registry-assets/link-base.json) | (101, 0, 1033) mm | (101, 0, 1033) mm | served, 2,408 bytes |

`head`, `left-arm` and `right-arm` report against their own base link and serve kinematics in both. The fork branch is upstream `main` at `1643680`, which is one commit past the 0.0.7-rc4 tag, plus the fix; so the two rows also differ by that one upstream commit, which does not touch arm code. The fix is not in any released version of the module.

## Other readings

- IMU at rest: linear acceleration (0.014, -0.005, 9.812) m/s² ([r4-registry-fragment/imu.json](../evidence/live/r4-registry-fragment/imu.json)).
- Gripper: 0.785 rad is open and 0 is closed on the driven joint of each OmniPicker (the two gripper tests in `pytest.txt`).
- Base: `move_straight` 500 mm and `spin` 90 degrees left the chassis at x = 0.512 m, yaw = 91.8 degrees (`link-base.json`, "after").
- Both arms reached their joint targets while the base drove (the last test in `pytest.txt`).
- Physics ran on the CPU (`physics: device=cpu` in each `boot.log`). Each Isaac start logs "Warp CUDA error: Failed to get driver entry point 'cuDeviceGetUuid'".
- The robot files were read from the asset module's package folder, `/root/.viam/packages/data/module/<org id>-agibot-g2-sim-0_1_1-linux-amd64/assets/g2_base_root.usda` (the "module packages on disk" part of [r4-registry-fragment/boot.log](../evidence/live/r4-registry-fragment/boot.log), which also shows the archive's `COMMIT` file).
- The upload of 0.1.1 and what exists in the organization: [upload.txt](../evidence/live/r4-registry-upload/upload.txt), [org-state.txt](../evidence/live/r4-registry-upload/org-state.txt).

## Hosted sandbox, 2026-12-07

The Viam app refused to save the fragment on a machine at first ("components: Invalid input"): its config form wants quaternion keys `x`, `y`, `z`, `w` in lowercase, and the fragment had them in uppercase. `viam-server` had accepted the uppercase keys in every run above. After the fragment was regenerated with lowercase keys (commit `2bf9d6a`), the app saved it on the machine `g2-sandbox` at about 15:36Z on 2026-12-07, with 16 resources including `overview-cam`, and a hosted sandbox was started for that machine. Source: the program manager's comment of 2026-12-07T15:33:59Z on the project's issue, shannonbradshaw/program-ops#76 (a private repository). No file here shows the save itself.

`tests/offline/test_fragment.py` checks each frame against the app's form as it was read on 2026-12-07. The form is written out by hand in the test, so a later change in the app will not fail it.

## Not checked

- A hosted simulation sandbox in the Viam app. These runs used a VM.
- Motion planning with the arms' derived kinematics.
- Grasping an object, wheel traction on slopes, or collision between the robot and props.
- Camera intrinsics beyond the field of view. The depth image was saved, not inspected.
- Why some lidar scans are empty.
- Which limit produces the 5-minute "Timeout while adding resource". The VM had `VIAM_RESOURCE_CONFIGURATION_TIMEOUT=20m` set.
