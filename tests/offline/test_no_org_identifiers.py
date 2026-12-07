"""Nothing committed here may identify the Viam organization, location, machine, part
or fragment the live runs used, or the machine's address. Evidence files carry
placeholders such as <org-id> instead (redacted 2026-12-07).

The known values are listed as sha256 digests, so this file does not hold them.
"""

import hashlib
import pathlib
import re
import subprocess

import pytest

ROOT = pathlib.Path(__file__).parent.parent.parent
UUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
VIAM_ADDRESS = re.compile(r"[A-Za-z0-9-]+\.[A-Za-z0-9-]+(?:\.local)?\.viam\.cloud")
TOKEN = re.compile(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*")
ORG_NAME = re.compile("organization:.*'s " + "Org", re.IGNORECASE)  # split so this line is not a match
FORBIDDEN_SHA256 = {
    "6bd9a397ccdb22d79d2677da1e6aeaac9da5a3785c98c7073813c7bd4e903e1b": "org id",
    "d604cdadcf62de3e4152698e4f26d1d6a71b8a4a8d909ff1fea9aca6aa199a30": "location id",
    "bcfbae6aa2ecbd7bf96fe973c08229d47fe12e5753130f1fdff47aa627e8bb46": "machine id",
    "6a23545077f7f77d11fcec25ef93f7add2208c7026e5968ecb1de3094698647e": "part id",
    "9e534956da1f2780fb57a59658e9fb8d85b1af33bec8ad2c3461f8209c69b4f1": "fragment id",
    "048605837fadf1121f646bf0a7d8daefb99e8e3f7f48821ca64597682151628e": "machine key id",
    "e3fc0b2c81b5fc446c8d41230a28ca2e56d60f5fed6bff84ab353b536b001acd": "org key id",
    "8fbed1830a75d1c3b13ba3ca951151fdd22f16f974304da26275a4e496c44ab2": "other org id in a package path",
}


def scan(text: str) -> list[str]:
    """What in `text` identifies the organization or machine. Empty when clean."""
    found = [f"viam address {m.group(0)}" for m in VIAM_ADDRESS.finditer(text)]
    found += [f"organization name: {m.group(0)}" for m in ORG_NAME.finditer(text)]
    for token in set(TOKEN.findall(text)):
        kind = FORBIDDEN_SHA256.get(hashlib.sha256(token.lower().encode()).hexdigest())
        if kind:
            found.append(f"{kind} {token}")
    return found


def _tracked_text_files():
    names = subprocess.run(
        ["git", "-C", str(ROOT), "ls-files"], capture_output=True, text=True, check=True
    ).stdout.splitlines()
    for name in names:
        path = ROOT / name
        try:
            yield name, path.read_text()
        except (UnicodeDecodeError, FileNotFoundError):
            continue  # images and other binary files; a deleted file not yet committed


def test_scan_finds_each_kind_of_identifier():
    # sample values are assembled here so this file never holds a string the scan would flag
    domain = "viam" + ".cloud"
    made_up = "0a1b2c3d-1111-2222-3333-444455556666"
    assert scan(f"url https://some-machine-main.abc123xyz0.{domain} ok")
    assert scan(f"at some-machine-main.abc123xyz0.local.{domain}:8080")
    assert scan("organization: <org-id> \"Somebody's " + "Org\" namespace x")
    assert scan(f"part {made_up}") == []  # an unknown UUID is the evidence test's job
    assert scan("module viam-labs:isaac-sim version 0.0.7-rc4 at app.viam.com") == []
    assert scan("part: <part-id> machine <machine-address>") == []


def test_scan_knows_the_real_values_by_digest_only():
    assert len(FORBIDDEN_SHA256) == 8
    assert all(re.fullmatch(r"[0-9a-f]{64}", digest) for digest in FORBIDDEN_SHA256)
    source = pathlib.Path(__file__).read_text()
    assert scan(source) == []


def test_no_tracked_file_identifies_the_organization_or_machine():
    hits = {name: found for name, text in _tracked_text_files() if (found := scan(text))}
    assert hits == {}


def test_evidence_and_docs_hold_no_uuid_at_all():
    hits = {
        name: sorted(set(UUID.findall(text)))
        for name, text in _tracked_text_files()
        if name.startswith(("evidence/", "docs/")) and UUID.search(text)
    }
    assert hits == {}


@pytest.mark.parametrize("placeholder", ["<org-id>", "<part-id>", "<fragment-id>", "<machine-address>"])
def test_redacted_evidence_keeps_a_placeholder_where_each_value_was(placeholder):
    evidence = "\n".join(text for name, text in _tracked_text_files() if name.startswith("evidence/"))
    assert placeholder in evidence
