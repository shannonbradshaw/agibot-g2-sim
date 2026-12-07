# A second fragment on a build of the module with the `link_base` fix

`viam-labs:isaac-sim` 0.0.7-rc4 serves no kinematics for the `torso` arm and reports its end position against the place the robot started (see [live-run.md](live-run.md)). On the sandbox machine `viam-server` logged "Error getting kinematics for resource" 38 times in one minute, and the frame system left `torso` out.

The fix is proposed upstream as [viam-modules/viam-isaac-sim#70](https://github.com/viam-modules/viam-isaac-sim/pull/70). Until a release has it, this repository carries a second fragment, `agibot-g2-isaac-linkbase`, that runs a private registry build of the fork branch. The main fragment, `agibot-g2-isaac`, is unchanged and stays on upstream 0.0.7-rc4.

## What the build is

| | |
| --- | --- |
| Registry module | `shannon:isaac-sim-linkbase`, private, version `0.0.7-rc4.linkbase.1`, linux/amd64 |
| Source | `shannonbradshaw/viam-isaac-sim`, branch `76-linkbase-registry`, commit `111bac5e42a79ece57d76f92d009d55a682269f8` |
| What that commit is | upstream `main` at `1643680` (one commit past the 0.0.7-rc4 tag), plus the fix (`3e6b7ea`), plus one packaging commit |
| Archive | built with the module's own `make module.tar.gz`, 2,184,845 bytes; sha256 in [upload.txt](../evidence/live/r9-sandbox-linkbase/upload.txt) |

The packaging commit changes two files and no behavior: `meta.json` (module id, private, models renamed) and one line in `src/isaac_module/__init__.py`, the namespace the models register under.

## Why the model names change

The registry requires a module's declared models to be in its organization's namespace, so a module in the `shannon` organization cannot declare `viam-labs` models. I did not try to; the build's models are `shannon:isaac-sim:world`, `shannon:isaac-sim:arm` and so on, and the linkbase fragment uses those names. Component names, attributes and frames are the same as in the main fragment. A test checks that the two fragments differ in the module entry and the model names and in nothing else.

Code that asks for components by name (`left-arm`, `base`, `overview-cam`) does not notice the difference.

## Why it runs in a hosted sandbox

A hosted sandbox is a fresh container that starts `viam-server` with nothing but the machine part's cloud credentials, and `viam-server` then downloads what the saved config names. No file from a laptop or a VM is on its disk, so a module reaches it only through the registry. (Source: the sandbox start script in the Viam app's repository, `etc/sim-sandbox/start-viam-server.sh`, read at commit `904b13c1b2`; that repository is private.) So the fork had to be uploaded. The sandbox image has Isaac Sim's Python environment installed in advance by an older version of the module's `first_run.sh`; the module's own `first_run.sh` then brings that environment up to its lock file. Between the 0.0.7-rc4 tag and the fork commit, `first_run.sh`, `env.sh`, `run.nodetect.sh`, `pyproject.toml`, `uv.lock`, `.python-version` and the `Makefile` do not differ at all (`git diff 2afbf53 3e6b7ea` on those files is empty), so the build installs and starts the same way 0.0.7-rc4 does there.

## Result on a hosted sandbox, 2026-12-07

Machine `g2-sandbox`, switched from the main fragment to the linkbase fragment while running.

| | 0.0.7-rc4 ([before-rc4.txt](../evidence/live/r9-sandbox-linkbase/before-rc4.txt)) | linkbase build ([after-linkbase.txt](../evidence/live/r9-sandbox-linkbase/after-linkbase.txt)) |
| --- | --- | --- |
| `torso` `GetKinematics` | error: "no kinematics file known for arm torso" | served, 2,408 bytes |
| `torso` in the frame system | no | yes |
| "Error getting kinematics" warnings | 38 in one minute | none in the 65 s after the world was ready ([after-linkbase-later.txt](../evidence/live/r9-sandbox-linkbase/after-linkbase-later.txt)) |
| World ready after the config change | | 45 s (config saved 15:40:15Z, "isaac sim world ready" 15:41:00Z) |

The overview camera before and after: [before](../evidence/live/r9-sandbox-linkbase/before-rc4-overview-cam.png), [after](../evidence/live/r9-sandbox-linkbase/after-linkbase-overview-cam.png). The left arm is in a different pose in the first image: it had been moved before that reading (its end position reads (-349, 5, 850) mm there). The switch restarted the simulator, which put the robot back at its start pose.

Not checked on the sandbox: the live test suite, and the torso's end position after the base drives (measured on a VM, see [live-run.md](live-run.md)).

## Known flaws of this build

- Some error messages still name the upstream models. For example, a gripper with no `world` attribute is told to set it to "the viam-labs:isaac-sim:world component". In this build the model is `shannon:isaac-sim:world`. The messages are in `models/gripper.py`, `models/motor.py`, `models/utils.py` and `sim_manager.py`; the build was not redone for this.
- The fork branch `76-linkbase-registry` exists only to make this build. It holds the `shannon` rename, so it must never be proposed upstream, merged into the upstream PR branch, or tagged. Upstream's deploy workflow publishes on any tag push; the fork has no registry secrets for GitHub Actions (checked by the program manager on 2026-12-07), so a tag pushed there by mistake would not publish, but it should still not be pushed.

## When to drop it

When a released `viam-labs:isaac-sim` has the fix, point the main fragment at that version and delete this variant from `g2sim/fragment.py` (`LINKBASE_ISAAC` and its entry in `VARIANTS`).
