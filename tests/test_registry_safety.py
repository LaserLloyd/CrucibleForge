"""models.yaml: names that work as file names, and saves that cannot damage the file."""
from __future__ import annotations

import copy
import os
import threading

import pytest
import yaml
from _guiserver import REGISTRY

from crucibleforge import config


def _with(name):
    cfg = copy.deepcopy(REGISTRY)
    cfg["models"][0]["name"] = name
    return cfg


@pytest.mark.parametrize("name", ["../x", "a/b", "a\\b", ["a"], " a", "a\nb"])
def test_a_name_that_cannot_be_a_file_name_is_refused(name):
    with pytest.raises(config.ConfigError, match="model name"):
        config.validate_config(_with(name))


@pytest.mark.parametrize("name", ["qwen3.8-27b", "Claude (thinking)", "a+b@q8", "caf\u00e9"])
def test_ordinary_names_stay_valid(name):
    config.validate_config(_with(name))


def test_a_colon_is_refused_only_where_it_hides_the_rows():
    assert bool(config.label_problem("qwen3:8b")) == (os.name == "nt")


@pytest.mark.parametrize("models", [None, {"name": "x"}, ["x"]])
def test_a_wrongly_shaped_models_section_is_a_config_error(models):
    with pytest.raises(config.ConfigError, match="models:"):
        config.validate_config({**copy.deepcopy(REGISTRY), "models": models})


def test_a_registry_that_could_not_be_loaded_again_is_not_written(tmp_path):
    p = tmp_path / "models.yaml"
    config.save_config(REGISTRY, p)
    before = p.read_bytes()
    broken = copy.deepcopy(REGISTRY)
    broken["providers"].pop("rig")              # still named by a judge candidate
    with pytest.raises(config.ConfigError):
        config.save_config(broken, p)
    assert p.read_bytes() == before and sorted(x.name for x in tmp_path.iterdir()) == ["models.yaml"]


def test_the_commented_original_is_kept_once(tmp_path):
    p = tmp_path / "models.yaml"
    original = "# my notes\n" + yaml.safe_dump(REGISTRY)
    p.write_text(original, encoding="utf-8")
    config.save_config(REGISTRY, p)
    p.write_text("# later\n" + p.read_text(encoding="utf-8"), encoding="utf-8")
    config.save_config(REGISTRY, p)
    assert (tmp_path / "models.yaml.bak").read_text(encoding="utf-8") == original


def test_saves_from_several_threads_leave_a_whole_file(tmp_path):
    p = tmp_path / "models.yaml"
    errors = []

    def work():
        for _ in range(15):
            try:
                config.save_config(REGISTRY, p)
            except PermissionError:
                pass            # Windows refuses to replace a file another save holds: that save fails, the file is whole
            except Exception as e:  # noqa: BLE001
                errors.append(e)
    ts = [threading.Thread(target=work) for _ in range(4)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert not errors and yaml.safe_load(p.read_text(encoding="utf-8")) == REGISTRY
    assert not list(tmp_path.glob(".models.yaml.*"))


def test_a_number_as_a_name_loads_as_its_text():
    cfg = _with(4.5)
    config.validate_config(cfg)
    assert cfg["models"][0]["name"] == "4.5"
