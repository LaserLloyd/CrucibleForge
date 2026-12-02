"""The scoring fingerprint (digestcache.scoring_fingerprint, the board table's stamp and the release markers'
input) and report --public's disclosure check."""
from __future__ import annotations

import pytest

from crucibleforge import report


def test_disclosure_check_skips_local_models_only(monkeypatch):
    """report --public's D11 check loads rows only for hosted models (a local row is never refused)."""
    from crucibleforge import cli, disclosure, providers
    seen = []
    monkeypatch.setattr(report, "board_filter", lambda label, cfg: seen.append(label) or [{"case_id": "c1"}])

    class P:
        def __init__(self, t):
            self.type, self.is_hosted = t, t != "studioforge"
    monkeypatch.setattr(providers, "provider_for", lambda cfg, e: P(e["t"]))
    cfg = {"models": [{"name": "rig", "t": "studioforge"}, {"name": "api", "t": "openai"}]}
    assert cli.disclosure_problems(cfg, ["rig", "api"]) == {"api": ["c1"]}
    assert seen == ["api"]
    assert disclosure.publish_refusal({"case_id": "x"}, "studioforge") is None



# ---- the scoring fingerprint (digestcache.scoring_fingerprint)
@pytest.fixture
def tree(tmp_path, monkeypatch):
    from crucibleforge import digestcache
    root = tmp_path / "eng"
    for d in (*digestcache.SOURCE_DIRS, *digestcache.SCORING_DIRS):
        (root / d).mkdir(parents=True)
        (root / d / "f.txt").write_text("1", encoding="utf-8")
    (root / "uv.lock").write_text("lock", encoding="utf-8")
    (root / "pyproject.toml").write_text("p", encoding="utf-8")
    (root / "README.md").write_text("docs", encoding="utf-8")
    monkeypatch.setattr(digestcache, "ROOT", root)
    monkeypatch.setattr(digestcache, "_extra_dirs", lambda: [])
    digestcache.clear_memo()
    yield root
    digestcache.clear_memo()


@pytest.mark.parametrize("rel", ["calibration/f.txt", "scripts/f.txt", "uv.lock", "pyproject.toml",
                                 "crucibleforge/f.txt", "cases/f.txt"])
def test_scoring_fingerprint_covers_calibration_scripts_and_the_lock(tree, rel):
    from crucibleforge import digestcache
    a, src = digestcache.scoring_fingerprint(), digestcache.source_fingerprint()
    (tree / rel).write_text("2", encoding="utf-8")
    digestcache.clear_memo()
    assert digestcache.scoring_fingerprint() != a
    if rel.split("/")[0] in ("calibration", "scripts", "uv.lock", "pyproject.toml"):
        assert digestcache.source_fingerprint() == src       # the digest cache's own key is unchanged


def test_a_symlinked_private_dir_is_in_the_fingerprint(tree, tmp_path):
    """profiles/private and cases/private may be links to another checkout's private dirs: their files count."""
    from crucibleforge import digestcache
    other = tmp_path / "other-private"
    other.mkdir()
    (other / "p.yaml").write_text("a", encoding="utf-8")
    (tree / "profiles" / "private").symlink_to(other, target_is_directory=True)
    (tree / "profiles" / "loop").symlink_to(tree / "profiles", target_is_directory=True)   # a cycle ends
    a = digestcache.scoring_fingerprint()
    (other / "p.yaml").write_text("b", encoding="utf-8")
    digestcache.clear_memo()
    assert digestcache.scoring_fingerprint() != a


def test_scoring_fingerprint_ignores_docs_and_where_results_live(tree, monkeypatch):
    from crucibleforge import digestcache
    monkeypatch.setenv("CRUCIBLEFORGE_RESULTS", "/var/tmp/board-one")
    a = digestcache.scoring_fingerprint()
    monkeypatch.setenv("CRUCIBLEFORGE_RESULTS", "/var/tmp/board-two")
    (tree / "README.md").write_text("other docs", encoding="utf-8")
    assert digestcache.scoring_fingerprint() == a
    monkeypatch.setenv("CRUCIBLEFORGE_REPORT_WORKERS", "1")               # worker count and config location: no
    monkeypatch.setenv("CRUCIBLEFORGE_CONFIG", "/var/tmp/elsewhere/models.yaml")
    assert digestcache.scoring_fingerprint() == a
    monkeypatch.setenv("CRUCIBLEFORGE_JUDGE_X", "1")                      # any other engine setting is keyed
    assert digestcache.scoring_fingerprint() != a


def test_scoring_fingerprint_is_pinned_inside_a_pass(tree):
    from crucibleforge import digestcache
    with digestcache.pinned():
        a = digestcache.scoring_fingerprint()
        (tree / "scripts" / "f.txt").write_text("3", encoding="utf-8")
        digestcache.clear_memo()
        assert digestcache.scoring_fingerprint() == a
    assert digestcache.scoring_fingerprint() != a
