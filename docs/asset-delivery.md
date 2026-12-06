# How the robot files reach a machine

AgiBot's G2 USD is 51 MB in five files. The `viam-labs:isaac-sim` arm that loads the robot takes a file path in its `usd_path` attribute, so the files have to be on the machine's disk, at a path the config can name, on any machine or hosted sandbox.

## Choice

The registry module `shannon:agibot-g2-sim` carries the files. Its archive holds:

- `bin/agibot-g2-sim`: a module process that serves no models.
- `assets/G2_crsB_omnipicker/`: AgiBot's files, unchanged, with AgiBot's license file.
- `assets/g2_base_root.usda`: this repository's layer over `robot.usda`, also CC BY-NC-SA 4.0 (see [live-run.md](live-run.md) for why it exists).
- `NOTICE.md`, `LICENSE`, `LICENSES/`, `assets.lock.json`, and `COMMIT`, the commit of this repository the archive was built from.

The fragment names the files like this:

```json
"usd_path": "${packages.module.m_agibot-g2}/assets/g2_base_root.usda"
```

`agibot-g2` is the `name` of the module entry in the fragment. `viam-server` unpacks a registry module into a package named `m_<that name>` and replaces the placeholder with the unpack folder.

The simulated robot does not run in this module. Isaac Sim's world lives inside the `viam-labs:isaac-sim` process, and that process reads the USD from this module's folder.

## Evidence

- `viam-server` replaces `${packages.<type>.<name>}` in component attributes with the package's local folder: rdk `config/placeholder_replacement.go`, `ReplacePlaceholders` and `replacePackagePlaceholder`, read at rdk commit `94205a14`.
- Run on 2026-12-06 on a machine whose config is only a reference to the fragment (`viam-labs:isaac-sim` 0.0.7-rc4 and `shannon:agibot-g2-sim` 0.1.1, both from the registry): the asset module's package folder on the VM holds `assets/g2_base_root.usda`, all 13 components were built, and the 17 live tests passed. Files: [boot.log](../evidence/live/r4-registry-fragment/boot.log), [pytest.txt](../evidence/live/r4-registry-fragment/pytest.txt).
- The archive is 42 MB. The upload took one `viam module upload` call: [upload.txt](../evidence/live/r4-registry-upload/upload.txt). Version 0.1.1 was built from commit `02e26dc`; the archive's `COMMIT` file says so.

## The other route

A Viam archive package (`viam packages upload --type archive`), named in a config as `${packages.archive.<name>}`, also puts files on a machine and needs no module process. `g2sim/fragment.py` can build that variant: `build(model, asset_root="${packages.archive.agibot-g2-assets}")`. This project does not use it, because an archive package can only be downloaded by machines in the organization that uploaded it, and the plan is to make this module public later. That route was not run.

## Building and uploading

```sh
make module.tar.gz
viam module upload --version <x.y.z> --platform linux/amd64 --upload module.tar.gz
```

`make module.tar.gz` fetches AgiBot's files at the commits in `assets.lock.json`, checks each sha256, builds the Linux binary, and packs the archive. The archive contains AgiBot's files, so the archive as a whole is under CC BY-NC-SA 4.0 (see [../NOTICE.md](../NOTICE.md)).
