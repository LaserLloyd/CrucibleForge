# Command line reference

[README](../README.md) · [Install](INSTALL.md) · [Running](RUNNING.md) · [Config](CONFIG.md) · [Scoring](SCORING.md) · [CLI](CLI.md) · [Design notes](DESIGN.md) · [Cases](CASES.md) · [Developing](DEVELOPING.md)

Every command below exists in 4.5.0; the default profile is `bench45` (the 4.1 archive: `--profile bench`). `uv run crucibleforge <command> --help` is the full, current list of
flags. From a native install put `uv run` in front; with Docker use
`docker compose -f deploy/compose/compose.yml run --rm app <command>`.

Two flags go **before** the subcommand and apply to everything:

| Flag | What it does |
| --- | --- |
| `--config PATH` | Use this `models.yaml` instead of the default search (see [CONFIG.md](CONFIG.md)). |
| `--results DIR` | Write results here (default: `results/` next to `models.yaml`). |
| `--allow-unsandboxed` | Run model-written code with no isolation. Needed on Windows and macOS, or on Linux without `bubblewrap`. |

## Which command do I want?

```mermaid
flowchart TD
    Start{"What do you want?"} --> A["Set up and look around"]
    Start --> B["Benchmark a model"]
    Start --> C["Refresh the whole board"]
    Start --> D["Read or compare results"]
    Start --> E["Work on the case set"]
    A --> A1["config --init, status,<br/>models discover, models add,<br/>import-openclaw"]
    B --> B1["conform, all, run, judge,<br/>recover, escalate"]
    C --> C1["bench-all"]
    D --> D1["report, board, compare, calibrate,<br/>pack list, pairwise, reverify-quotes"]
    E --> E1["cases list, cases verify,<br/>pack new, pack verify"]
```

## Set up

| Command | What it does |
| --- | --- |
| `config --init [PATH]` | Write `models.example.yaml` to `./models.yaml` (or `PATH`). |
| `config --upgrade` | Rewrite an old v2 registry in the current providers shape. |
| `config` | Print where `models.yaml` was found. |
| `status` | Providers up or down, keys set, the judge, case counts. On StudioForge it also shows residents and leases. |
| `models discover <provider>` | List the model ids a provider serves. |
| `models add <name> <provider> <model_id>` | Add a model to the registry. Optional `--context-length`, `--price-in`, `--price-out` (USD per 1M tokens), `--tags`. |
| `import-openclaw [--write]` | Copy providers, models and prices from an OpenClaw `openclaw.json`. `--openclaw-json PATH`, `--include-local`. See [OPENCLAW.md](OPENCLAW.md). |
| `card-check <label or HF repo>` | Read the model's card(s) and chat template; propose its recommended sampler or `settings_checked` entry. Writes nothing. |

## Benchmark

