"""The 4.5 profile on native Windows: a plain reason and the way out, not a traceback about 'resource'."""
from __future__ import annotations

import pytest

from crucibleforge import chains, config, profiles


@pytest.mark.parametrize("platform,error", [("win32", config.ConfigError), ("linux", AttributeError)])
def test_windows_is_told_why_the_test_cannot_run(monkeypatch, platform, error):
    def no_posix(prof):
        raise AttributeError("module 'resource' has no attribute 'getrusage'")
    monkeypatch.setattr(chains, "check_gradeable", no_posix)
    monkeypatch.setattr(profiles.sys, "platform", platform)
    cfg = config.load_config(config.EXAMPLE_CONFIG_PATH)
    prof = {**profiles.load_profile("bench45", cfg), "chains": {"part": {}}}
    with pytest.raises(error, match="Docker" if platform == "win32" else "getrusage"):
        profiles.apply_profile(prof, cfg)
