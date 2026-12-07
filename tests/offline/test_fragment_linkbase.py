"""The second fragment, agibot-g2-isaac-linkbase: the same robot on a private registry
build of the isaac-sim module that carries the link_base fix. It must differ from the
main fragment in the module entry and the model names, and in nothing else."""

import copy
import json
import pathlib

import pytest

from g2sim import fragment
from g2sim import model as g2model

MODEL = g2model.load_model()
FOLDER = pathlib.Path(__file__).parent.parent.parent / "fragment"
MAIN = json.loads((FOLDER / "agibot-g2-isaac.json").read_text())
LINKBASE = json.loads((FOLDER / "agibot-g2-isaac-linkbase.json").read_text())


def test_both_committed_fragments_are_what_the_builder_makes():
    assert set(fragment.VARIANTS) == {"agibot-g2-isaac", "agibot-g2-isaac-linkbase"}
    assert MAIN == fragment.build(MODEL)  # the main fragment is the default and stays on upstream
    assert MAIN == fragment.build(MODEL, isaac=fragment.VARIANTS["agibot-g2-isaac"])
    assert LINKBASE == fragment.build(MODEL, isaac=fragment.VARIANTS["agibot-g2-isaac-linkbase"])


def test_main_fragment_stays_on_the_upstream_module():
    module = MAIN["modules"][0]
    assert (module["module_id"], module["version"]) == ("viam-labs:isaac-sim", "0.0.7-rc4")
    assert all(c["model"].startswith("viam-labs:isaac-sim:") for c in MAIN["components"])


def test_linkbase_fragment_names_the_private_build_pinned_to_one_version():
    module = LINKBASE["modules"][0]
    assert module == {
        "type": "registry",
        "name": "isaac-sim",
        "module_id": "shannon:isaac-sim-linkbase",
        "version": "0.0.7-rc4.linkbase.1",
    }
    # the asset module is the same one, same version
    assert LINKBASE["modules"][1:] == MAIN["modules"][1:]


def test_linkbase_models_are_the_private_builds_models():
    # the registry requires a module's declared models to be in its organization's namespace
    assert all(c["model"].startswith("shannon:isaac-sim:") for c in LINKBASE["components"])
    kinds = [c["model"].split(":")[2] for c in LINKBASE["components"]]
    assert kinds == [c["model"].split(":")[2] for c in MAIN["components"]]


def test_linkbase_fragment_differs_from_the_main_one_in_nothing_else():
    same = copy.deepcopy(LINKBASE)
    same["modules"][0] = MAIN["modules"][0]
    for component in same["components"]:
        component["model"] = component["model"].replace("shannon:isaac-sim:", "viam-labs:isaac-sim:")
    assert same == MAIN


def test_builder_rejects_a_model_prefix_that_is_not_namespace_and_family():
    with pytest.raises(ValueError, match="model_prefix"):
        fragment.build(MODEL, isaac=fragment.IsaacModule("a:b", "1.0.0", "justone"))


@pytest.mark.parametrize("name", [c["name"] for c in LINKBASE["components"] if "frame" in c])
def test_linkbase_frames_have_the_form_the_viam_app_accepts(name):
    frame = next(c for c in LINKBASE["components"] if c["name"] == name)["frame"]
    assert isinstance(frame["parent"], str) and frame["parent"]
    if "translation" in frame:
        assert set(frame["translation"]) == {"x", "y", "z"}
    if "orientation" in frame:
        assert frame["orientation"]["type"] == "quaternion"
        assert set(frame["orientation"]["value"]) == {"x", "y", "z", "w"}