| Command | What it does |
| --- | --- |
| `conform --models <label>` | Prove the request protocol works for a model: seven checks. `--json`, `--allow-load`, `--profile`. |
| `all --models <label> --judge <provider>:<id> --yes` | The normal path: generate, judge (long scenes), place the role-play sessions (the `ladder-judge` pass), ladder packs, report. |
| `all ... --plan` | Print what would run per model. Calls no model, no provider and no judge. |
| `all ... --no-nsfw-plus` | Leave NSFW+ out (it runs in every standard run by default). |
| `all ... --spend-cap-usd USD` | Refuse hosted calls once this invocation has spent this much; it never reads the shared spend ledger. `CF_SPEND_CAP_USD` is a different cap: with a ledger (`CF_SPEND_LEDGER`) it is a budget across invocations. Both may apply; the first one reached stops the call (see [RUNNING.md](RUNNING.md#spend-cap-and-the-plan-price)). |
| `all ... --no-judge` | Score what code grades; judged parts (including the session placement) stay pending, Overall blank. |
| `all ... --smoke` | A small subset end to end. Proves the setup; it is not a score. |
| `run` | Generate answers only (no judge, no report). |
| `judge --models <label>` | Judge rows that are waiting for a verdict. `--force` re-judges everything, `--retry-failed` only failed verdicts, `--cases` limits it to some case ids. |
| `ladder-judge --models <label> [--plan]` | Place stored role-play sessions on their ladders (the pair judge; no model is re-run). `all` already runs it; use it to redo or to place sessions from an earlier run. |
| `recover --models a,b --yes` | Re-run reasoning-overflow rows (empty answers) through the recovery path. |
| `escalate --models a,b --yes` | Re-run rows that ran out of budget at the profile's escalation rungs (65,536 for bench45). Feeds the Room column only. |
| `forfeit --models <label> --case <id> --reason "..."` | Count one job the provider never answered (at least 3 stored error rows, no policy block) as a failed answer instead of missing, so the row can be ranked. `--repeat N`, `--after-rejudge` (a job the judge could not grade after one judge re-run; also a ladder-judged session unit the judge could not place, `--case` the unit id: it counts 0 once the rung check is complete; the record stores the hash of the session's replies and applies only while the unit's newest replies still have it, so a re-run waits for the judge again and declaring again replaces the old record; a record without the hash never applies; refused for a unit the board scores without the judge), `--undo`. Recorded in `forfeits.json` in the results folder. |
| `pairwise --models a,b --categories rp,nsfw --yes` | Position-swapped head-to-head A/B Elo on creative categories. |

Flags shared by `run` and `all`:

| Flag | Meaning |
| --- | --- |
| `--models a,b` or `all` | Model labels from `models.yaml`; `all` means every enabled one. |
| `--judge SPEC` | `provider:model_id`, a registry label, or a name under `judge.candidates`. |
| `--judge-fallback` | With `--judge`: allow the next candidate if the forced judge cannot load. Default is strict. |
| `--samples N` | Judge passes per row (default from `models.yaml`; the bench profile lowers it for some rows). |
| `--cases ids`, `--categories list`, `--difficulty easy,medium,hard` | Narrow what runs. |
| `--fresh` | Archive the model's earlier transcript first. |
| `--skip-conformance` | Do not gate on a conformance record. The override is logged. |
| `--no-link-check` | Skip the pre-flight data-channel probe. |
| `--allow-unpriced` | Run a hosted model that has no `price:` (its Run cost stays blank). |
| `--force-evict` | StudioForge only: send `force=true` on the first lease attempt. Use it only with the rig owner's go-ahead. |
| `--yes` | Proceed even if LM Studio is serving another model (it does not skip any check). |
| `--detach`, `--run-id`, `--deliver-to`, `--requester`, `--task-run-id` | Run as a transient `systemd --user` unit and write a run report for an agent framework. See [OPENCLAW.md](OPENCLAW.md). |

Extra flags on `all`: `--plan`, `--escalate`, `--no-escalate`, `--no-ladder` (or `--no-tiers`), `--timing`, `--force`.

## Refresh the whole board

| Command | What it does |
| --- | --- |
| `bench-all` | Print the plan. Touches nothing. |
| `bench-all --go` | Do it. Add `--detach` on a server. |
| `bench-all --only a,b` | Touch only these labels. |
| `bench-all --include-api` | Also complete hosted-API models (metered, costs money). |
| `bench-all --until HH:MM` | Everything done by that time. `--plan-start HH:MM` and `--judge-reserve-min N` tune the estimate. |
| `bench-all --plan-json` | The plan as one JSON object. |
| `bench-all --no-judge`, `--no-ladder`, `--escalate`, `--no-prune`, `--no-sync`, `--register-new`, `--first labels`, `--lease-mode night\|day`, `--quant-reason REASON` | See `bench-all --help`. |

Exit codes: 0 done, 1 a model failed (the others are still judged), 2 `--only` names nothing, 3 the public board refused a
leak, 4 the server is busy, 5 the server is unreachable.

## Read and compare

| Command | What it does |
| --- | --- |
| `report` | Rebuild the board from stored rows and print the scorecard. |
| `report --check-stale` | List, per model, the rows whose grader stamp is missing or different; exit 1 when any scored row is stale. |
| `budget [--profile P] [--case ID]` | The author's home time-budget check (see [BUDGET.md](BUDGET.md)); exit 1 over the limit. |
| `spend status` | The spend ledger against the cap. |
| `report --public [--out DIR]` | Build the public board: private categories left out, every file leak-checked. Rows judged by a model other than the profile's local judge need `--allow-other-judge`. |
| `board add --changed [--public] [--profile P]` | Store a record for each board model that has none or whose rows, meta, judge or reader store, forfeits or config entry changed (`board add <label>...` names models; `--all` does every one). Runs the full report's code for those models only. |
| `board render [--public] [--profile P] [--out DIR]` | Build the board from the records alone: the same files as `report` (or `report --public`), apart from the render time; everything that compares models is recomputed. Exit 7 a record no longer matches its inputs (`board add <label>` recomputes it), 8 a board model has no record. |
| `board status [--public] [--profile P] [--json]` | Every record, its engine commit and what changed; exit 1 when a model has no record or a changed one. |
| `board rescore --all [--public] [--profile P]` | Recompute every record on purpose (after an engine change). |
| `compare <a> <b>` | Paired bootstrap difference of two models' headline scores. Calls no model. |
| `calibrate [--reference <label>]` | Flag sub-scores the reference model aces (too easy) and sub-scores a model maxed (needs a new pack). Reads the board only. |
| `pack list [--json] [--no-board] [--recompute]` | Every pack per part, its questions, planner time estimate, and the models that maxed the part. |
| `reverify-quotes [--json]` | Read-only: which stored judge verdicts the current quote verifier would flip to PASS. |
| `rejudge-reasoning [--models L] [--apply] [--json]` | Lists judged rows whose finished answer sat in the reasoning channel (finish=stop, empty content) and was judged empty. Read-only by default; `--apply` appends repaired, pending rows (refused while a benchmark holds the rig lock), then run the printed `judge --models L --cases …`. No generation. |

## Work on the cases

| Command | What it does |
| --- | --- |
| `cases list [--categories list] [--difficulty tiers] [-v]` | List cases; the last line is the count. |
| `cases verify` | Re-derive every gold answer offline: run each reference solution in the sandbox, check every mutant fails, recompute math and reasoning answers. |
| `registry-check [--lab DIR] [--profile bench45]` | Maintainers: check the profile against the lab item registry (`--lab`, else `$CF_LAB_DIR`, else `~/.local/share/crucibleforge/lab`). Fails closed; see [RUNNING.md](RUNNING.md#operator-notes). |
| `pack new <category/part> [--count N] [--level N] [--grading exact\|python_exec\|judged]` | Scaffold the next pack for a part, for example `work/code`. |
| `pack verify <file>` | Check one pack file. |

## GUI

| Command | What it does |
| --- | --- |
| `gui [--host H] [--port P] [--token T] [--no-open]` | The local web GUI. Default `127.0.0.1:8777`. |
| `gui token show` | Print the token the GUI would use and where it comes from. |
| `gui token rotate [--token-stdin]` | Write a new token to the data directory. |

Token rules and lockout recovery are in [RUNNING.md](RUNNING.md#accounts-and-lockout-recovery).
