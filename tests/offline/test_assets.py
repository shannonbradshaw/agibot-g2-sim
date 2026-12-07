"""The asset lock and fetcher: pinned commits, sha256 checks, no bad file left behind."""

import hashlib
import io
import json

import pytest

from g2sim import assets

COMMIT = "a" * 40


def _entry(dest, data, src=None):
    return {
        "src": src or f"robot/{dest}",
        "dest": dest,
        "size": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
    }


def _lock(files, kind="huggingface-dataset", repo="org/name", commit=COMMIT):
    return {
        "sources": {
            "usd": {
                "kind": kind,
                "repo": repo,
                "commit": commit,
                "license": "CC-BY-NC-SA-4.0",
                "files": files,
            }
        }
    }


class _Web:
    """Stands in for urllib: serves bytes by URL and records what was asked for."""

    def __init__(self, pages):
        self.pages = pages
        self.asked = []

    def __call__(self, url):
        self.asked.append(url)
        if url not in self.pages:
            raise OSError(f"404 {url}")
        return io.BytesIO(self.pages[url])


def _url(dest):
    return f"https://huggingface.co/datasets/org/name/resolve/{COMMIT}/robot/{dest}"


# --- lock validation -------------------------------------------------------


def test_valid_lock_passes():
    assets.validate_lock(_lock([_entry("a/robot.usda", b"x")]))


@pytest.mark.parametrize("commit", ["main", "34e5a838", "A" * 40, "g" * 40, ""])
def test_lock_rejects_anything_but_a_full_commit_sha(commit):
    with pytest.raises(assets.LockError, match="commit"):
        assets.validate_lock(_lock([_entry("a", b"x")], commit=commit))


@pytest.mark.parametrize("dest", ["/etc/passwd", "../x", "a/../../x", "", "a\\b"])
def test_lock_rejects_destinations_that_leave_the_asset_folder(dest):
    with pytest.raises(assets.LockError, match="dest"):
        assets.validate_lock(_lock([{**_entry("ok", b"x"), "dest": dest}]))


def test_lock_rejects_a_bad_sha256_or_size():
    with pytest.raises(assets.LockError, match="sha256"):
        assets.validate_lock(_lock([{**_entry("a", b"x"), "sha256": "abc"}]))
    with pytest.raises(assets.LockError, match="size"):
        assets.validate_lock(_lock([{**_entry("a", b"x"), "size": 0}]))


def test_lock_rejects_an_unknown_kind_and_duplicate_destinations():
    with pytest.raises(assets.LockError, match="kind"):
        assets.validate_lock(_lock([_entry("a", b"x")], kind="ftp"))
    with pytest.raises(assets.LockError, match="twice"):
        assets.validate_lock(_lock([_entry("a", b"x"), _entry("a", b"y")]))


# --- urls ------------------------------------------------------------------


def test_urls_name_the_pinned_commit_for_each_kind():
    hf = _lock([_entry("r.usda", b"x")])["sources"]["usd"]
    assert assets.url_for(hf, hf["files"][0]) == _url("r.usda")
    gh = _lock([_entry("g.urdf", b"x", src="cfg/g.urdf")], kind="github")["sources"]["usd"]
    assert (
        assets.url_for(gh, gh["files"][0])
        == f"https://raw.githubusercontent.com/org/name/{COMMIT}/cfg/g.urdf"
    )


# --- verify ----------------------------------------------------------------


def test_verify_reports_missing_wrong_size_and_wrong_hash(tmp_path):
    lock = _lock([_entry("ok", b"good"), _entry("gone", b"x"), _entry("short", b"abcd"), _entry("bad", b"abcd")])
    (tmp_path / "ok").write_bytes(b"good")
    (tmp_path / "short").write_bytes(b"abc")
    (tmp_path / "bad").write_bytes(b"abce")
    problems = dict(assets.verify(lock, tmp_path))
    assert set(problems) == {"gone", "short", "bad"}
    assert "missing" in problems["gone"]
    assert "size" in problems["short"]
    assert "sha256" in problems["bad"]


