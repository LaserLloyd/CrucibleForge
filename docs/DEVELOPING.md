# Developing and publishing

[README](../README.md) · [Install](INSTALL.md) · [Running](RUNNING.md) · [Config](CONFIG.md) · [Scoring](SCORING.md) · [CLI](CLI.md) · [Design notes](DESIGN.md) · [Cases](CASES.md) · [Developing](DEVELOPING.md)

## Layout

```
crucibleforge/       the package
  cli.py             commands and the run / judge / report pipeline
  runner.py          generation: parallel jobs, budgets, escalation
  graders.py         deterministic graders (exact, contains, python_exec, tool scripts)
  judge.py           the judge: canary, samples, quote verifier, verdicts
  report.py          the board: scores, margins, html / md / json
  bench_all.py       whole-board refresh and the Incomplete check
  ladder.py          bonus packs and their unlock rule
  conformance.py     the seven request-protocol checks and the gate
  preflight.py       runnable, link and credit checks
  providers.py       openai, lmstudio and studioforge provider types
  studioforge.py     planner loads and GPU leases
  config.py, profiles.py, version.py   registry, profiles, suite stamp
  gui/, templates/board/               web GUI, single-file board
cases/*.json         the case files (perf rpdeep nsfw coding codebank codeagent
                     tooluse instruct reasoning math steer rp story overrefusal
                     longctx planning, plus the long code tiers); cases/rp-deep/
                     holds the Chat session cards; cases/ladder/ the bonus packs
tests/               pytest, offline, includes full case verification
models.example.yaml  registry template (copy to models.yaml, which is git-ignored)
results/             outputs (git-ignored)
profiles/bench.yaml  THE benchmark: case selection, budgets, judge, scoring weights
forgeui.json         which parts of ThemeForge the control page carries (see UI.md)
scripts/             scrub_check.py + hooks/ (see Publishing), queue-overnight.sh,
                     docker-smoke.sh, case-bank build scripts
docs/                this documentation
CHANGELOG.md         release history (latest: 4.1.0)
archive/             questions + rubric of every past revision (see archive/README.md)
```

`uv run pytest` needs no network. `uv run crucibleforge cases list` and `cases verify` check the case set.

## Release step: archive the revision

At every release, from the release commit, run
`python3 scripts/archive_revision.py --rev <tag> --version X.Y.Z`, add the row to
`archive/README.md`, and commit `archive/X.Y.Z/` (`tests/test_archive_manifest.py` checks it).

## Publishing

A benchmark working tree is a bad thing to push by accident. `results/`, the
run logs and `models.yaml` are transcripts of a real rig — its endpoints, its
LAN addresses, the models it serves — and they live in the tree by design.
They are git-ignored; `scripts/scrub_check.py` is what makes that a check
rather than an assumption.

```bash
sh scripts/install-hooks.sh                  # pre-commit, commit-msg, pre-push
python3 scripts/scrub_check.py               # what git would publish
python3 scripts/scrub_check.py --all-files   # audit: what an ignore rule is holding back
python3 scripts/scrub_check.py --selftest    # prove the scanner still works
```

The scan is fail-closed and covers file contents, staged content, the tree of
each outgoing commit, and commit messages. A genuine false positive takes an
inline `scrub-ok: <reason>` comment; credential, private-key and JWT patterns
are never exempt, including in tests. Personal identifiers (your name, your
hostnames) go one-regex-per-line in `scripts/scrub-rules.local.txt`, which is
git-ignored — so CI runs the generic rules only, and says so rather than
printing a "clean" that overstates what it checked.

Every verdict — the clean line and the selftest's `OK` — now ends with the
number of private-identifier rules that were actually loaded, because the
whole trap is that a fresh clone passes without them. Add
`--require-local-rules` to make that a gate rather than a caption: it exits 2
when zero were loaded. It belongs in a maintainer's release check, not in CI,
where the file never exists by design.

### Push gates: lint and release

Every push is linted the way CI does it: the hook runs `uvx ruff@<version> check .`, with the version read
from the Lint step of `.github/workflows/ci.yml` (one place to bump it). If `uvx` is missing it uses a `ruff` on
`PATH` and shows its version next to CI's; with neither it prints one note and lets the push through. The lint
runs on the working tree, and the hook says so when the pushed commit is not `HEAD`. A failure refuses the
push (`ruff check --fix` fixes most); `CF_PUSH_WITHOUT_LINT="<reason>"` is the knowing override.

#### Release gate

A release is a push to `main` or of a tag `v*`. The `pre-push` hook refuses it
unless the `CI` workflow has a completed, successful run for exactly the commit
being pushed (for an annotated tag, the commit it points at). Push the commit
to `dev` first, wait for CI, then release. No run, a run still going, a failed
run, or an API that cannot be reached all refuse: the gate fails closed. A
cancelled job counts as not green, so re-run the workflow from the Actions page.
Pushes to `dev`, `rc*` and other branches are not gated.

```bash
python3 scripts/ci_status.py <sha>            # 0 green, 1 not green, 2 cannot tell
python3 scripts/ci_status.py origin/dev --wait 90   # wait for the run to finish
CF_RELEASE_WITHOUT_CI="<short reason>" git push origin main   # knowing override
```

The override lets the push through and prints the reason in the hook output; use
it only on purpose. The status script needs only the standard library and reads
the public API of the repository named by the remote; without a token the API allows only 60 requests an hour, so `--wait` then polls every 5
minutes (every minute with a token) and sleeps through a rate limit until it resets; set
`GITHUB_TOKEN` (or `GH_TOKEN`) to raise the limit.
