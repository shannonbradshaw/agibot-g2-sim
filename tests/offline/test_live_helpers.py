"""The parts of the live helpers that need no machine: what the report header says."""

from g2sim import live

FRAGMENT = {
    "name": "agibot-g2-isaac",
    "config": {
        "modules": [
            {"type": "registry", "module_id": "viam-labs:isaac-sim", "version": "0.0.7-rc4"},
            {"type": "registry", "module_id": "shannon:agibot-g2-sim", "version": "0.1.1"},
        ],
        "components": [{"name": "torso", "attributes": {"usd_path": "${packages.module.m_agibot-g2}/assets/x.usda"}}],
    },
}


def test_header_names_fragment_id_and_each_module_version():
    lines = live.setup_lines({"fragments": [{"id": "abc-123"}]}, {"abc-123": FRAGMENT})
    text = "\n".join(lines)
    assert "g2 fragment: abc-123 name agibot-g2-isaac" in text
    assert "viam-labs:isaac-sim version 0.0.7-rc4" in text
    assert "shannon:agibot-g2-sim version 0.1.1" in text
    assert "${packages.module.m_agibot-g2}/assets/x.usda" in text


def test_header_shows_a_local_module_by_its_path_and_no_fragment():
    config = {"modules": [{"type": "local", "executable_path": "/opt/g2/viam-isaac-sim/run.sh"}], "components": []}
    text = "\n".join(live.setup_lines(config, {}))
    assert "local /opt/g2/viam-isaac-sim/run.sh" in text
    assert "g2 fragment: none" in text


def test_header_says_when_a_fragment_could_not_be_read_and_accepts_plain_ids():
    text = "\n".join(live.setup_lines({"fragments": ["abc-123"]}, {}))
    assert "abc-123 (could not read it)" in text


def test_config_hash_changes_with_the_config_and_not_with_key_order():
    a = live.setup_lines({"modules": [], "components": [], "x": 1}, {})[0]
    b = live.setup_lines({"x": 1, "components": [], "modules": []}, {})[0]
    c = live.setup_lines({"x": 2, "components": [], "modules": []}, {})[0]
    assert a == b != c


def test_run_id_comes_from_the_environment_when_set(monkeypatch):
    monkeypatch.setenv("G2_RUN_ID", "r4-registry")
    assert live.run_id() == "r4-registry"
    monkeypatch.delenv("G2_RUN_ID")
    assert live.run_id().endswith("Z") and len(live.run_id()) == 16