def test_verify_is_empty_when_everything_matches(tmp_path):
    lock = _lock([_entry("d/ok", b"good")])
    (tmp_path / "d").mkdir()
    (tmp_path / "d" / "ok").write_bytes(b"good")
    assert assets.verify(lock, tmp_path) == []


# --- fetch -----------------------------------------------------------------


def test_fetch_downloads_into_nested_folders_and_verifies(tmp_path):
    data = b"usd bytes" * 1000
    lock = _lock([_entry("G2/configuration/base.usd", data)])
    web = _Web({_url("G2/configuration/base.usd"): data})
    result = assets.fetch(lock, tmp_path, open_url=web)
    assert (tmp_path / "G2/configuration/base.usd").read_bytes() == data
    assert result == [("G2/configuration/base.usd", "downloaded")]
    assert assets.verify(lock, tmp_path) == []


def test_fetch_skips_files_already_correct_and_replaces_wrong_ones(tmp_path):
    lock = _lock([_entry("have", b"same"), _entry("stale", b"new!")])
    (tmp_path / "have").write_bytes(b"same")
    (tmp_path / "stale").write_bytes(b"old!")
    web = _Web({_url("stale"): b"new!"})
    result = assets.fetch(lock, tmp_path, open_url=web)
    assert result == [("have", "present"), ("stale", "downloaded")]
    assert web.asked == [_url("stale")]  # no request for the file already in place
    assert (tmp_path / "stale").read_bytes() == b"new!"


def test_fetch_refuses_a_download_whose_hash_differs_and_leaves_nothing(tmp_path):
    lock = _lock([_entry("r.usda", b"expected")])
    web = _Web({_url("r.usda"): b"tampered"})
    with pytest.raises(assets.ChecksumError, match="r.usda"):
        assets.fetch(lock, tmp_path, open_url=web)
    assert list(tmp_path.iterdir()) == []  # neither the file nor a partial download


def test_fetch_refuses_a_download_of_the_wrong_size(tmp_path):
    lock = _lock([_entry("r.usda", b"expected")])
    web = _Web({_url("r.usda"): b"expected and more"})
    with pytest.raises(assets.ChecksumError, match="size"):
        assets.fetch(lock, tmp_path, open_url=web)
    assert list(tmp_path.iterdir()) == []


def test_fetch_keeps_a_good_existing_file_when_its_replacement_is_bad(tmp_path):
    # a failed re-download must not destroy what is on disk
    lock = _lock([_entry("r.usda", b"expected")])
    (tmp_path / "r.usda").write_bytes(b"old copy")
    with pytest.raises(assets.ChecksumError):
        assets.fetch(lock, tmp_path, open_url=_Web({_url("r.usda"): b"tampered"}))
    assert (tmp_path / "r.usda").read_bytes() == b"old copy"


def test_fetch_can_take_one_source_and_rejects_an_unknown_one(tmp_path):
    lock = _lock([_entry("a", b"1")])
    lock["sources"]["urdf"] = {**lock["sources"]["usd"], "kind": "github", "files": [_entry("b", b"2", src="b")]}
    web = _Web({f"https://raw.githubusercontent.com/org/name/{COMMIT}/b": b"2"})
    assert assets.fetch(lock, tmp_path, open_url=web, sources=["urdf"]) == [("b", "downloaded")]
    assert not (tmp_path / "a").exists()
    with pytest.raises(assets.LockError, match="nope"):
        assets.fetch(lock, tmp_path, open_url=web, sources=["nope"])


def test_fetch_validates_the_lock_before_any_request(tmp_path):
    web = _Web({})
    with pytest.raises(assets.LockError):
        assets.fetch(_lock([_entry("a", b"x")], commit="main"), tmp_path, open_url=web)
    assert web.asked == []


# --- the committed lock ----------------------------------------------------


