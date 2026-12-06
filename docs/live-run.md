# Live run on Isaac Sim 5.0.0, 2026-12-06

Where: a Google Cloud VM, g2-standard-8 with one NVIDIA L4 (driver 580.173.02), Ubuntu 24.04, `viam-server` 1.18.0. One Viam machine, `g2-sim-1`.

## Result

AgiBot's `G2_crsB_omnipicker` USD (GenieSimAssets `34e5a838`) loads in Isaac Sim 5.0.0 through `viam-labs:isaac-sim` and simulates. The 16 live tests pass, on two setups:

| Setup | Output |
| --- | --- |
| The fragment exactly as committed: `viam-labs:isaac-sim` 0.0.7-rc4 and `shannon:agibot-g2-sim` 0.1.0 from the registry | [pytest-registry-fragment.txt](../evidence/live/pytest-registry-fragment.txt) |
| The module built from the fork branch with the `link_base` fix, files at a path on the VM | [pytest-fork-local-module.txt](../evidence/live/pytest-fork-local-module.txt) |

One image from each camera, taken by the live tests: [head-cam.png](../evidence/live/head-cam.png), [left-wrist-cam.png](../evidence/live/left-wrist-cam.png), [right-wrist-cam.png](../evidence/live/right-wrist-cam.png).

## Boot time

- Warm (Isaac installed, shader cache present): the world was ready 16 to 18 s after `viam-server` asked for it, and all 13 components were built about 30 s after `viam-server` restarted. See [boot-warm-fork-local-module.txt](../evidence/live/boot-warm-fork-local-module.txt).
- Cold (the registry module's first start on that VM: download both modules, install Isaac Sim, compile shaders): 8 minutes from the `viam-server` restart to all 13 components built. The world's first build attempt ended after 5 minutes with "Timeout while adding resource". Isaac kept booting inside the module, and `viam-server`'s next attempt completed. An earlier install of the same Isaac Sim packages on this VM took about 2 minutes, so a machine with a slower network will take longer.

## What the run changed

The first load put the robot on its side, 1.3 m from where it was placed, and it tumbled. Two causes, both fixed in this repository without changing AgiBot's files:

1. **Root link.** `robot.usda` puts the articulation root on the `/genie` prim, not on a link. PhysX then chose a link at the shoulders as the root link. The module poses a robot by its root link, so it put that shoulder link at the spawn point. [g2_base_root.usda](../g2sim/data/g2_base_root.usda) is a layer that references `robot.usda` and moves the articulation root to `base_link`. After that change the chassis read (0.000, 0.000, 0.040) m at rest and after a world reset.
2. **Spawn height.** AgiBot's file lifts its root prim 40 mm so the wheels touch the ground. The module overwrites that with the configured position. The fragment now places the torso (the component that loads the file) at z = 40 mm.

Two more changes came from the same run:

3. **IMU link.** With `base_link` as the root link, the movement sensor failed on `base_link` with "Failed to get rigid body velocities from backend". The IMU now reads `chassis_link`, which a fixed joint holds on `base_link` with no offset.
4. **Lidar position.** At (300, 0, 150) mm on `base_link`, inside the chassis shell, the lidar returned 0 points. At (450, 0, 100) mm, with two 1 m boxes added to the world, it returned about 12,800 points per scan. In the fragment's empty world, where only the ground is in view, it passed the live test's threshold of 100 points; that count was not recorded. The first scan after a start or a reset is empty.

## The `link_base` gap in 0.0.7-rc4

In 0.0.7-rc4, the arm that loads a robot from a USD file reports its end pose against the spawn pose and serves no kinematics. Measured on this robot after driving 0.5 m and turning 90 degrees:

| Module | `torso` end position | `torso` kinematics |
| --- | --- | --- |
| 0.0.7-rc4 | (497, 216, 1033) mm, which moved with the base | error: "no kinematics file known for arm torso" |
| fork branch `76-usd-loader-link-base` | (101, 0, 1033) mm, the same before and after driving | served |

Output for the fork branch: [link-base-fork.txt](../evidence/live/link-base-fork.txt). The other arms (`head`, `left-arm`, `right-arm`) report against their own base link in both versions. The fix is on `shannonbradshaw/viam-isaac-sim`, branch `76-usd-loader-link-base`. It is not in any released version of the module.

## Confirmed by the run

- Gripper: 0.785 rad is open and 0 is closed on the driven joint of each OmniPicker; the mimic joint follows.
- Base: `move_straight` 500 mm moved the chassis 0.51 m along the robot's +x; `spin` 90 degrees turned it 92 degrees.
- Both arms reached their joint targets while the base drove.
- No physics or schema errors were logged while the USD loaded. The log shows "Warp CUDA error: Failed to get driver entry point 'cuDeviceGetUuid'" at each Isaac start; physics ran on the CPU (`device=cpu`).

## Not checked

- A hosted simulation sandbox in the Viam app. This run used a VM.
- Motion planning with the arms' derived kinematics.
- Grasping an object, wheel traction on slopes, or collision between the robot and props.
- Camera intrinsics beyond the field of view.