def test_committed_lock_is_valid_and_pins_both_routes():
    lock = assets.load_lock()
    usd, urdf = lock["sources"]["g2_usd"], lock["sources"]["g2_urdf"]
    assert usd["commit"] == "34e5a838eaf4a1fa69d947c395bc8f44bc0cda56"
    assert usd["repo"] == "agibot-world/GenieSimAssets" and usd["license"] == "CC-BY-NC-SA-4.0"
    assert urdf["commit"] == "4b0790ead644863c380e7b9e2c1ea25b2a57087e"
    assert urdf["repo"] == "AgibotTech/genie_sim" and urdf["license"] == "MPL-2.0"
    dests = {f["dest"] for s in lock["sources"].values() for f in s["files"]}
    # the USD route: the root layer and the four layers it references
    assert {
        "G2_crsB_omnipicker/robot.usda",
        "G2_crsB_omnipicker/configuration/robot_base.usd",
        "G2_crsB_omnipicker/configuration/robot_physics.usd",
        "G2_crsB_omnipicker/configuration/robot_sensor.usd",
        "G2_crsB_omnipicker/configuration/robot_robot.usd",
    } <= dests
    # the URDF fallback: the URDF (its meshes are extracted from the USD above)
    assert "genie_sim/G2_crsB_omnipicker.urdf" in dests
    # each source's own license file travels with it
    assert {"G2_crsB_omnipicker/LICENSE", "genie_sim/LICENSE"} <= dests


@pytest.mark.assets
def test_fetched_assets_match_the_lock(assets_dir):
    assert assets.verify(assets.load_lock(), assets_dir) == []


def test_install_wrapper_writes_our_layer_beside_the_robot_folder(tmp_path):
    path = assets.install_wrapper(tmp_path)
    assert path == tmp_path / assets.WRAPPER_NAME
    text = path.read_text()
    assert "@./G2_crsB_omnipicker/robot.usda@" in text  # it references AgiBot's file
    assert text == assets.WRAPPER_SOURCE.read_text()
    assert assets.install_wrapper(tmp_path) == path  # running it twice is fine


def test_wrapper_layer_states_its_license_and_credits_agibot():
    text = assets.WRAPPER_SOURCE.read_text()
    assert "CC BY-NC-SA 4.0" in text and "AgiBot" in text
    assert "34e5a838eaf4a1fa69d947c395bc8f44bc0cda56" in text


def test_notice_puts_every_agibot_derived_path_under_cc_by_nc_sa():
    import pathlib

    root = pathlib.Path(assets.__file__).parent.parent
    notice = (root / "NOTICE.md").read_text()
    cc_rows = [line for line in notice.splitlines() if line.startswith("|") and "CC-BY-NC-SA-4.0.txt" in line]
    assert len(cc_rows) == 1
    for path in ("assets/", "g2sim/data/", "fragment/", "evidence/live/"):
        assert path in cc_rows[0], path
    mit_rows = [line for line in notice.splitlines() if line.startswith("|") and "(LICENSE)" in line]
    assert len(mit_rows) == 1 and "everything not listed" not in mit_rows[0]
    # the code is MIT, but it is not free of AgiBot data: it names AgiBot's joints and links
    assert "hold no AgiBot data" not in mit_rows[0] and "joint" in mit_rows[0]
    readme = (root / "README.md").read_text()
    assert "no AgiBot content" not in readme and "no AgiBot content" not in notice
    # GitHub and packaging tools show one license; both places must say there are two
    assert "CC BY-NC-SA 4.0" in readme.split("## What is in here")[0]
    assert "CC-BY-NC-SA-4.0" in (root / "pyproject.toml").read_text()


def test_notice_names_every_committed_fragment_and_says_what_the_stills_show():
    import pathlib

    root = pathlib.Path(assets.__file__).parent.parent
    notice = (root / "NOTICE.md").read_text()
    for path in sorted((root / "fragment").glob("*.json")):
        assert f"`fragment/{path.name}`" in notice, path.name
    # stills live in run folders, and the overview ones show the whole robot
    assert "`evidence/live/*/*.png`" in notice
    assert "overview" in notice and "whole robot" in notice


def test_every_still_named_in_an_evidence_text_file_is_committed():
    import pathlib
    import re

    root = pathlib.Path(assets.__file__).parent.parent
    for text_file in (root / "evidence" / "live").rglob("*.txt"):
        for name in re.findall(r"saved ([\w.-]+\.png)", text_file.read_text()):
            assert (text_file.parent / name).is_file(), f"{text_file.name} names {name}"
