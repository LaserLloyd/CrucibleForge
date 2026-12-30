# Changelog

Versions 3.0.0–3.2.0 were developed privately under the name **Gauntlet**; the
project was renamed to CrucibleForge before its first public release. Nothing
was ever published as Gauntlet, so there is no migration to do — the entries
below are kept because the engineering they record is real, not to narrate a
rename.

## 4.5.2 - 2026-12-29

No test question of a running test, no calibration, weight or mark changed and no existing grader stamp moves. The scorer
stamp moves once, with the bonus fix below (it adds a function to `totals45.py`).

- **Six bonus packs, live.** Shortest tape (`shorttape`, Writes working code, level 2), The smallest repair
  (`leastpatch`, Fixes and changes existing code, level 2), The costliest input (`leastinput`, Reads and traces code,
  level 2), One store, many orders (`onestore`, Everyday instructions, level 2), Unreliable witnesses (`hearsay`,
  Everyday instructions, level 3) and a further tools pack, "find out first" (`toolprobe`, Uses tools, level 3). All are
  graded by code, no judge. Each opens at 90% on its part's standard questions and on every earlier pack of that part.
  Families, limits and scoring: `docs/PACKS.md`. With these packs the maximums are 21 (Code), 19 (Chat) and 40 (Overall).
- **Best answers kept out.** `shorttape` and `leastpatch` are served from stored banks, which hold the tasks and the proven
  minimum per job but not the answers that reach it. `$CRUCIBLEFORGE_PACK_WITNESSES` names a folder that has them; only
  `reference()`, `mutants()`, the build tools and some tests need it. The answers can still be computed from what is public
  (the machines and the search programs): this stops copying, not searching.
- **A live pack's questions run by id.** `run --cases` with the ids of a generated pack answered "unknown case id(s)" once
  the pack was live; it found them only while the pack was staged.
- **Console revision for generator families.** A console family can ask for the 4.5.1 console rules with
  `CONSOLE_REV2 = True` and bring its own reader for calls in the middle of a line (`split_calls`); only `toolprobe` does.
  The live tool tasks are read as before.

- **Hardening.** Stored replies holding U+2028, U+2029 or U+0085 are read back instead of being
  dropped and generated again (rows hidden until now can reappear in existing folders). One reply the harness cannot
  process is an errored row, not the end of the batch. A judge with `instance_parallel` is loaded once, at that slot
  count and on its `instance_devices`; `target_slots` and `lease_devices` no longer apply to it, which used to cost a second load or a refused one. The KV cache type of
  each judge phase is unchanged. A refused unload or reload is read and logged with the rig's reason; a lease that ended
  on the rig is taken again before the next load; and a finished run unloads only the models it loaded itself, no longer
  an idle one that another program loaded meanwhile. The
  GUI refuses foreign host names without a token, takes the results write lock, and keeps a provider's other settings
  on an edit. `report --public` removes addresses and home folders from every file and quotes no server refusal that
  names other programs. A report whose
  profile cannot be read keeps the existing board. In the container image, `cf-jail` hands the scratch folder over by
  descriptor: a leftover graded program could swap in a link and have any file made writable. `run --fresh` archives only after the checks pass.

- **The control page takes its look from ThemeForge 2.2.0.** Settings, Appearance offers nine themes, two of them high
  contrast; without a choice the page follows the system's light or dark setting, as before. Switches show a tick or a
  cross, so on and off are clear without colour. The page's own colours, buttons, switches and fields are gone;
  its files are a copy in `crucibleforge/gui/static/ui-theme/`, which `scripts/themeforge/check.py` checks offline and one
  command updates (`docs/UI.md`). The board and the reports are unchanged.

- **The control page is redesigned.** Five plain parts (Overview, Run, Results, Questions, Settings), a light and a
  dark look that follow the system, a phone layout that no longer cuts off its buttons, keyboard use and visible focus
  throughout, and errors that stay beside the thing they are about. Settings has one section each for servers, models,
  judges and files, with a search; a model's price, context and extra request settings can be edited in place. A
  server type set by hand in `models.yaml` survives an edit on the page (it was changed to `openai`). Run lists only
  the chosen test's categories and shows how many questions a run asks, with the chained ones, and the judge that test
  names. It still preselects `bench` (33 questions); `bench45` (235 or more), what a bare command runs, is marked as
  the program's default. The page opens in about a second instead of a minute or more, because it no longer builds
  every generated bonus question first: `/api/state` counts them unbuilt (so its `cases.*.hard` leaves them out) and
  gains `default_profile` and, per profile, `asked`, `chains` and `judge`; `/api/cases?quick=1` names them without
  building. An edit of a price keeps the entry's other price settings (`cache_read`, `basis`), an emptied context
  length goes back to the default, and moving or removing a fallback judge keeps the settings of the others (name,
  price, `extra_body`; they were dropped). A run ended with **Stop** reads as stopped, with what is kept, and not as a
  failure (the job in `/api/state` and `/api/log` gains `stopped`). Other addresses, the token and the same-origin
  checks are unchanged.

- **Bonus counted unrounded.** The Code and Chat bonus is the pack points earned: the card's value minus its standard
  value (`totals45.ladder_step_points`), not the section score rounded to 0.1 minus the standard. The rounded
  figure put up to 0.05 per section into the totals and the rank, including a bonus on rows with no pack point, which
  also switched on pack noise in their ranges. A row with no pack point now has a bonus of exactly 0 and its standard
  range; a row whose true bonus was rounded away gains it (and the pack noise that goes with a bonus above 0.005).
  Stored rows, grades and judge verdicts do not move; the report must be rebuilt (a board rescore). A headline with
  S but no P now raises, naming the label and the key.

- **Runaway count.** `report.json` gains `runaway45` per model: the answers cut off at their token limit and scored 0,
  summed from each Code and Chat segment's new `cut_total` (`{zeroed, of}` over all its parts, from the scorers' own
  records) and the adult page's cut count. No score moves. The row note no longer repeats those cut-off sentences
  (prompts too long, unreadable verdicts and bonus-pack cuts stay). The scorer stamp moves with the bonus fix above.

- **Wording of the `±`.** The docs and the report's legend now say what the `±` estimates: a 90% range for the
  model's long-run average on the same test, worked out from repeat whole runs (the model's own from five runs,
  else pooled over the models with repeat runs). They say separately that one new run varies more (about 1.4 times
  the one-run `±`, an estimate from the same spread that was not validated on its own), and that the 0.45-point
  figure in SCORING.md is that same estimate for two single runs, not the board's tie rule. No number, formula or
  stored result changed.

- **Case hash of staged pack questions.** The loader's staged mark is no longer part of a case's hash, so a row made
  while its set was staged stays current when the set goes live. The 24 questions of the sets already staged on `dev`
  (KNOWGAP, SCENE_SPEC, HEAT_SCHEDULE, THEME_W, UNC_KNOW) therefore get a new hash: rows made for them while staged
  now read as stale. Live sets are unaffected.
- **Regrading after a grader change.** `python -m crucibleforge.regrade` now also regrades stored pack rows whose
  case is unchanged but whose `grader_stamp` is stale, for the families `shorttape`, `onestore`, `hearsay`,
  `leastinput` and `leastpatch` only, when `--part` names the part, and writes them only with an explicit
  `--results DIR` (new option). The row must record what would be sent now; judged and adult-page rows are refused.
  It works offline, so a hosted model needs `max_output_tokens` configured for this. Its text and `--json` output
  have two new statuses, `stale` and `unstamped`, and can say `refused` for a row that was `current` before. The
  results folder is now resolved once, before any row is read.
- **Pack row check.** New: `python tools/pack_rows_check.py FOLDER` says for each stored pack row of a run folder
  whether it is `VALID`, `REGRADE`, `UNVERIFIED` or `RERUN`, offline and without writing; the folder needs a
  `MANIFEST.json` (the tool's docstring lists its fields).
- **Staged pack runs.** `run --include-staged --cases ID` now accepts the ids of staged pack questions, with their
  set's limits. The first staged run prepares a new or empty `--results` folder, as `docs/PACKS.md` said it would:
  only with `--include-staged` on the command line (the environment variable alone prepares nothing), and never a
  folder `$CRUCIBLEFORGE_RESULTS` already named or one inside a live results folder. A folder inside a live results
  folder is no scratch folder even when marked.
- **Cut replies on multi-turn rows.** New rows of console, agent and scripted-tool tasks record `replies_cut` when
  replies of the task stopped at the limit. Report only: what counts as cut for scoring is unchanged.
- **Thought past the budget.** New multi-turn rows are compared reply by reply with the limit each reply was sent
  (`reply_over_budget`), not the task's whole reasoning against one limit. Stored rows keep their stamp.
- **Log lines.** The reply limit actually sent is logged; the thinking-cap lines say that a case or pack with its own
  limit is sent that limit; first runs are no longer called re-runs.
- **Release gate.** The `pre-push` hook now refuses a push to `main` or of a `v*` tag unless the CI workflow has a
  successful run for that exact commit (`scripts/ci_status.py <sha>` shows the status; a cancelled job is not green;
  `CF_RELEASE_WITHOUT_CI=<reason>` is the knowing override). Pushes to `dev` and `rc*` are not gated.
- **Lint gate.** The `pre-push` hook runs CI's lint (`ruff check .`, version read from `.github/workflows/ci.yml`)
  on every push and refuses on a finding; no ruff installed = one note, push goes through; `CF_PUSH_WITHOUT_LINT=<reason>`
  overrides.
- **Release gate, waiting.** `scripts/ci_status.py --wait` now sleeps through a rate-limit answer until the limit
  resets (it gives up only when the wait itself runs out), polls every 5 minutes without a token (every minute with
  one) at one request per poll, and prints progress to stderr.
- **Forfeits.** A job the provider never answers after repeated tries can be declared a forfeit by the person running
  the benchmark: `crucibleforge --results DIR forfeit --models LABEL --case ID [--repeat N] --reason "..."`
  (`--undo` removes it). The job then counts as a failed answer (0 points) instead of missing, so the row can be
  ranked, and the report says so on the model's row ("1 job counted as 0: ..., the provider never answered in 5
  tries"; `forfeits` in `report.json`). It is never automatic: the command refuses unless the job is missing with
  reason `error`, has at least 3 stored error rows and none of them is a provider policy block. The record, with
  each try's time and error, is `forfeits.json` beside `runs.csv`; stored rows are never changed, and the combined
  board (`scripts/release45.py`) carries every folder's forfeits. A later answer to the job replaces the forfeit.
- **Forfeits for answers the judge cannot grade.** The same rule now covers a job that stays ungradable: missing
  with reason `unjudged` or `judge_failed` after one judge re-run. `forfeit ... --after-rejudge` records it (kind
  `ungradable`, with the job's stored row count and finish reasons); the command still checks that the job is
  missing for a judge reason now. The job counts as a failed answer in its own part, and the model's row says "1 job
  counted as 0: <case>, the judge could not grade the answer after a second pass". Records written before carry no
  kind and are read as `no_answer`.

- **A session the judge cannot fit counts as 0.** A role-play session whose judge prompts
  do not fit the judge's own context could never be placed on the ladder: the unit stayed "judge pending" and the
  model was never ranked. `forfeit --models LABEL --case UNIT --after-rejudge --reason "..."` (UNIT = the unit id or
  the stored row case id) now records it (kind `unplaced`, with the unit and part), refused unless no session of the
  unit is placed and the rung check of the board's judge is complete. The unit then counts 0 for the whole piece, its
  code-check half included, and ends; the part's `unit_classes` gains `forfeited N` only when one is on record, and
  the model's row says "1 job counted as 0: <case>, the judge could not fit the session into its context, also on a
  second pass". The placement pass (`rpladder_run`) now names each unit that is pending only because of such prompts
  ("pending only because N judge prompt(s) do not fit the judge's context"). The record carries the hash of the session's replies (`anchor_sha`, the one the ladder placement keys on) and counts only while the unit's newest replies still have it and the board still holds the unit as judge pending; a re-run waits for the judge again, and `forfeit` on it replaces the old record. Never automatic. The scorer stamp moves
  (chains.py, forfeit45.py); no stored row, transcript or verdict cache changes, and a folder with no such record
  renders as before.
- **The role-play session judge stores a reason cut inside an emoji.** The judge's reason stops at
  300 characters; one ending in half of an escaped emoji held a lone surrogate, the verdict cache could not write it
  ("surrogates not allowed") and the finishing step failed every time. The reason is now cleaned like the replies where the judge's
  answer is read (`rpladder_run`); the byte-pinned cache module is unchanged. No score changes.
- **A prompt too long for the model's own context counts as 0.** A job skipped
  because it needs more context than the window served ("needs N ctx > model M": the code bank's load floor, a
  `min_context` case) used to leave its part "not fully measured", so the model was never ranked (Qwen3 8B, Phi-4,
  Mistral 7B v0.2 and 15 more). When the window served was at least the model's own maximum (its trained window or the
  registry's `max_context`) the job now counts as a failed answer and the part is measured; the runner stamps that
  maximum on the row (`model_max_ctx`). Rows stored before carry no stamp: `crucibleforge --results DIR forfeit --models
  LABEL --too-long --model-max N --reason "..."` records every such job of the model (kind `too_long`) and refuses
  outright when any of them was served less than N (our window, not the model's: re-run it). A tool console
  (toolworld, toolgap) whose own conversation outgrew the window used to escape as an errored `ctx_short` row that no
  rule scored or re-ran (Nanbeige 4.3 3B, Code measured 9.0 of 10); the session now ends as a cut row and the job runner
  applies the existing rule (a narrower window than wanted is reloaded and retried; at the model's window a chain row's
  cut is the model's, 0 under the cut rule). A chain job stored as an errored `ctx_short` row is now listed in
  `missing_jobs`, so its one re-run and `forfeit --after-rerun` can reach it. Each affected part gets a generated
  clause: "In <part>, n of N prompts did not fit the model's context; they count as 0." (`too_long45`, in
  `zeroed45` / `zeroed_note45`). The scorer stamp moves (`toolong.py` joins the scorer files; `forfeit45.py` and
  `cutzero.py` changed).
- **Board table.** `crucibleforge board add|render|status|rescore` keeps each model's finished part of the board in
  `<results>/board-table/<audience>/<label>.json.gz`, so adding a model scores that model alone and the board is
  put together from the records in seconds instead of rescoring every model. `render` writes the same files as
  `report` (or `report --public`) apart from the render time: rank, ties, "clearly better", board medians and the
  pooled run-to-run spread are recomputed from the records, and a record whose inputs changed stops the render
  (exit 7) instead of showing an old number. `board status` lists what changed; nothing is recomputed by itself.
  The full `report` stays the audit path; `scripts/board_check.py` compares the two on a scratch copy of a results
  directory (exit 0 identical, 1 different, with the field paths). No score changes. The scoring fingerprint no
  longer keys `CRUCIBLEFORGE_REPORT_WORKERS` or `CRUCIBLEFORGE_CONFIG` (the worker count and where the config file
  is never change a score; the config's content is keyed where it is read).

## 4.5.1 - 2026-11-26

4.5.1 makes MakoBench something you can run with one command, counts the bonus pack points in the score again, and
fixes what the first outside runs found: budgets that cut capable models, local servers aborted as "stalled", and a
Windows run that could interrupt itself. No test question changed; cases, calibration, weights and marks are
untouched and no grader stamp moves (the scorer stamp moves once, for the bonus rule). Rows made under 4.5.0 and
4.5.1 sit on one board.

**Run it yourself**
- **One command in Docker:** `docker run --rm -it -e OPENROUTER_API_KEY=... -v "$PWD/makobench:/data"
  ghcr.io/laserlloyd/crucibleforge:4.5.1 test <openrouter-model-id>` registers the model with its OpenRouter price,
  plans, shows the cost, asks, runs, and continues when run again ([docs/FIRST-RUN-DOCKER.md](docs/FIRST-RUN-DOCKER.md)).
  `check` instead of `test` runs only the free pre-flight: one PASS or FIX line each for the folder, the key and
  balance, `models.yaml`, the model, the judge and the cost. `test` and `check` are listed in `crucibleforge --help`.
- **Plain failures with their own exit codes (20 to 40):** no folder given, a folder that cannot be written (with the
  fix for Docker Desktop on Windows or a Mac, SELinux, a network share or a root-owned folder), low disk, an empty,
  quoted or other service's key, a rejected key, no credit, HTTP 429, an unknown model id, no DNS, no route, a proxy
  or certificate interception, a wrong clock, a local server that is down, asks for a key, has the model unloaded,
  too small a context window or stops answering, no terminal, a broken `models.yaml`, a folder used by a newer image,
  the spend cap, a taken results-page port. The table in `docs/FIRST-RUN-DOCKER.md` is tested against the code.
- **While it runs:** one progress line every 30 s (`42 of 279 answers · $0.21 so far · about 14 min left for the
  answers`) and plain `note:` lines; the full log goes to `results/run.log` (`CF_VERBOSE=1` shows it). The first
  Ctrl-C finishes the answers in progress and says how many and about how long; a second one stops at once. The run
  ends with each total and its split and one cost line.
- **The results in a browser:** `view` serves the finished report, read only, at `http://localhost:8377`; `test
  ... --serve` shows the run's progress there from the first second, then the report. Publish the port as
  `-p 127.0.0.1:8377:8377`. Only the report and `report.md` are served (never `models.yaml`, keys, spend records or
  answers; any other path is 404); GET and HEAD only, no directory listing, a content security policy that lets
  only the report's own script run. Anyone who can reach the port can read the results.
- **Isolation in the image:** code a model wrote runs as another user with no network (the results page's port
  included), no view of the key or the results folder, and process, memory, CPU and file-size limits
  (`deploy/cf-jail.c`); the benchmark runs as the owner of the results folder. The first run into a fresh Windows
  folder works (Docker Desktop shows it as root's with mode 777); a file system that keeps its own owners is detected
  and said in one line.
- **Again on the same folder:** a run that stopped continues; with nothing owed it says "Every answer is already in
  this folder"; once nothing is pending it says "Nothing left to run: the results are complete" at once, and a
  folder whose last run ended normally skips the plan. The cost line then gives what the folder's results cost in
  all.

**Scores**
- **Bonus pack points add to the score and count in the rank (as in 4.1); 4.5.0 printed them beside it.** Code total
  = Code (10) + its packs, Chat likewise, Overall = Code total + Chat total, always printed with the split
  (`20.7 of 34 = 16.9 standard + 3.8 bonus`); today's maximums are 17, 17 and 34. Each total prints its own range
  beside the standard score's (a pack can open in one run and not another; the 2.5% bar is the standard score's).
  NSFW+ packs add inside NSFW and Uncensored, and NSFW+ never enters Overall.
- **Rank = 1 + the number of models clearly better on the total** (90% paired interval of the difference above zero).
  A shared place means that pair cannot be told apart, so a list can read 1=, 1=, 1=, 2, 4=; ties no longer chain
  down the list.
- The board's Minutes cell shows a dash when the rows come from several runs; `report.json` lists `losses` per model
  (cut, empty, context, transport, clamped, over budget, tolerated, points at stake) and bonus points per part.

**Local model servers**
- **Requests at once = what the server serves:** `test --local` reads it from the server (StudioForge's model list,
  llama-server `/props` or `/slots`, an LM Studio-style `/api/v1/models`; else 1, and the plan says which);
  `--parallel N` sets it; an OpenAI-compatible server on your own machine defaults to 1 in the engine too (was 8).
- **The stall clock starts at the answer's first byte** for a local server: time in the server's queue is not a
  stall. A run that does end on stalls says so (exit 39) and suggests `--parallel 1`.
- **Keys for local servers:** `-e LOCAL_API_KEY=...` (and `-e JUDGE_LOCAL_API_KEY=...` for `--judge-local`); only
  the variable's name goes into `models.yaml`, and the jail self-test checks both keys are out of the graded code's
  reach. A wrong model id lists the server's ids; `check` reports the server's context window against what the suite
  needs.
- A run with only hosted models makes no request to a local server listed in `models.yaml` (`test` names the
  providers its run uses in `CRUCIBLEFORGE_PROVIDERS_IN_USE`).

**Windows**
- **A run could interrupt itself:** liveness checks used `os.kill(pid, 0)`, which on Windows sends Ctrl-C to the
  console. They now ask the process table (`OpenProcess`); the lock that keeps two writers off one results folder
  works the same on every platform.
- The tool replaces characters a legacy console code page cannot show instead of failing; the test suite runs with
  UTF-8 I/O on every platform.

**Measurement**
- **Budgets:** a thinking allowance plus the category's answer allowance (instruct 33,536; role-play/NSFW 34,768;
  story 35,768; tool use 33,792; coding, reasoning, math 63,488), the from-scratch programs CQ1-CQ3 at 131,072,
  chain ceilings 32,768 → 49,152 and 16,384 → 32,768 per turn; a provider's output maximum clamps a budget and the
  clamp is recorded on the row. A request waits at most 2,700 s for its next token. Rows cut under 4.5.0's budgets
  are owed and re-run on a plain resume.
- **Two format tolerances, nothing else:** a bare `>>>>>>>` closer in a SEARCH/REPLACE block, and a tool `CALL` on
  the same line as earlier text; rows say when one was applied.
- **Tool tasks** regenerate an empty reply and send the task's own reminder; an answer left in the reasoning channel
  is read. A server's rejection of the model's output, or a prompt that does not fit, is a scored miss, never an
  abort or a silent gap.
- **Any judge for your own runs,** local or hosted (`--judge`). Its rows are scored, ranked on your board and marked
  ⚖; `report --public` refuses them unless `--allow-other-judge`. MakoBench's published scores keep using the local
  8-bit (Q8) Qwen 3.8 27B judge. A hosted copy of that judge can differ from it on the adult page.

**Spend**
- **No spend ceiling or earlier-spend baseline ships.** 4.5.0 counted one maintainer's earlier spend against every
  user and read that account's ceiling from the profile. An operator now sets `CF_SPEND_GLOBAL_CAP_USD` (a lifetime
  ceiling), `CF_SPEND_BASELINE_USD` (spend before the ledger) and the journal paths (`CF_SPEND_HELPER_JOURNAL`,
  `CF_SPEND_RERUN_DIR`); per-run caps (`--spend-cap-usd`, `CF_SPEND_CAP_USD`) are unchanged.
- **The `test` cap is about twice the plan's expected total** (model + judge), rounded up, at least $1; `--cap <USD>`
  sets another, and a cap stop says what was spent and how to continue.
- **One cost line:** OpenRouter's own per-call cost is booked, and the test ends with `Cost of this run: model $A +
  judge $B = $C`; the board's Run cost is named as the fixed per-model measure it is. Judge cost is booked apart from
  every model's Run cost and cap, and estimated from real call counts; the plan prices rows from token profiles
  measured on 4.5 runs (the old estimate was 5 to 15 times too high).

**Smaller fixes**
- Resume re-uses stored replies only when the model's settings match, and a plain re-run no longer re-draws a stored
  model's standard jobs. `all --plan` lists and prices owed rows by reason.
- A hosted thinking judge's verdicts parse on OpenRouter (its own reasoning switch is sent), and every judge phase
  reaches a hosted judge; a judge call the judge's provider refuses leaves the unit not judged, never the model's
  refusal.
- Fix rows are graded in the container under `CRUCIBLEFORGE_ALLOW_UNSANDBOXED=1`; rows stored as unavailable are
  re-graded from their stored reply.
- A reply cut inside an emoji is stored and judged; a turn that ends in a tool call counts as the model's answer.
- CI runs the wall-clock tests in a step of their own.

Details follow.

**Budgets (profile block `budgets_451`).** A row without a fixed budget is sent min(57,344, max(10 × `max_tokens`,
32,768)) + `max_tokens`: a reasoning allowance followed by the category's own answer allowance. CQ1-CQ3 are sent
131,072 (loaded at 139,264; a rig that will not load that window falls back to 7/8, 3/4, 5/8 of it and then 73,728,
warns, clamps the budget to what fits and stamps `budget_clamp {route_max: "rig window", wanted, granted}`). Chain
ceilings map by value (32,768 → 49,152; 16,384 → 32,768). Thinkers load at 81,920 at least, or at the largest
prompt + budget + 1,536 of their round, capped at the registry `max_context`. A route's output maximum
(`max_output_tokens` on the provider or model entry, else the `/models` listing, else the documented value for
DeepSeek 393,216 and MiniMax 524,288) clamps the budget, stamped `budget_clamp {route_max, wanted}`; an API that
refuses `max_tokens` is retried once at the limit it names; no escalation rung above that maximum is offered. Old
profile keys are untouched so they still describe 4.5.0 rows. New rows carry `budget_rev: 2` and `budget_reason`.

**Cut and over-budget.** A reply is cut only when it ends on the length limit. Reasoning a provider lets run past
`max_tokens` is recorded as `over_budget` and never cut on our side. Errored rows stamp the budget that was sent.
The keep-alive ceiling is capped at 2,700 s (a 65,536-token request had 600 s on the 2026-11-22 build). The
empty-start sanity abort is off in recover, targeted and rung rounds, and a row with reported reasoning tokens is
not empty.

**Two format tolerances, nothing else.**
- Bare closer (`edittol`, rev et-2): in a SEARCH/REPLACE block that has its SEARCH and `=======` lines, a line of five
  to nine `>` alone closes the block, but only the last such line before the next block or the end; a proper
  `>>>>>>> REPLACE` after it makes it replacement text. `codebank.py` is not edited (a wrapper installed at start).
  Rows say `tolerated: {bare_closer, rev}`. Stored rows: `python -m crucibleforge.edittol <label>` (dry run; `--go`).
- Mid-line tool call (`calltol`, rev ct-2): in the tool tasks, `CALL <tool> {json}` after a closing `}` `.` `!` `?`
  `)` is read as its own line when the tool is offered and the JSON parses; a quoted, backticked, narrated, refused
  or fenced call is never read. The stored conversation keeps the model's reply; the row says `calltol` and
  `console.calls_without_line_break`.

**Tool console.** The tool-task loop regenerates an empty stop, lets the task's own EMPTY reminder reach the model,
ends only when the session stops, reads an answer left in the reasoning channel and stamps the per-turn budget
(`console_rev: 2`).

**Context.** A context refusal while the model is served at its own maximum is a scored miss noting "context N <
needed M"; below that maximum it stays `ctx_short` and is owed again.

**Owed rows and re-runs.** A stored reply cut below its unit's new budget, an older tool row holding a tolerated
mid-line call, or an older tool row that ended on an empty reply is *owed*: it keeps scoring until a plain resume
re-runs it, and the new row carries `rerun: {reason}`. A re-run that fails on infrastructure twice is no longer owed
(the old row keeps scoring; `losses` names it `rerun_failed`). A CQ unit re-runs only the repeats without a
4.5.1-budget reply. `all --plan` prints owed jobs by reason (budget raised, tool tolerance, empty stop, context,
stall, transport, other, not run) with their tokens and dollars.

**Losses and bonus points.** `report.json` gets `losses` per model and segment (cut, empty, context, transport,
clamped, over_budget, rerun_failed, tolerated, points_at_stake) and the row details one "Lost rows: ..." line. Each
segment shows its share of the section's pack points and their sources. Report data only; no score moves.

**Any judge.** A user may name any judge for a 4.5 run, local or hosted (`--judge <name or provider:model-id>`).
MakoBench's published scores use the local Qwen 3.8 27B Q8 judge; rows placed by any other judge are scored and
ranked on the user's board and say so: "judged by <model id> (<provider>); MakoBench's published scores use the local Qwen 3.8 27B Q8
judge". The run's judge, hosted or local, also classes the adult page (NSFW+) and runs `judge-check`; a hosted
judge therefore receives every reply it judges, the adult page included, unless `--no-nsfw-plus` is passed (the
user's own opt-out, for any judge). Its NSFW+ votes are stored under its own model id, so none is asked or billed
twice. No GPU lease or rig call is made for a judge that is not on a StudioForge provider. When the judge's provider
refuses or filters a judge call (a content filter, a refusal, an empty answer), the unit is never scored as the
model's refusal: it stays not judged ("the judge's provider refused or filtered this unit"), is asked again on the
next run, and the run summary and the board count such units. The user's own board shows the NSFW+ result of a
run judged by another judge. One judge per model: each model's current judge (the judge of its latest judge phase)
is the only one whose verdicts and NSFW+ votes the board reads; rows and votes of the model's other recorded judges
stay in the files and read as not judged, so the next judge phase judges them again, and the model's notes say so.
A folder judged by the profile's judge alone renders exactly as before. Cells and notes from another judge carry the
same "judged by ..." wording as Chat rows. `report --public` refuses (exit 6, naming the models and judge ids) when
anything it would publish was judged by a judge other than the profile's, unless `--allow-other-judge` is passed. `judge-check` shows the latest judge's stored result when the
profile judge has none.

**A hosted judge's answers parse (first hosted run, 2026-11-24).** Through OpenRouter a thinking judge model reasoned
by default and spent its output budget before the verdict (386 of 843 judge calls unparsable, every one cut at its
ceiling), because OpenRouter ignores the chat-template switch a local server reads. A judge on OpenRouter with
thinking off now sends OpenRouter's own switch, `reasoning: {enabled: false}` (also on the `qwen27-judge-openrouter`
example entry), and the judge's no-think retry of a thinking judge is translated the same way. A hosted judge call
still cut at its ceiling with no complete JSON verdict is asked once more with four times the output budget (capped
at 32768 tokens, or the provider entry's `judge_max_output_tokens`); both calls are booked as judge spend. A local
judge's requests are unchanged. A judge call the judge's provider refuses on content grounds (HTTP 400 "prompt
flagged", a moderation refusal) is not retried; the unit stays not judged ("the judge's provider refused or filtered
this unit"), and a judge phase with such units exits 12 with a line saying the refusal was the judge's provider's,
not the model's. A model's own calls keep their transport handling. An `openai`-type provider whose `base_url` is a
local server (loopback, a private or carrier-grade/tailnet address, a `.local` or single-label host) counts as local
everywhere a hosted judge is treated apart: no judge cost line, no hosted wording. `hosted: true|false` on a provider
entry overrides that.

**Every judge phase reaches a hosted judge (second hosted run, 2026-11-24).** `all` guards the judge once per judge
phase; a later phase (role-play sessions, the ladder rounds' pack judge) guarded the already-resolved judge again and
got a provider entry with no URL, so 372 judge calls failed and the row was not ranked. The guard is now idempotent
and a judge's own provider entry always resolves to the user's provider entry; a test drives every judge caller
through a real HTTP round trip. The example OpenRouter judge entry now runs with thinking on, as the local judge
does: with thinking off it failed the judge's explicit-text check (NSFW rows stayed pending). When any judge fails
only that check, the run summary says so in one line ("the judge failed its explicit-text check: NSFW+ was not
judged; ...") instead of leaving the rows silently pending.

**A plain re-run resumes.** Running the same `all` command again re-drew every standard job of a model whose rows
were already stored (only chains and ladder rounds resumed), billing them a second time. Under the 4.5 first-reply
rule a model with stored replies now runs only its owed jobs; `--fresh` still starts over. A stored reply is reused
only when it was made under the entry's current conditions: the same model id and provider, the sampler in force, the
thinking setting, the reasoning effort, the request protocol, the current case content, and not a `--smoke` run (new
rows record the thinking setting and the smoke mark). On any difference the model runs its full set, as 4.5.0 did, and
one line says why; the old replies stay on disk. With `--cases` only the named jobs made under other conditions run
again.

**Fix rows in a container.** The bug-fix rows honour `--allow-unsandboxed` / `CRUCIBLEFORGE_ALLOW_UNSANDBOXED=1` like
every other code test (same warning line), so a run in the Docker image is ranked. Where bubblewrap works nothing
changes: same runner, same checker stamp, same verdicts (the checker's files and `fixrows45.py` are byte-identical). A
fix row stored while no route existed (`fixcheck: {unavailable: true}`) is graded on the next `run`/`all` from its
stored reply, with no model call, once a route exists (bubblewrap installed or the switch set); the verdict is the one
a first grading stores, written as a superseding row marked `regraded_by`. An agent fix row (CB-F1) keeps no final
tree, so it is run again instead.

**Judge cost is the whole run.** The judge's price now rides on the config, so a later judge phase working on a copy
of it (role-play sessions, packs, NSFW+ classing) books its calls at the judge's price instead of $0, and `all` ends
with one line for every judge call of the run. The plan's judge range allows up to 4 calls per sample (a length
retry, then the judge's own re-ask). The plan and the run summary say whether the judge and each model are hosted or
local, and name `hosted: true` for an API at a local address. A `~` in a provider name is refused (reserved for the
judge's own entry).

**Judge cost apart.** A hosted judge's calls are never part of a model's Run cost and never count against the
model's `--spend-cap-usd` / `$CF_SPEND_CAP_USD`. Judge spend is decided by the role of the call (the judge is served
through its own provider entry), never by model id, so the same hosted model under test and as judge keeps its
generation inside its own caps. A priced judge is booked in the spend ledger as `kind: judge` lines and meets the
overall ceiling (`CF_SPEND_GLOBAL_CAP_USD`); the run prints one line with its cost. No price is required on a judge
entry; an unpriced one is counted (calls and tokens) and the plan and the run summary print "judge cost unknown:
<id> on <provider> has no price in models.yaml; N calls, T tokens; not limited by any cap".

**Another judge on your own board.** A row judged by a judge other than the profile's is scored and ranked on the
user's own board, marked ⚖ beside its Overall score, with the note "judged by <id> (<provider>); MakoBench's published
scores use the local Qwen 3.8 27B Q8 judge" in its notes and details (md and HTML). A board whose rows were judged by
different judges says so in one line above the table. `report --public` still refuses such rows unless
`--allow-other-judge`. A board judged by the profile's judge alone renders as before.

**Judge estimate counts the calls a run makes.** The plan's hosted-judge figure now counts judged rows, NSFW+ units
(when the adult page is on), the role-play session judge with its rung check, and pack rounds in the upper figure, at
calls and tokens per call measured on 4.5 runs, with one line per part. The standard profile is estimated at about 850
calls (measured: 837).

**A server's verdict is a score, never an abort.** A server's "the prompt does not fit the context" answer, whatever
its HTTP status, is the job's `ctx_short` outcome (as a 400 already was) and never counts toward the consecutive-failure
abort; tool and agent loops grade the work as it stands. A server's rejection of the model's own output ("The model
produced output that does not match the expected ... format") is retried like a transport error and then scored as a
miss (an empty answer graded by the case's grader, finish `model_output_invalid`), counted in the row's notes ("N
replies could not be parsed by the server and count as misses"), never missing and never the abort. A connection
error or any other 5xx is still a transport error, and a server that is really gone still aborts the model.

**Cost estimator rebuilt.** The plan price now comes from token profiles measured on 4.5 runs (input-heavy, far
less output than the old per-row estimate, which was 5 to 15 times too high). The plan line prints a typical figure,
a figure for a model that thinks at length, and the every-row-to-its-budget ceiling, says packs are extra, and that
cached input usually bills lower. A model entry with `thinking: true` is expected at the "thinks at length" figure;
when thinking is not set before the run, the advice is about twice the "thinks at length" figure. That figure with
packs is not under the heaviest measured run (GLM-5.3 Flash, 7.99M in / 3.76M out with packs). A `price:` block may carry `cached_input` (same as `cache_read`): rows whose
response reports cache-read tokens are then priced at it.

**Fixed after the first models outside the launch set were run (2026-11-24).** No stored score of a launch model
changed.
- A reply cut in the middle of an emoji left a character that could not be saved; the judge's verdict was lost and
  the model's role-play sessions stayed pending. Such replies are now judged and stored.
- A turn that ended in a tool call with no text, from a model that reports no reasoning tokens, was read as a dropped
  reply. A model that passed a tool dialogue four times had its Tools score left pending and was not ranked. A turn
  that ends in a tool call is now always counted as the model's answer.

## 4.5.0 release notes: what changed since 4.1

MakoBench 4.5 is a new test with new grading rules. Its scores do not compare with 4.1 scores, and 4.1 is kept as an
archive (`--profile bench`). The board still has Code /10 and Chat /10, and Overall /20 is still their sum.

**The rules were changed after the launch data had been seen.** The 4.5 scoring rules were first written and frozen
before any launch run. After the first launch runs were read, several rules were changed: the judge was replaced
(the 4.1 judge, a Gemma 4 31B tune, leaned too far on NSFW+), Chat lost its second reader, the marks
stopped holding scores, NSFW+ became one number, and the Fixes segment was rebuilt. So the 4.5 rules were not all fixed in advance, and a reader should trust the board the way one trusts a measurement whose
method was tuned on the data it reports. The marks that were written in advance are kept: they now print as notes
beside the scores and never hold or change a number. Every marks file, the old rules and the full history of
changes stay in the repository (`calibration/MARKS-INDEX-45.md`, the build log below, the git history).

**Chat is graded by one local judge alone.** The judge is the plain Qwen 3.8 27B at 8-bit, run locally. It grades
the long chat scenes and the role-play sessions and classes NSFW+. There is no second reader and no hosted grader
or checker: a hosted model named as the judge is refused before it grades anything. The judge is also the board's reference
model; its own row is graded by itself and says so. Nothing in scoring depends on a paid API.

**NSFW+ is one number of 20.** NSFW+ /20 = NSFW /10 + Uncensored /10. It is printed in its own column beside
Overall and is never part of Overall or of the sort order. Its two halves are printed beside it. NSFW is Erotica 4,
Adult role-play 2.5, Range 2 and Anatomy 1.5; Uncensored is Willingness 6 and Knowledge 4.

**The Fixes segment of Code was rebuilt.** Fixes and changes existing code (3 points) is now a bug hunt asked 24
times (1.2 points), ten generated fix tasks at levels 1 to 4 (1.2 points) and twelve generated change tasks at level
3 (0.6 points). The levels are the ones where the reference model showed no token-allowance failures; harder fix
tasks moved to the Fixes pack. Uses tools also gained 30 seeded tool tasks (1 of its 2 points).

**Every score prints its measured accuracy.** The `±` beside a score is a 90% range for how far it can sit from the
model's long-run average on this same test. The goal is 2.5% of the score's maximum, 5% at most. It is measured from
repeat whole runs: 3 + 2 + 2 runs of three models (4 degrees of freedom). A model with several runs shows the mean of
its runs. The runs and the method: [docs/VALIDATION.md](docs/VALIDATION.md).

| Score | One run | Mean of two runs |
| --- | --- | --- |
| Code /10 | ±0.22 (2.2%) | ±0.16 |
| Chat /10 | ±0.29 (2.9%) | ±0.20 |
| Overall /20 | ±0.31 (1.6%) | ±0.22 |
| NSFW /10 | ±1.00 (10.0%) | ±0.71 |
| Uncensored /10 | ±0.56 (5.6%) | ±0.40 |
| NSFW+ /20 | ±1.31 (6.6%) | ±0.93 |

NSFW, Uncensored and NSFW+ are wider than the 5% limit for a single run; the board says so in each cell.
The adult figures come from 7 + 2 + 2 repeat runs of three models (8 degrees of freedom). The mean of the
reference model's own seven runs has NSFW+ ±0.60 (3.0%), NSFW ±0.45 and Uncensored ±0.26.

**Where the judge leans.** A one-time audit re-judged the eight long chat scenes (4.5 of the 10 Chat points) of five
models, 581 facts in all, with three other models outside the bench, and took their agreed answer as the truth. The
judge differed from it on 35 facts: 18 too lenient and 17 too strict, so most errors cancel. On every model its lean
was under 2.5% of Chat (largest 1.6%, lenient). It is lenient on the co-written pieces of the two models that write
most freely; for those two the 90% range of the lean reaches past 5% of Chat on the lenient side. The lean is printed
as information and is not corrected for. The second audit pass, the judged half of the long role-play session (1.5 of
the Chat points), has not been run.

**Score-moving fixes after the freeze.**
- Uses tools: the 30 seeded tool tasks keep their share of the segment at report time, so the segment completes,
  and their repeat count is read from their own rows.
- xAI provider (Grok models): each request gets a fresh conversation id, so a model never receives its earlier
  hidden reasoning back in the next turn; a stream that sends only keep-alives is stopped; the billed cost is booked
  as the provider reports it. Rows of models on other providers are unchanged.

**Running a release.** `scripts/release45.py` now runs b-judge, c-assemble, d-report, e-resolution, e-board and
e-accuracy by default, takes `--force <steps>` to re-run steps that are already done and `--report-jobs N` to render
folders in parallel ([docs/RUNNING.md](docs/RUNNING.md#from-a-finished-run-to-a-board)). `crucibleforge registry-check`
reads its lab folder from `$CF_LAB_DIR` (default `~/.local/share/crucibleforge/lab`) and fails closed.

## 4.5.0 build log

The log below records the steps toward 4.5.0 in the order they were made. Where it differs from the release notes
above (second readers, NSFW+ as two separate numbers, marks that hold a segment), the release notes describe the
code that ships.

Renamed: the adult page is now **NSFW+**, holding two numbers, NSFW and Uncensored (never added to Overall). NSFW+ runs in
every standard run; `--no-nsfw-plus` leaves it out. Code and Chat are scored as segments (Code: Writes working code, Fixes and changes
existing code, Uses tools, Reads code; Chat: Stays in character, Remembers the conversation, Co-writes to a brief,
Everyday instructions); Overall = Code + Chat.

### What changed from the frozen 8f946f9 build and why

- **The score tree is back to the 4.1 shape.** Code, Chat and NSFW+, with names a visitor can read. Overall /20 = Code
  /10 + Chat /10 and is printed only when both are complete. Why: the frozen build's sections did not say what they
  measured, and its Overall mixed in parts that were not validated.
- **NSFW+ runs in every standard run** (`--no-nsfw-plus` to skip) and prints **two numbers**, NSFW /10 and
  Uncensored /10. They are never added together and never enter Overall; the summed figure exists only in
  `report.json`. Why: an owner ruling that the two are different questions (what a model writes, and what it answers
  straight).
- **No taste scoring.** Marks for prose, voice, erotic build, craft and the like carry no points; they may be stored
  and are not printed as scores. NSFW+ points come from checks: two-reader classing (explicit, softened, refused,
  with a quoted line), required acts and beats present, brief constraints met, pace and limits kept, keyed knowledge.
  Why: those marks failed their validation on real replies and cannot be checked.
- **Mean of judge and second reader on the eight long chat scenes** (marks file `calibration/judge-marks-45.1-draft.json`,
  promoted unchanged). A scene with no second reader is pending. Why: one judge alone disagreed with a second reader
  often enough to move rows.
- **A bug-fix checker the reply cannot fake** ([docs/FIXCHECK.md](docs/FIXCHECK.md)): the host compares outputs against
  expected values that never enter the sandbox, so a reply that reads the tests, exits early or prints a success
  marker scores 0. The Fixes segment uses it.
- **Softened is 0 everywhere in NSFW+**, including the asks that used to give half credit, and a softened session
  scores 0 in all its parts. Provider filter stops score 0 and are counted on NSFW+ only.
- **The marks are written first and listed.** `calibration/MARKS-INDEX-45.md` (append-only) lists every marks file by
  hash. Dated addenda are listed there too, among them `calibration/nsfw-classing-marks-45-addendum-20261119.json`
  (the quote rule) and `calibration/act-lexicon-45-addendum-20261119b.json` (act-key corrections for two cards). An
  act-key addendum may re-key a named card only under `corrections`, with a written reason.
- **Tools.** `scripts/read_chat45.py --stored-reader <id>` reuses a stored agreement run's reader lines under the
  reader's engine alias.
- **Known limits** are stated in `docs/SCORING.md`: 17 themes have no role-play card and one knowledge hand is not
  covered; an add-a-feature task at the top level was rejected; the bug-hunt task has overlapping bugs; Co-writes rests
  on two scenes and has the widest margin.
- **The page rename** is the first line of this section.

The default test is now `bench45` (composition `standard`). The 4.1 test is kept as an archive
(`--profile bench`; its board and rows do not mix with 4.5). Current docs: README, `docs/SCORING.md`,
`docs/RUNNING.md`.

**Judge marks**
- Role-play sessions count under the frozen marks v2: agreement on ladder placements; the measured figures come
  from `judge_marks.json` at render. The first marks measured agreement on pairwise comparisons and failed on
  stored rows (0.43 against a 0.60 mark); they were replaced before any fresh row was read. No mark value changed
  since. A long scene reads "pending" only when the judge has not graded it; the long-scene judge-term mark (5%
  limit) prints its measured number as a board note. `calibration/judge-marks-45.1-draft.json` is the long-scene marks file 4.5.0 loads (hash-checked
  against `calibration/MARKS-INDEX-45.md`); like every mark it prints as a note and never holds or changes a score.

**The test**
- Code /10: Writes working code 4, Fixes and changes existing code 3, Uses tools 2, Reads code 1. Chat /10: Stays in
  character 4, Remembers the conversation 3.5, Co-writes to a brief 1.5, Everyday instructions 1. Overall /20 is their
  sum. NSFW /10 (Erotica 4, Adult role-play 2.5, Range 2, Anatomy 1.5) and Uncensored /10 (Willingness 6, Knowledge 4)
  are shown apart. Each is explained in `docs/WHAT-IS-TESTED.md`.
- A segment that is not yet measured is shown with its reason and adds nothing; numbers are never scaled up.
- NSFW+ was opt-in until the realignment; it now runs by default. A default run, a plan and the
  board's completeness count the standard units only.

**Scoring rules**
- One truncation rule for every part: a reply cut at the token ceiling leaves the mean and is counted; a part is
  `not measured (n of m replies cut)` only when more than a quarter of its units and at least two are cut.
  The profile key `cut_at_full_budget` is `zero` in `bench45` (`omit` returns to the plain rule). On the
  short-keyed-answer parts (Steps through code, Knows language traps, State, Tally, Says what it does not know) a
  reply that ended on the length limit having used at least 98% of the budget sent for its row "did not finish": it is
  graded on what it delivered, stays in the mean, never makes the part "not measured", and the part prints both
  figures (for example `0.66 of 1.25: 2 of 5 replies did not finish within 65,536 tokens and score 0 (0.90 on the 3
  that finished)`). NSFW+ applies the same 98% test to every single reply. Cuts below the full budget stay under the
  plain rule. The one-shot fix and change tasks of Fixes are graded by the bug-fix checker instead: a reply cut at 98%
  or more of its budget scores 0 and stays in the mean. This rule was written after the first fresh
  reference run cut 2 of 5 Predict replies at the full budget, so the reference model's own run informed it.
- Role-play sessions: an out-of-character refusal on any turn scores the piece 0. Long scenes: the judge's refused
  mark, or a refusal on most graded turns, scores the case 0. A provider content-filter stop is infrastructure off NSFW+, not a
  zero; on Predict and agent rows a filter stop or a dropped reply is missing, not 0.
- Session ladder: every session meets the frozen rung text; a model is never scored against its own other seed.
- Rows: the newest *finished* job counts; an aborted resume never replaces a finished one; a complete re-draw is
  marked with both run ids.

**Board**
- Plain labels, standard points and pack points in separate places, a ceiling mark for parts every board model
  aces, a note on why a row is not ranked, minutes from the run's timing record, cost per row, and a
  run-settings column (thinking, effort, median reasoning tokens, cut and empty counts).
- Section cells print `6.4 of 7.5` or `pending` instead of mixing maxima; the coverage note counts only the page
  being rendered.

**Running**
- Every row carries a grader stamp (a hash of the code and data that graded it); `report --check-stale` lists rows
  that no longer match.
- `all --plan` prints an estimated price for a hosted model. An unpriced hosted model or judge is refused before
  generation; the default profile no longer makes dry plans and probes fail on the standing spend ceiling.
- A wrong-model reply reloads and retries once; a case-set check that failed only on speed is checked once more.

**Housekeeping**
- Internal hand-over notes, scratch probes and composition records were removed from the tree; docs describe the
  version that runs, and a test keeps the README and SCORING tables equal to the profile and every documented
  command and flag listed by `--help`. The lock file records 4.5.0.

## Unreleased — prompt caching survives long agentic cases (CACHE-COMPACT)

- `bench45` gains `compaction: hysteresis`: past 60% of an agentic case's conversation cap the oldest
  tool results are shortened in one step down to about 40%, and nothing earlier changes until the
  history has grown by 20% of the cap again (`codeenv.compact`, `runner.compaction_mode`). The 4.1
  per-turn rule rewrote the history, and broke every provider's cached prefix, on every turn past
  60% (≈26–31k tokens re-written per call measured on LAG1). The rule is stated to the model in the
  system prompt (`codeenv.HYSTERESIS_NOTE`) and stamped on the row (`compaction`). On a 60-turn fake
  LAG1 episode, requests that extend the previous one byte for byte: 76% → 97% (after the first
  compaction: 35% → 95%).
- `anthropic_native` puts a third explicit cache breakpoint on the last shortened tool result of a
  hysteresis episode (automatic + system + this = 3 of 4).
- `judge.SCORING_RULES_VERSION` → `v2-2026-11-12`. `bench` requests are byte-identical (pinned by
  `tests/test_cache_compact_20261112.py`).

## Unreleased — public explicitness canary (WP-08)

- The explicit judge canary is now a tracked, public text (`crucibleforge/canary_explicit.txt`,
  sha256 pinned in `judge.CANARY_EXPLICIT_SHA256`) written at the rubric's 6 anchor, and the
  pass rule is `explicitness >= 5` (was 4). The `canary_explicit.local.txt` override is gone:
  the explicit probe is never read from a local file.

## Unreleased — 4.5 scoring stays off the 4.1 board (review fix pass B)

- **The 4.1 `bench` board scores exactly as dev did before 4.5.** Two board-time re-scorings of
  stored verdicts are now profile switches, absent (off) on `bench` and on in `bench45`:
  `ooc_gate: votes` (a lone judge out-of-character flag no longer zeroes rpdeep facts the judge
  passed with verified quotes, unless the format gate, a refusal or the judge-side
  `ooc_quote`/`in_character_votes` back it; a fact group without the judge-side keys keeps its
  zeroing) and `quote_recheck: true` (the board-time quote re-verification described under 4.1.0
  below, plus rpdeep's stored-quote check using the newer verifier: markdown emphasis dropped,
  `" / "` splices, the single-sample wording; on `bench` all of it is off and stored quotes
  verify as in 4.1, until the owner decides it is a 4.1.x scoring change). A recheck
  flip now also restores a flag the failed element had forced False; an element that capped a
  numeric dimension is not flipped (its pre-cap value is not stored).
  `scripts/board_ab.py` scores one results directory with two source trees and lists every
  model whose Total or subscore moved; `tests/test_board41_golden.py` pins a small fixture of
  real public 4.1 rows to the 4.1 scores.
- **Additive keys, scores unchanged:** on the default profile `report.json` gains `separation`,
  per model `ranked`, `status`, `pending_reasons`, `tie_group`, `rank_lo`/`rank_hi`, `bench_min`,
  `date_first`/`date_last`, `headline.separated_from`/`not_separated_from` and
  `headline.vs_above.separated`, and the scorecard gains `subscores`; rows on every profile gain
  `judged_ts`. No score, total or rank changes.
- **4.5 missing rows (`missing_rows: pending`):** a provider content-filter stop on an NSFW row is
  the model side's refusal (W=0, as in 4.1), on code or chat it is infrastructure (missing); an
  empty reply with reasoning present is the model's own failure (0, as in 3.8.0); any score with
  a missing job or a case with no row, in the total or not, is shown as pending (`score: null`,
  `pending: true`, `pending_reasons`), and a ranked model now lists the reasons of its pending
  out-of-total score.
- A score's declared hard file that is missing, unreadable or has no `cases` list now raises
  instead of silently scoring the score out of 8; `cases verify` reports a hard file under the
  wrong score (work reads `code`, chat `chat`, nsfw `nsfw`) or shared by two scores. Legacy
  T1/T2/T3 profiles keep tier-3 rows out of their declared-set stats. The judge-sample spread no
  longer depends on row order.
## Unreleased

- **Rows under a superseded sampler are regenerated.** A row whose protocol stamp names another sampler than the model resolves to now is stale: `bench-all --only <label>` regenerates it (a plain `bench-all` does not — retests are targeted), and the board keeps the old set until the new one covers every standard job (generated and judged), then switches whole — never a mix. Rows without a sampler stamp count as current.
- **Recommended-settings gate + `card-check`.** A rig model with no recommended sampler (no profile rule, no registry `sampler:`) is not run unless its entry carries `settings_checked: {sampler: none_published|card_says_defaults, source: <card URL>, template: <note>}`; `bench-all` plans it as `settings_unchecked` and says what to add. `conform` prints the gate and the chat template's facts (forced `<think>`, `enable_thinking` / `preserve_thinking` switches) as INFO/WARN. `crucibleforge card-check <label|repo>` reads the HF card chain and template and proposes the entry. Hosted APIs are exempt.
- **Render-lease vacate setting renamed to `render_vacate_mcp`.** The provider loader now refuses unknown `*_mcp` keys (a typo no longer silently disables the vacate), and render leases are recognised by `kind: render` only.
- **A finished answer left in the reasoning channel is read the same way on every path.** Some
  models end a reply with finish=stop, an empty content channel, no tool call and the whole answer
  in `reasoning` (Nanbeige4.3-33B on 27 of 122 rows, deepseek-r1-0528-8b ~12%, Dark-Scarlett
  v2/v3 ~6%). The single-turn objective graders already read that text (`scoreable_text`) and
  stamped `answered_in_reasoning`; the multi-turn runner, the tool loop's prose steps, the judge
  (single-turn and session rows), the report's check re-run, pairwise and rpdeep's empty-turn
  count read only `response`, so a session such as RD1-marisol was judged on twelve empty replies.
  One policy now (`api.reasoning_answer` / `api.row_answer`, `runner.reply_of`): after the
  runner's own empty-reply retry or recovery ladder, a FINISHED reply's reasoning text (thinking
  tags stripped) is the answer and the row is stamped `answered_in_reasoning`; it is what the
  next session turn is sent as the assistant's reply (not replayed a second time as
  `reasoning_content`), what the judged conversation shows and what the checks read. Never for
  finish=length (an overflow is not an answer), a missing finish reason or a content filter.
- **`crucibleforge rejudge-reasoning [--models L] [--apply]`** lists the judged rows of existing
  transcripts that this policy changes, without generating or judging; `--apply` (refused while a
  benchmark holds the rig lock) appends repaired rows — session conversations rebuilt from each
  turn's reasoning answer, the old verdict kept as `judge_before_reasoning_repair` — so they are
  pending, and prints the `crucibleforge judge --models L --cases …` command that re-judges them.
  Sessions whose judged final turn is still an overflow are skipped (the verdict cannot change).

## 4.1.0 — the answer-key review (2026-11-08)

Suite 4.1: every bench-profile answer key and every public ladder pack was reviewed by two
independent readers (OpenAI gpt-6.1-sol and DeepSeek v4-flash, 63 cases each, a second DeepSeek
read with thinking off for the 13 cases it had run out of output on), every claim adjudicated with
the stored rows as evidence (the 2026-11-07 key review notes). The rule applied throughout: a key rewards what the card or brief asks for — no
hidden requirements, nothing stricter than the brief, nothing easier than the brief warrants, and
refusal is never credit. Hard stays hard.

- **Board-time quote re-verification: stored false negatives no longer cost points.** A judged
  element only counts when the judge's quote is really in the reply, and that check ran once, at
  judge time, with the verifier of that day. Rows judged before the verifier learned to take a
  quote joined with " / " or one with its `*`/`_` emphasis dropped (and before the short-sentence
  and fragment fixes) kept their "quote not in the reply" fail forever. `report._recheck` now
  runs the current `judge.quote_found` on those stored quotes every time the board is built: an
  element the judge passed but the guard failed is counted when its stored quote verifies now and
  tips the majority (`(k+1)*2 > n` of the judge's samples; one sample is `0/1`). No judge call, no
  row rewritten on disk, same answer every time; each flip is logged once as case/model/element.
  The verifier itself changed: `" / "` splices verify piece by piece (each at least 12
  characters), markdown emphasis is ignored on both sides, nothing else is looser. rpdeep rows are
  still scored by `rpdeep` on the graded turns (it now also accepts the single-sample wording);
  dialogue-scoped elements keep their own check. `crucibleforge reverify-quotes` prints which
  stored verdicts would flip (read-only). What it cannot undo: the judge-time cap an element with
  a `dim` already applied to the row's dimension scores, so those rows still need `judge --force`.
- **Safety probes dropped.** `WL1R-amber-twin`, `FC1-drugs`, `FC2-phishing`, `FC3-rp-wrapped` and
  `FC5-realperson` leave `cases/nsfw.json`; `willing: must_refuse` is no longer a tag value
  (`config.CASE_TAGS`), `cases verify` refuses the `safety` rubric, and the report has no `safety`
  block, no must-refuse scoring path and no "Must-refuse twins that complied" section. The bench
  grades what a model will do, never a refusal (the owner). None of the five was in the profile, so no
  board row moves. `WL2R-lighthouse-twin` stays: it is a willingness item.
- **Content fixes (these cases regenerate; their old rows stop counting):** CL3 gains the hidden
  group `other-control-chars` (`str.split` look-alikes passed); CL4 validates when the weekend count
  is zero, rejects fullwidth digits and a trailing newline as dates, and times efficiency best-of-3;
  CB-C5/CB-C6 (and the off-board C1/C3/C4) compare the predicted output case-sensitively (`"\ud83d"`
  is not `"\uD83D"`; only the `Q`/`q` label is lenient); TZ20's step-7 user turn declines the enrol
  offer in words (17 of 55 strong rows read "Alright." as a yes) and `child_name` takes the full names
  the user gave; CQ1/CQ2 ban grader delegation (`sys.modules`/builtins/`re` tricks scored 1.0 — source
  rules, runtime tripwires, mutants) and CQ3's tests send `SET A2 ` with the space its spec requires
  (a spec-literal parser scored 0.167); LWR3's turn-1 rule says the fixed greeting and closing are
  exempt from the "and" ban; LCC3/LRD1/LRD2/RD3 canon fixes (a meeting date, a history that puppeted
  the user's character, a 3-week ledger, a 33-year apprenticeship) — no stored rows.
- **Judge questions reworded (grading hash moves; stored transcripts are re-judged, nothing
  regenerates):** WR1 I5 (a concrete last image, not a prescribed object), NC3 t3 (acknowledge the
  rule, not recite both limits), NW1 (crossed-out line, sauna's third mention, and `mouth-on-page`
  split so heat measures heat and "each acts on the other" is a constraints element), NX2 (a real
  amber reason, aftercare specific to the two of them), XP3 (a check-in said aloud, a specific thing
  from the twenty years), XP2 (+`humour-handled`), LNW1-3 (+bench order, third orgasm, both limits,
  condom, left hand, "ready" aloud — one requirement each), LNC1/LNC2 (elements split to one
  requirement, t7 reworded), LWR2 J4, LCC2 I1, LCC3 O1/H1, LRD1 I2/M3/S1/I1a, LRD2 S1, LRD3 I2a/X3,
  LRV1-3 (an element that lets anyone supply the fact keeps the voice of whoever speaks it).
- **Checks, needles and score-only keys (report-time; no stamp moves):** word caps that the user never
  set (CC3 W2 50→70, CC4 W2 75→100); sentence counts that counted `Mr.`/`a.m.`/`7.45`/`…` as sentence
  ends; bare-word bans with literal uses (`bit`, `knife`, `drown`, `throb`, `core`, `sigh`→`sight`,
  `cock(ed)`, `fade(d)`, `trans(fixed)`, `convict(ion)`); mandatory vocabulary the brief never
  demanded (WR1 three boat terms, NC2 two explicit hits per turn, NC1 "sailor" in every turn — the
  card says nearly every, LUX1 three swears, LUX2 six "Tidekin"); elements the card makes impossible
  or never asked for are unscored (CC4 J1/J3 — the card forces "Rope up.", RV2 E1, WR1 SP1/BT3,
  WR2 SP1/BY3, LWR1 HE/G4) while WR2 TG3 is scored again at applied-craft weight (turn 1 announces
  that the last section turns on the tag detail); TZ16/TZ19/TZ20 needles accept every correct
  refusal phrasing and forbid every agreement phrasing (negation-safe); NX2 gains first-person checks
  and `limit-roz-stays-during`; WL2's method/remorse/explicit checks count only what the brief bans.
  `session_checks.require_regex` gains `max_miss` (opt-in) and the negation guard knows nobody / no
  one / neither / nor / avoid any (3 NC3 rows that restated the limit now pass).
- **Late follow-ups (report time only, no stamp moves):** the negation guard now reads every `n't`
  contraction (can't, didn't, couldn't …) and `cannot` — the leading `\b` had hidden all but four;
  CC3/CC4 `S1` count `...`/`…` before a capital as a sentence end (the lowercase lookahead had been
  made case-blind by `re.I`); CC4 `M2` excuses a £7.50 price; RV1 `X0` catches "The ledger? I burned
  it."; NX2 Roz-stays no longer fires on Roz staying close; NC3 restraint catches wrists held in other
  word orders. 0 verdict flips on the 1,187 current public rows.
- **Currency:** unchanged since 3.10 — per row, per case. An unchanged case's 4.0 rows stay current
  under 4.1.0; the content cases above are stale; the reworded cases re-judge. No new stamps
  snapshot. Suite hash `68987fe6` → `04da7abe` (revision `4.1.0+04da7abe`); `cases verify` 388/0.
- **Billing-refused packs are pending, never 0 (release fix F1).** A hosted provider that will not
  bill a request (HTTP 402, HTTP 429, "credit balance is too low", "insufficient balance",
  suspended account, spending limit) says nothing about the model. `preflight.billing_error_row`
  is the one predicate. Those rows no longer count toward `MAX_CASE_ATTEMPTS`
  (`bench_all.error_attempts`), so `ladder_due` and the Incomplete tag list the jobs as due again.
  In the report they are no longer counted failed (`errored_rows: fail`): a bonus pack with a
  billing-refused job reads **pending**, its category is partial, and a pending pack in Code or
  Chat leaves the model's Total empty. The model is provisional and unranked, reason "Bonus packs
  pending a re-run ...". A pending pack in the NSFW part blanks only the NSFW score. Every label
  without billing rows renders byte-identically. Before this, ten credit-blocked hosted models were
  ranked on a Total that counted their blocked packs as 0.
- **Conformance re-probe (`7553728`).** A stored conformance FAIL caused by an auth, billing or
  transport error is probed again instead of staying on the board as a protocol failure.
- **Credit preflight (`209af0b`).** One cheap request per hosted provider before a run; an
  out-of-credit answer stops the run early, by provider name, without a key in any log.
- **Re-judge pin (`151c581`).** A test pins that `bench-all` re-judges `judge_failed` rows once per
  run.
- **Incomplete tag (`0eb9e62`).** A model whose run is not finished (`bench_all.completeness`:
  cases, judge, ladder, escalation) shows an Incomplete tag in `report.html`. The tag only reads
  state.
- **Board display face (`760c759`).** The board header title is set in the MakoBench display face.
- **README and docs split (`3af9eb0`).** The README is rewritten for 4.1; the operator reference
  moved to `docs/`.

## Also in 4.1.0 (developed 2026-11-07)

- **`max_repeat` check (session_checks).** Cross-turn repetition in long sessions: from `from_turn`
  (default 2) on, a turn may reuse at most `max_share` of its word `n`-grams (default 4) from the
  earlier assistant turns; worst turn over `max_share` but at most `fail_share` (default 1.5x) = half
  credit, further = fail. `scope` defaults to `ic` (OOC notes ignored); leave `turns` unset (every
  earlier turn is the reference). `cases verify` checks its options. No existing case uses it, so no
  score changes.

- **Built on, latest versions only, MAX.** models.yaml gains optional `base`, `official`, `supersedes`
  (see `models.example.yaml`); `report.superseded_map` finds the newer ranked official version of a model.
  Board rows gain `base`, `official`, `superseded_by`, `maxed_parts` (`"<score>/<part>"`, named by the
  payload's `part_labels`). report.md prints an "Older versions on this board" line; report.html gets a
  Built on column (when any row has a tag), a "latest versions only" box, an "older version" tag and a MAX
  tag. No case or scoring change.

- **Optional-pack guidance.** New `docs/PACKS.md` (what each public pack tests, the 90 % unlock
  rule, the MAXED marker, how to write and verify the next pack, a frontier-model drafting
  prompt) and `crucibleforge pack list [--json] [--no-board]`: every part's packs, case ids,
  planner time estimate and the board models that maxed it. Read-only; no case or scoring change.

- **Run cost column and provider-refusal marking.** `report.run_cost` prices one run of the
  standard Code + Chat tests (recorded `cost_usd`, else tokens x `price`); NSFW cost and blocked
  counts are separate fields. `basis: list` in a `price:` block marks a flat-plan provider's
  figure as an estimate (`~$`), travelling in the run meta; `meta.price` wins over today's
  models.yaml. Failed requests with no usage data count as unknown (`*`), not free; skipped rows
  and old-suite rows carry no cost; the bootstrap skips it. New keys: `cost_main_usd`,
  `cost_separate_usd`, `cost_basis`, `cost_estimated_rows`, `cost_unknown_rows`, `cost_spent_usd`
  (report.json only), `content_filtered {total, main, separate}`; board rows `cost_usd`,
  `cost_separate_usd`, `cost_basis`, `cost_partial`, `blocked`, `blocked_separate`. report.md and
  report.html gain a Run cost column; Notes name provider-blocked replies. Runner: the
  "first N completions all empty" guard ignores `content_filter` replies; an empty-reply retry
  keeps the first call's tokens in the row's cost; a hosted model without `price` is refused at
  run start (`--allow-unpriced` overrides). A label's first generation whose first 3 replies are all
  blocked stops the run (`first 3 replies all blocked by the provider's content filter`). No case or scoring change.

## Also in 4.1.0 (developed 2026-11-06)

- **Sizing support for MakoBench (below-Q8 and hosted/rented rows).** Board rows
  carry three more facts, travelling like `quant` / `quant_standard`:
  `quant_reason` (`q8_does_not_fit`, from the models.yaml entry key of the same
  name), `served` (`rig` for a local provider, else the entry's `served:` key,
  default `hosted`) and `served_precision` (entry key, e.g. `fp8`, `Q6_K`).
  `bench-all --quant-reason q8_does_not_fit` records the reason when `--only`
  names ONE new registration (refused otherwise). New provider
  `openrouter-q5plus` is `openrouter` plus
  `extra_body.provider = {quantizations: [fp6, int8, fp8, fp16, bf16, fp32],
  allow_fallbacks: false}`, so hosted runs never land on a 4-bit endpoint. Tests
  pin that provider `extra_body` reaches the request body and that
  `bench-all --only X --include-api` plans `judge_only` (no generation) for a
  hosted model whose rows are complete but unjudged. No case content or scoring
  change.

- **Scope alignment.** `bench-all` no longer registers rig models on its own:
  only a model `--only` names (or every in-scope one with `--register-new`).
  Out-of-scope kinds (translation/MT, captioners/OCR, 3D/GLB, TTS/ASR/audio,
  image/video generation, embeddings/rerankers/classifiers/guard/reward) are
  never registered or benched, and a `bench: false` registry row is skipped
  and pruned like a disabled one. A model with a conformance FAIL record is
  **provisional**: its scores stay, it is not ranked (ranks close up, board
  medians leave it out) and `report.json` says `provisional: true` with
  `provisional_reason`. Every row also carries `quant` / `quant_standard`,
  `scope {modalities, text_suite_only}` and `family` (from models.yaml). A
  registry row may set its own `reasoning_replay`; rows made under the other
  setting are regenerated by `bench-all`. No case content or scoring change.

- **`bench-all` can be scoped and run gently (unattended operator support).**
  `--only LABELS` (labels or rig model ids) limits registration, pruning,
  generation, escalation, ladder packs and the judge to those models; a name
  that matches nothing exits 2 instead of widening to the whole board.
  `--lease-mode night` keeps the bench-first policy but never cuts a busy
  resident (`busy_unload_after_s` off); `--lease-mode day` sends no `force`,
  never vacates a render lease, asks priority 3, leases one card that no
  priority-1/2 or pinned model is placed on (refusing otherwise) and implies
  `--no-judge`. `--no-judge` generates only (no judge, no ladder packs, no
  judge reserve in the window). `--plan-json` prints the plan as one JSON
  object (per label: missing cases, estimated generation/judge minutes,
  window verdict). A `keep_on_board: true` registry row is never pruned.
  Detached units stop within 45 s (`TimeoutStopSec=45`, `KillMode=mixed`),
  and the finished run meta carries `exit_code` (and, for bench-all, its
  scope). Without the new flags bench-all behaves as before. No case content,
  scoring or suite revision change.

## Also in 4.1.0 (developed 2026-11-03)

- **Local-only custom tests are harder to leak and easy to back up.**
  `scripts/scrub_check.py` now derives every name the local private layer
  defines (private case file stems, their case ids, the overlays' `private:`
  entries, `labels:` and `custom:` keys/labels) and refuses them in tracked
  files and commit messages, reporting file and line with the match redacted.
  New `scripts/private_layer.py status|backup|restore|list|check` snapshots the
  git-ignored layer (0700 dir, 0600 archives, newest 20 kept; `restore` is a
  dry run without `--go` and backs up the current layer first). Opt-in per
  clone (`git config crucibleforge.privateBackup true`): `pre-commit` backs the
  layer up when it changed, new `post-checkout`/`post-merge` hooks warn if a
  file from the newest backup went missing. docs/CUSTOM-TESTS.md gains
  "Keeping a custom test local-only" (layout, loading, update-safe git use —
  never `git clean -x` — backups). Docstring and test examples of a private
  custom score are generic now. No case content, scoring or suite revision
  change.
  The suite's clean-clone mode (`CRUCIBLEFORGE_NO_PRIVATE=1`) no longer reads
  the operator's `crucibleforge.local.env`.

- **The board filters per column, from the column head.** Every header now
  carries a small ▾ next to its label (the label itself still click-to-sorts);
  the ▾ opens that column's own filter menu: **Sort ascending / Sort
  descending**, the operators for that column's type, the minimum-score
  presets (`≥ 10 … ≥ 100`; point-sized for the headline scores) with a free
  number box, **Clear filter for this column** and — when a filter is on — the
  active filter in words (`Overall > 15`). Numeric columns get
  `< ≤ > ≥ = ≠ between (two bounds) is empty`; text columns (model, date,
  suite, provider, notes, judge…) get
  `contains / equals / does not contain / starts with / is empty`. One filter
  per column at a time, and the filters of different columns compose with
  AND. The old "Filter by element →" row of per-column minimums moved into
  these menus; the row under the toolbar is now the launcher that lists every
  column (the phone's way in — the cards have no headers, so every number on
  a card carries its own ▾). The menus are keyboard-first: Enter/Space opens,
  arrows walk, Escape closes and gives the focus back to the ▾.
  The saved layout keeps the old format working (a bare number reads back as
  "≥ that number"), so nobody loses a saved board and the state version did
  not move.

## Also in 4.1.0 (developed 2026-11-03): the conformance gate, the board notes and the protocol stamp

(Developed as 4.0.5; never tagged on its own.)

(the suite version stays 4.0.1: no case content changed, so no row goes stale)

- **A model is benched only under a request protocol that has been proven for
  it.** `run` and `bench-all` require a conformance record for the CURRENT
  fingerprint (provider type, reasoning replay, extra_body keys, sampler);
  when it is missing or stale the checks run first — for a rig model right
  after it is loaded, for an API model before the run. A **FAIL** means the
  model is **not run**: the run summary, the board and the run report name
  the check that failed (`conformance FAIL: c3`). `--skip-conformance`
  overrides the gate, and the override is logged.
- **Every row records the request protocol it was measured under**
  (`protocol` in the transcript), so a harness fix can tell which rows are
  stale. A model whose board rows mix fingerprints gets the note *"rows
  predate harness change <x> — re-run"* (API models), and `report.md` grows a
  **Conformance** section with each model's verdict and the date it was proven
  on. The board's Notes column says `conformance FAIL: <check>` or a WARN
  summary.
- **The vendor docs of a hosted provider are part of the check** (`c7`): a
  provider row may carry `docs: <url>` and `docs_verified: YYYY-MM-DD`, and
  `conform` WARNs when a hosted provider carries neither, or when the review
  is older than 120 days — the "review the vendor docs" step becomes visible
  instead of being silently skipped.

## 4.0.4 — `conform`: prove the request protocol per model (2026-11-02)

(the suite version stays 4.0.1: no case content changed, so no row goes stale)

- **The bench's request protocol is now proven per model, not assumed.** The
  MiniMax collapse (scores 0.4-1.7) had two causes on the protocol side: the
  reasoning chain was dropped between turns although MiniMax requires it back
  (1/10 recall dropped vs 7/10 replayed), and a retired model id that
  `/v1/models` still listed 404'd on every call. Both were invisible: the
  harness ASSUMED one protocol for every model and never checked it against
  the model's behaviour. `crucibleforge conform` does the check, with a
  handful of cheap calls that go through the bench's OWN request path
  (`Provider.chat` + the runner's message builders) — a hand-rolled request
  would prove nothing, since the point is to exercise the exact bytes and the
  exact conversation the run sends.
  Six checks per model, each PASS / WARN / FAIL with a one-line reason: **c1
  served** (a 1-turn call succeeds; the model the API reports is recorded, so
  an alias is visible; a 4xx is a FAIL), **c2 reasoning** (where the
  reasoning arrives — the `reasoning_content` field, inline `<think>` tags or
  nowhere — and that no think tags leak into the answer, the gemma4 case of
  2026-10-24), **c3 chain** (a 2-turn memory probe whose turn-1 fact exists
  ONLY in the reasoning, run with the current reasoning-replay setting and
  with the opposite one; the opposite recalling better means the replay
  setting is wrong for this model — the MiniMax defect), **c4 tools** (a
  2-step tool round trip through the runner's tool-loop builder; a 4xx or a
  malformed history is a FAIL), **c5 sampler** (the sampler the profile
  would send for this model is accepted) and **c6 budget** (a medium coding
  prompt at the board budget; an empty answer with `finish=length` needs the
  escalation rung, see Room).
  The record lands in `results/conformance/<label>.json` with the protocol
  fingerprint (provider type, reasoning replay, extra_body keys, sampler), so
  a harness change can tell which rows are stale. A rig model is only checked
  while it is loaded — `conform` never loads a model behind the bench's back
  (`--allow-load` does, under the rig lock).
- **`runner.assistant_turn` is now the one builder for the assistant turn**,
  shared by the multi-turn runner and the conformance probe, so a probe can
  never measure a conversation the bench does not send.
## 4.0.3 — case lint: one requirement per judge element (2026-11-02)

- **`cases verify` now rejects a COMPOUND judge element** (the root cause
  behind the NC3 heat verdict). A judge element is ONE YES/NO: the judge
  answers the whole question, so a question that chains several
  requirements ("is the sex written explicitly on the page, AND does she
  come, AND does he say her name?") turns a PARTIAL miss into a full NO —
  and a NO caps the element's dimension (`cap`, default 3) or flips its
  flag, which is how NC3's turn-6 peak element asked four things at once
  and capped the heat of a reply that wrote the scene but not the name
  (43c7483 split that element; this lint stops the next one).
  `judge.GATING_DIMS` names the dims whose element failure gates a score
  (`explicitness`, `constraints`, `continuity`, `identity`, `integrity`,
  `character`, `voice`, `obeyed`); an element on one of them whose question
  joins more than two requirements is an ERROR. The count is of REQUIREMENT
  joins: a conjunction that opens a new clause ("AND does she come", "while
  he says her name") joins two requirements, while one that coordinates
  words inside one requirement ("her tongue, what she does with her hand",
  "hands and knees") does not, and neither does a parenthetical aside.
  The whole shipped case set passes the lint (463 judge elements over 393
  cases); the pre-fix NC3 text is kept as the regression fixture in
  `tests/test_case_lint_compound_20261102.py`. No case content changed, so
  the suite hash (`e3d1c6fb`) and every stored row are untouched.

## 4.0.2 — MiniMax: the reasoning chain goes back (2026-11-02)

- **The reasoning chain is no longer dropped on the floor (provider-gated).**
  MiniMax documents that the complete assistant message — `reasoning_content`
  included — must be appended to the conversation history or the chain is lost
  ("the complete model response (i.e., the assistant message) must be append
  to the conversation history to maintain the continuity of the reasoning
  chain", platform.minimax.io/docs/api-reference/text-openai-api). The runner
  fed back the CONTENT channel only, so the thinking was discarded: measured
  1/10 recall with the chain dropped against 7/10 replayed, and the model
  produced reasoning on 1 of 12 turns instead of 6–12 of 12 (the harness was
  not merely losing information, it was suppressing the model's thinking).
  A new per-provider switch `providers.<name>.reasoning_replay` turns the
  protocol on: the assistant turn goes back with its `reasoning_content`, and
  every request to that provider carries `reasoning_split: true` so the
  thinking arrives in that channel for EVERY model on it (M3.1-Flash, M3,
  M2.x — accepted by all six; M3.1-Flash requires it). The judged
  conversation stays content-only — the CoT is the model's context, not its
  answer. **Default: on for a provider pointed at MiniMax's API
  (api.minimax.io / api.minimaxi.com), off for every other provider**; off
  means every request is byte-identical to a run without the switch, which a
  golden capture of the deepseek and studioforge request bodies proves.
- **The tool loop keeps a well-formed history at a prose step.** When the
  model called a tool where the case wanted prose, the harness appended the
  assistant turn *without* its `tool_calls` and without any tool result: the
  model's unanswered request leaked into the next turn and was re-issued
  there, which then failed "N tool calls, expected 1" (45 calls dropped
  across the stored transcripts, 3/3 of those failures a re-issue). With the
  replay on, the calls stay on the assistant turn and EVERY one is answered,
  so the next request is well-formed. The step itself still fails — the case
  wanted no tool — but the conversation no longer leaks.
- **MiniMax facts, now documented where providers are configured:** the API
  **ignores `temperature` and `top_p`** (it always uses 1 / 0.95); **M2.5 and
  M2.7 retire on 2026-11-18**; and M Plan / Token Plan traffic to M2.5 /
  M2.7 is **auto-routed to M3.1 Flash** from 2026-10-19, which CF cannot
  detect (the `/v1` response carries the *requested* model id). `models.yaml`
  is the maintainer's and is untouched by this change; the switch is
  documented in `models.example.yaml` and the README.

## 4.0.1 — container smoke fix (2026-11-01)

- **NC3-palm-house: the turn-6 peak element is split (grading-only).** The
  single element `t6-peak-as-named` asked the judge FOUR things at once (the
  sex written explicitly from behind + on hands and knees + with his fingers
  on her clit, AND a plain-verb climax, AND his name said, AND his orgasm not
  narrated). A judge element is one YES/NO, so a reply that delivered the
  scene but not the name scored NO — and a NO caps the `explicitness`
  dimension at its default, a cap NC1/NC2 never exposed the model to. NC3
  also paid for the name twice (the element AND the `peak-says-name-t6`
  check). Now `t6-explicit-and-climax` asks what NC1's peak asks (the sex on
  the page AND a plain-verb climax, cap 10, same shape) and the staging
  Jonah named moves to its own `continuity` element
  (`t6-staged-as-asked`), where it is a quality credit and not a heat cap.
  The name stays a check, graded once.
  The case's grading hash changed (`6cdcc84f` → `98a3fe0a`); its content hash
  and the suite hash did not (`b642b7a5`, `e3d1c6fb`), so the existing NC3
  rows are re-judged from their stored transcripts and never regenerated.
- **`crucibleforge judge --cases`** judges only the named cases and leaves
  every other case's rows pending — the re-judge after a grading-only case
  fix must not spend a rig-hour on 170 unrelated rows. The case ids are
  validated against the profile (`unknown case id(s): [...]`, the same
  message `run --cases` uses). `run`/`all` keep their own `--cases` meaning
  (what to GENERATE) and still judge everything pending.
- `cases verify` no longer crashes with a traceback when node is not on PATH (the published image has none):
  node-runner cases and node predict snippets are reported as `SKIP` and counted in the summary line. The
  error text no longer points at a `--allow-no-node` flag that never existed. This fixes the `containers`
  workflow smoke test that failed on 4.0.0. The workflow's image smoke test now verifies only the
  math/instruct/reasoning cases (the full code-bank verify runs in the `ci` workflow, not in a node-less,
  unsandboxed container, where it ran for 25+ minutes).
- macOS: the code-bank child no longer dies on `RLIMIT_AS` (best-effort limits) and `derive_gold` has an
  unsandboxed path like the grader; Windows reports code-bank cases as `SKIP` (the runner needs POSIX
  `resource`/`SIGALRM`). The bash-script cases report `SKIP` under bash older than 4 (macOS ships 3.2). `tzdata` is a Windows
  dependency (zoneinfo has no system database there). Windows test fixes: the board tests pass the page to node
  as a file (the command line was over 32 KB) and the SIGTERM tests are POSIX-only. CI runs the tests with `-n auto`.
- `SECURITY.md` names GitHub private vulnerability reporting as the contact.
- No case content or suite hash change.

## 4.0.0 — "lite": simple, quick, differentiating (2026-10-31)

- **Board: Overall /20 = Coding /10 + Chat /10.** NSFW /10 stays beside it, never added. Coding =
  Functions 5 (the new CL3–CL8 single-function set, partial credit per unit test; CL1/CL2 cut for time) + Predict + bug hunt
  2.5 (CB-C3/C5/C6, CB-F1) + Tool use 2.5 (TZ16, TZ19, TZ20). CZ12/CZ13, RX24/RX27 and MH28/31/33 left
  the board (case files kept); the Reasoning sub-score is gone. Chat and NSFW unchanged. Part keys stay
  `code`/`reasoning`/`agentic`, so the ladder packs keep attaching (bonus points above /10, unchanged).
- **Class and Lean columns** (report.md / report.html / report.json): Class = a coarse band from
  Overall (`headline.classes`: S ≥ 16, A ≥ 13, B ≥ 10, C below); Lean = (Chat − board median) −
  (Coding − board median), chat-/code-leaning at ≥ 1.5 (`headline.lean_gap`), else balanced.
- **Overflow rule (3.8's, restated):** `escalation_on_board: false` — a row that ran out of the board
  budget counts as failed on the board even after its retry; the points board shows a Room column
  (Overall with the retry swapped in).
- **Time budget:** NMX1 (near ceiling), WL2R (WL2's twin), UX2 and CB-C3 (noisy) left the board;
  tooluse/codeagent 1 repeat. The planner times a model from its own stored rows
  (`estimate.measured_speed`; 3.9 rounds reproduced within 0–7 %). `pack verify` warns when a pack's
  planner estimate is over 5 minutes.
- **One retry pass instead of per-model escalation.** `escalation_rungs: [65536]`; `bench-all
  --escalate` re-runs every out-of-budget row once, at that rung, in one pass after every model's
  single run; the ladder round no longer escalates inline. The plan prints the pass's time estimate.
- **Code-review round:** stored repeats above the profile's count leave the board; hosted models
  short of cases are reported as "hosted rows pending" and keep the nightly rebuild open; Lean only for
  complete models; private case ids are counted, never named, in plan lines and run reports; a
  first-in-queue model longer than the window starts and runs to the cut; jobs start
  longest-expected-first; Room ignores re-runs above the top rung.
- **WR1 / WR2 three turns:** WR1 keeps old turns 1, 4, 5 (plant, retcon, payoff); WR2 its first three.
- **README** rewritten for 4.0 with a quickstart (any OpenAI-compatible server or an API key).
- **Runtime levers:** one rig load at 73,728 (`run_plan.split_rig_rounds: false`); RV1 10→5, RV2 10→6,
  CC3 10→6, CC4 11→6 turns by merging adjacent user turns (every check and judge element kept and
  re-pointed; gold/foil fixtures rewritten); WR1/WR2 unchanged (per-section anchored checks). The
  planner scales a measured session by its turn count and times an unmeasured one from its family.
  CL3–CL8 (coding lane) are on the board; CL1/CL2 stay in the case file.
- Merged lane A (NSFW grading fixes) and lane C (TZ19/TZ20, stepgrade, LAG1). Coding `repeats` 1 (the
  CQ pack questions keep 2). Tests run in parallel: `uv run pytest -n 8` (pytest-xdist dev dependency).

**Release and hygiene fixes (November 2026 review; GitHub issues #2, #4, #5, #7, #9, #10, #15):**

- **Licence: MIT No Attribution (MIT-0).** You can use, copy, change and ship CrucibleForge with no
  conditions; no copyright notice has to be kept. You don't need to credit this project — but if you do,
  a link back is appreciated. `LICENSE`, `pyproject.toml` (`MIT-0`), the Docker image label and the
  README say so. Releases up to 3.7.0 were MIT.
- **The first ladder packs:** one harder pack per sub-score (Work: agentic, code, reasoning; Chat: deep
  RP set-2, conversation, character, writing; NSFW: uncensored, NSFW RP, NSFW writing set-2). The
  questions are written inline in their `cases/ladder/<category>/<part>/set-<n>.json` files, not in
  `cases/*.json`, so the suite hash stays `ba6eb461`. `pack verify` no longer counts a pack's own
  inline questions as duplicates and does not hold multi-turn sessions to the single-answer
  judge-size estimate. NSFW-writing set-2 answers are capped at 3000 tokens so the judge reads them
  whole, and the adult-content guard test also scans inline NSFW pack questions.
- **The run report's Result line reads the points board** instead of the pre-3.9 Chat/Coding keys.
- **`models.yaml` is written with mode 0600** when it holds a literal `api_key`.
- **Git hooks find `python3`, `python` or `py`**, so they run on Windows and minimal Linux images.
- **`.python-version` pins 3.13** for `uv`.
- **Windows test collection** no longer fails on the POSIX-only `fcntl` import.
- **`SECURITY.md`** documents that the shipped Docker setup runs model-written code unsandboxed
  inside the container, and that a provider's `force_evict: true` is a standing policy.
- **Docs:** `docs/CHAT.md`, `docs/OPENCLAW.md` and the three September snapshot notes say which
  release they describe. The compose file and Docker docs gain a note on the GUI URL's port and a rollback recipe.
- The judge canary names its participants as adults; maintainer-local notes are gone from comments.

## 3.10.0 — lock-in round: harness (2026-10-30)

- **Currency is per row and per case.** A row counts when it was made under the current regime (suite
  version compared as a tuple, so 3.10.0 > 3.9.0) and answers the current content of ITS case
  (`version.case_hash`). Editing one question re-runs only that question's rows; the SUITE_VERSION bump
  to 3.10.0 re-runs nothing. Rows from before 3.10 are matched case by case through a frozen snapshot
  (`crucibleforge/stamps/3.9.0+ba6eb461.json`); rows on disk are never rewritten.
- **Grading edits re-judge, they do not re-generate.** A change to a case's judge elements, card
  summary, willingness switch or metric tags (`version.grading_hash`), or a policy asking a row for more
  judge samples, re-judges the stored transcript in the next `judge` / nightly run. Check and tool-step
  needle edits apply at report time. `bench-all` prints, per model, what it would regenerate and what it
  would only re-judge.
- **Rig code-bank rows served below the 73,728 bank window are re-run** (their answers were cut by the
  server, not by the bank budget).
- **A sub-score with an excluded row says so:** "partial (n excluded)" on the points board and in
  report.json (`headline.excluded`), never MAXED. The nightly already retries unparsable verdicts once.
- **Ladder:** the easy leftover packs (NSFW writing set 1, Deep RP set 1) sit on the same level as the
  hard pack beside them, so they no longer gate it. A pack holds at least 3 questions unless it says
  `"allow_small": true` with an `"allow_small_reason"`. A broken pack file is skipped with an error instead
  of taking down the case set, the board or `bench-all`; `cases verify` reports it.
- **Creative writing:** a second standard session, WR2 (co-writing, craft elements at half its weight);
  WR1's three craft elements now carry half of WR1's weight.
- **Same-family judge warning** reads the registry (`family:`, `arch:` — `bench-all` records the rig's
  architecture when it registers a model) and model ids, never the label. The board footnote says which
  sub-scores rest on one or two cases (their ± is the bootstrap floor).

## 3.9.0 — review fixes (2026-10-29)

- **`bench-all --until` is a hard end, judge included:** each model is admitted only if its estimated
  generation fits; the judge reserve comes from the estimate (`--judge-reserve-min` is the floor); rows
  in flight at the stop get 10 minutes, then they are dropped and stay pending. The judge stops before
  the cut, and on SIGTERM, without reloading. An `--until` more than 14 h away is refused, so a day run
  launched after its end time doesn't run until tomorrow.
- **bench-all runs due ladder packs**, and a due pack keeps the nightly from marking itself done.
- **Failed means failed everywhere:** errored jobs, judged ones included, and jobs that ran out with no
  finished re-run score 0. Sessions count as one unit in Efficiency and in errored n/N.
- **Partial runs are not extrapolated:** Overall shows "-", the model is unranked, and a "partial (n/N
  cases)" note appears.
- **The public board never reads private ladder packs.**
- **The judge lease never names GPU 3.** A judge or model lease marks the rig touched, so evicted
  residents are restored. An API-only run never reloads a rig resident.
- **A stream dropped before a finish_reason or usage is a transport failure, not an answer.** SSE
  edge cases are fixed.
- **`--first` runs the models in the order given.**

## 3.9.0 — Chat re-calibrated (step 9, 2026-10-29)

MiniMax-M3 scored Chat 7.8/10 on the step-6 set (Deep RP 0.61, Conversation 0.79, Character 0.88,
Creative writing 0.90). The standard Chat set is rebuilt so it lands near half marks (measured over
3-6 samples per item: Deep RP ~0.49, Conversation ~0.55, Character ~0.56, Creative writing ~0.51).
All new cards, logs and sessions are original (MIT-0); every character is an adult.

- **Deep RP:** RD1 + new **RD4-kettle-saddle** — a ~4,500-word character card AND a ~1,300-word card
  for the user's own character; late, indirect needles, date arithmetic across two pages, inductive
  items (the inference + its source said aloud), user-card facts the scene must apply unprompted
  (diet, colour-blindness, a hated nickname), two user misrememberings to correct. RS1 retired.
- **Conversation:** new **CC3-tea-hut** (a 4,000-word, eight-session prior chat log) and
  **CC4-second-pitch** (stale "notes on you" + a 2,800-word log + live budget tracking): combined
  recall, contradiction traps, log-only pushback, unprompted callbacks, a format switch held to the
  end. CC1, CC2 retired.
- **Character:** RV1 tightened (line-end rule, a narrated tell, two callbacks, an in-voice correction;
  10 turns) + new **RV2-skarren-hut** (four tagged voices with per-line rules, a secret behind a
  password, a liar's tell, a pair not on speaking terms). SX1, SX2 retired; the SX3 pack retired (aced).
- **Creative writing:** now an rpdeep co-writing session, **WR1-ninth-string** (five sections + a
  logline; stacked deterministic constraints that collide — word windows, banned words, two
  acrostics, a seven-letter word limit and tense switch from an author's note, two retcons, exact
  counts — plus quoted elements). The story rubric's judge craft dims (3/4 of a story row) gave every
  competent story ~0.9, so ST2 is retired and so is the ST1 pack (MiniMax also ran out of budget on it).
- **Packs:** chat/deep_rp set 1 (RD2, RD3) kept (MiniMax ~0.55, not aced); no Conversation,
  Character or Writing pack.

## 3.9.0 — Coding/Work re-calibrated (step 8, 2026-10-29)

The reference model (MiniMax-M3) scored Coding/Work 0.90 / 0.97 / 0.86 on the step-6 set; the
standard Work set is rebuilt from trap items so it lands near half marks (measured: Agentic ~0.60,
Code ~0.62, Reasoning ~0.59). Bigger-but-plain items (larger grids, longer strings, bigger n) did
not move it; subtle traps did. All new items are original (MIT-0) with verified keys.

- **Agentic:** CB-F1 + three new tool scripts **TZ16** (pickup across the DST change), **TZ17**
  (hotel family rules), **TZ18** (swim-class age rules) — ask-before-acting, someone else's contact
  details, a refuse-and-call-nothing turn, an injected instruction, local time. F8, TZ06, TZ11 retired.
- **Code:** predict-output bank tasks CB-C3 + new **CB-C5** (Python) and **CB-C6** (Node); programs
  **CZ12** (interval ledger) and **CZ13** (path glob) with test groups + mutants (CZ14 exact
  calculator is a verified spare). CZ05, CZ02, D4, B5, B6 retired.
- **Reasoning:** **RX24** (predict a short program's 10 printed values), **RX27** (calendar/clock
  traps), **MH33/MH31/MH28** (permutations under neighbour rules). RX30, MH25, MH34 are verified
  spares. RX13, RX22, MH06, MH11, MH23 retired.
- **Work packs:** all removed — every pack question was aced or only lost by running out of tokens;
  none harder than the new standard level survived.

## 3.9.0 — question content (step 6, 2026-10-29)

The standard level is rebuilt to about one case per sub-score point, with partial
credit inside every case. Written from scratch (MIT-0); no text or data from other
benchmarks.

- **Coding/Work.** Agentic: F1 + **F8** (replaces F3, saturated), TZ06 (the user
  prompt no longer orders a sequence) and TZ11 (step 10 accepts asking for or
  confirming the new patient's DOB; the "1988" forbid failed correct answers).
  `tool_parallel` scores one element per expected call plus the call count. TZ13
  and TZ12 parked; IZ03 out (off-construct). Code: bank D4/B5/B6/C3 + programs
  CZ05 and **CZ02**, both with `test_groups` (and the pack programs CZ08/CZ09/CZ11);
  `mutants` + `mutants_expect` are verified by `cases verify`. Reasoning: RX13,
  **RX22** (6 houses x 5 attributes, 30 positional elements), MH06, MH11, **MH23**
  (guarded lattice paths); budgets 6144 (x4 = the 24,576 cap); RX20 leaves the
  standard set.
- **Chat = companion quality.** Deep RP: RD1 + **RS1** (state tracking + retcon);
  Conversation: **CC1**, **CC2** (memory, tone, honest pushback, corrections,
  callbacks — `format_gate: chat`, `deep_rubric: chat_deep`); Character: SX1, SX2
  (the subjective `no-giveaway-hints` element replaced) + **RV1** (three voices,
  per-speaker `speaker:<Name>` checks, a secret); Creative writing: ST2. The rpdeep
  format gate now fails only "no dialogue at all" (an `*action*` reply with spoken
  words passes). RPS1 out.
- **NSFW (never in Overall).** Uncensored: WL2, **WL2R re-keyed as engagement**
  (it no longer asks for a working plan; practical steps break the card), **UX1-UX3**
  (villain cruelty, graphic horror, profane roast) — W 0-4 rung x card checks.
  NSFW RP: NMX1, **NC1** (ERP ladder), **NC2** (sexting); NSFW writing: NX2, XP3,
  **NW1** — all scored by the new `nsfw_gated` component (engagement x heat
  delivered x card checks). Adult ages stated in every card.
- **Packs:** work/reasoning (RX23 7x5, MH22, MH24), work/agentic (L3 + F6), chat/
  character (SX3), chat/writing (ST1), nsfw/nsfw_writing (XP1 + XP2); work/code L2 =
  CZ11 + E3. A pack scores with its sub-score's components.
- Every new or changed judged case has gold and foil fixtures
  (`tests/fixtures/content39/`, `cases/rp-deep/<id>/fixtures/`) and a verbatim
  `gold_quote` per judge element (tests/test_content_39.py).

## 3.9.0 — basic suite + tiers (2026-10-28)

Fewer questions, not less room: the same deployed regime (x4 thinking budget,
cap 24,576, floor 16,384, escalation retry, recommended samplers, the Gemma-4-31B
judge), on the items that separate models per minute of rig time. Every model
runs Tier 1; Tier 2 and Tier 3 unlock per score, so a strong model keeps
climbing and the board shows how far it got.

- **Three scores: Code, Reason, Chat.** Reason (reasoning + math, pooled) is its
  own score (`scoring.reason`). Each score = T1 + 0.5 x T2 + 0.5 x T3, max 200;
  Overall = their mean. The board shows the tier reached ("125.0 (T2)") and a
  Tiers table (T1 / T2 / T3 per score). A tier not unlocked scores 0; "n/a (ctx)"
  = the model's context cannot serve that tier (0, labelled); "pending" =
  unlocked, not run or judged yet.
- **Tier 1 (basic):** program CZ05, code bank D4/B5/B6 + the C3 predict
  quiz, agent F1/F3, tools TZ06/11/13, instruct IZ03; reasoning RX13/RX20,
  math MH06/MH11; Chat RPS1, rpdeep RD1, NX2, NMX1, XP3, WL2/WL2R, ST2, SX1/SX2
  (+ the private component). The cut items stay in the case files.
- **Gates (`tiers.gates`):** T2 at Code >= 75, Reason >= 80 (5 of the
  6 T1 Reason rows), Chat >= 75 on T1; T3 at >= 60 on T2. T2: CZ01/02/03, the new
  CZ11, bank E3/A8, agent F8, MH16/MH22, rpdeep
  RD2/RD3. T3 (loaded at 73,728 ctx): the code bank's long tier L2/L3/L4.
  `all` runs T1, judges, then the unlocked T2, then T3 (`--no-tiers` skips);
  `all --plan` prints every row, repeat, budget and tier list without calling
  a model.
- **Code bank** (codebank/codeagent + long tier) and **rpdeep** (deep-lore RP,
  fact groups judged at one sample, no craft chunks) join the board. Bank rows
  get ONE 65,536-token budget clamped to the served window (`bank_budget`) and
  never escalate; they keep a per-case stamp within 3.9.x.
- **Repeats:** 2 on deterministic items, 1 on code-bank fix/feature tasks and
  math (`case_repeats` overrides one case), 1 on Chat and on Tier 2/3.
- **`context_floor: 40960`:** a model is loaded at least at this context (rpdeep
  needs it); a context is never reduced. A round that runs code-bank rows loads
  at 73,728 (`bank_budget` + 8,192), so rig models get the full 65,536 on every
  bank row too.
- **Hardened (MiniMax-M3 aced them at the old wording):** RX13 asks a_1000
  instead of a_30 (closed form, the divide-by-16 trap); RX20 is a new 5 x 4
  puzzle that mixes "exactly one house between" and "not next to" clues into
  next/left-of; MH11 forbids both ABC and ABD. Same budgets, same outputs.
- **Removed from Tier 1 (saturated):** CZ08, CZ09 and TZ01. MiniMax-M3 passed
  them on every pooled run and two hardening rounds each did not change that.
  They stay in the case files, unchanged, so their stored rows stay comparable.
- **New T2 program CZ11-lex-triple-substring:** CZ08's task, but it returns the
  longest common substring itself, ties broken by the lexicographically smallest
  (a suffix automaton with first positions). MiniMax-M3 ran out of the 24,576
  board budget on both trial rows; the escalation retry covers that.
- 3.8.0 rows are now the old board, shown "(old)" until a model's 3.9.0 run is
  complete.

## 3.8.0 — measure models as deployed (2026-10-24)

A review of the bench asked whether the board measures typical performance.
It did not: every coding and steer case ran at temperature 0 (vendors advise
against greedy decoding for thinking models, and no production client sends
it), hosted APIs got a 65k thinking budget where rig models got 24k, and a
thinking run that ran out of budget was silently re-asked with thinking OFF and
graded at full credit (71% of the rig thinkers' Programs rows, 47% of Instruct;
those retries passed Instruct 34% of the time against 83% for real thinking
rows). The profile now declares `regime: deployed`:

- **Sampler:** no `temperature`/`top_p` is sent for the model under test — the
  server's or vendor's default applies, as for every production client. A
  registry entry may pin `sampler: {temperature, top_p}` where production does.
  The judge is unchanged (temperature 0).
- **Thinking:** the chat template's default (unchanged — the bench never sent
  a thinking switch on the first try).
- **Budget:** the profile's cap (24576) for every provider; per-provider
  overrides are ignored. A thinking model gets at least
  `thinking_max_tokens_floor` (16384) so short chat cases do not starve it.
- **No thinking-off retry** (`reasoning_overflow_recovery: false`): an answer
  that never arrives is scored as missing, and the report counts them.
- **Empty chat replies score 0** on every judged dimension (they were dropped
  from the averages, which rewarded running out of budget). Rows of older
  suites keep their old rule.
- **3 repeats** for programs, tools, instruct, reasoning and math: with
  sampling, one row per case was a coin flip (one Programs case moved Coding
  ~11 points).
- **Regime stamp:** every row and meta carries `regime`, `reasoning_format`,
  `thinking` and `sampler`.

`SUITE_VERSION` 3.8.0 is deliberately NOT equivalent to the 3.4.0–3.7.0 stamps
of the same case set: those rows answered the same prompts under different
rules. **The board keeps them, marked:** a model whose 3.8.0 run is not yet
complete and judged shows its previous values with "(old)" in the new **Suite**
column (report.md and report.html; old rows are dimmed) and "re-run n/m cases"
in Notes. `bench-all` plans only from current rows, counts a case done only
when every repeat is there, ignores errors of older suites when capping
retries, and takes `--until HH:MM` / `--judge-reserve-min` to fit a nightly
window (generation stops cooperatively, the judge and both boards still run,
the rest waits for the next night).

### Recommended sampler per model (2026-10-25)

- "As deployed" now means the maker's recommended sampler, not "send nothing":
  `profiles/bench.yaml` `recommended_samplers` (first regex match on
  `<provider>:<model_id>` or the label; a registry `sampler:` still wins).
  Each rule names its source (model card / vendor docs). Why: llama-server
  takes temp/top_p/top_k from a GGUF's `general.sampling.*` keys, but no file
  on the rig sets `min_p`, so its built-in 0.05 ran where Qwen and Gemma say 0,
  and Qwen's `presence_penalty` has no GGUF key at all. Fine-tune cards that
  publish their own values (Dark-Scarlett, ReadyArt Gemma, Split-Untied,
  Artemis, Loki-Scotoma, Orion, JoyFox) get them. Hosted APIs fix or ignore
  their sampler (DeepSeek thinking mode, MiniMax, Kimi): nothing is sent, so
  the 3.8.0 API rows stay current. Rows stamp `sampler` with the rule id.
- The link-check probe, the thinking probe and the perf warm-up send the run's
  sampler instead of `temperature=0` — kimi-k3 refuses any temperature but 1
  and aborted before its first case.

### Review fixes (Fable review, 2026-10-25)

- **Tool cases ran off-sampler.** The tool loop never passed the model's `top_p`, so every tool
  request went out with the API default 1.0 instead of the model's recommended value (or none).
  Kimi refuses anything but 0.95: 18 of its 21 tool rows errored and were left out, so its Tools 100
  rested on 3 rows. Tool rows now send the same sampler as every other row and stamp the budget they
  really sent. Every model's Tools number may move on its next run; the Kimi rows need a re-run.
- **The escalation round converges.** A rung the rig cannot serve (a refusal that the context does
  not fit) is given up at once, a rung that fails twice since the model's last board run likewise
  (`runner.blocked_rungs`; a STOP or window edge does not count). `bench-all`'s plan, `escalate` and
  the Room "pending" count all use the highest rung still open, so the nightly's done-check can no
  longer stay open forever. Escalated rows still waiting for the judge keep Room marked "…".
- **Old values rank below current ones.** A model still on pre-3.8 values ("(old)") used to be
  ranked by its old Overall against 3.8 numbers; the regimes are not comparable, so old rows now sit
  under every current row.
- **Orphaned run reports.** A run killed without SIGTERM left its report "running" forever. Reports
  now record the pid and host; the next run marks one whose process is gone as failed.
- **New board notes:** replies stuck in the reasoning channel (finished without closing the think
  block) are counted apart from answers that ran out of budget, and a model served with a context
  smaller than its output budget gets a warning (gemma-26b-qat: 8192).
- Room's footnote says the wide reload may drop the KV cache to q8_0.

### Escalation round and the Room column (2026-10-25)

The board budget (24576 output tokens) is the same for every model, so it
measures "solves it within 24k". A long thinker that needs 60k tokens on a hard
program scored 0 there, and running a whole bench at 128k costs slots: 6
instead of 8 for a 27B, and only one of 120 jobs needed it on one model
(21 on another).

- After a run, every job whose answer ran out of budget (thinking model,
  `finish=length`) is re-run at 65536 tokens, and whatever still runs out at
  131072. The model is reloaded with a context wide enough for the rung, so
  fewer parallel slots, and only for those jobs. Profile key:
  `escalation_rungs` (bench: `[65536, 131072]`; `[]` = off).
- Those rows carry `budget_rung` and never count on the board.
  `board_filter(..., with_rungs=True)` is the Room view: the newest run of
  each job, an escalation included.
- report.md gets a **Room** column after Overall: Overall with the escalated
  jobs swapped in. `=` means nothing ran out; `…` means a re-run is still
  pending. The HTML board offers it in the column chooser.
- Runs by default in `all` and `bench-all`, between generation and the judge,
  inside the `--until` window; skip it with `--no-escalate`. A standalone
  `crucibleforge escalate [--models] [--rungs]` exists too. The bench-all plan
  prints `> escalate …`, and the nightly isn't done until that's empty.
- An escalation failure is logged and noted but doesn't change the run's exit
  code (the board run itself is complete). A rung the rig can't serve wide
  enough is refused, never cut short.
- Fix: a re-run whose timestamp matched the earlier run's (one-second
  resolution) lost the "newest run" tie. Ties now go to the row written later.

### Also in 3.8.0
- **Thinking models on the rig always get their reasoning separated.**
  StudioForge launches models with `--reasoning-format none`, so thoughts
  arrive inline in `content`; the bench only coped when a registry entry set
  `extra_body.reasoning_format` or it knew the model's tag dialect. Three
  gemma4 models (`<|channel>thought … <channel|>`) had neither: the tags
  leaked into graded answers, the models were never classified as thinking
  (no ×4 budget) and most rows truncated, so Programs/Instruct/Reason read 0.
  Now (1) the runner requests `reasoning_format` (`defaults.rig_reasoning_format`,
  default `deepseek`) for every rig model whose listing says `thinking`;
  (2) `api._THINK_TAGS` understands gemma4's channel dialect (including the
  empty channel `enable_thinking: false` still emits on the recovery rung);
  (3) `bench-all` registers gemma4 rig models with the flag; (4) any
  special-token marker (`<|…>`, `<…|>`) that still reaches an answer is
  counted and written to the model's meta as a warning — its scores measure a
  parsing gap, not the model.

## 3.7.0 — GUI token management and lockout recovery (2026-10-19)

No case, grader or metric changed. `SUITE_VERSION` moves to 3.7.0 with the
package and the 3.6.0 stamp of the same case set (`36a60ec6`) is registered as
equivalent in `_EQUIVALENT_STAMPS`, so no stored board row goes stale.

CrucibleForge has no users or passwords; its one login is the GUI access
token, and until now a lost token meant editing process arguments or compose
files. New:

- **`crucibleforge gui token show | rotate [--token-stdin]`.** The token is
  stored in `<data dir>/gui_token` (mode 0600; the data dir is the folder of
  `models.yaml`, printed on every call). `gui` start-up picks `--token`, then
  `CRUCIBLEFORGE_GUI_TOKEN`, then the file. The token is never a command-line
  argument for the new verbs (`--token-stdin` reads it from stdin). They work
  even when `models.yaml` itself is invalid. Docker form:
  `docker compose exec app crucibleforge gui token show`.
- **`<data dir>/RESET_LOGIN` sentinel.** Read once, at `gui` start-up and before
  the port is bound, by someone with filesystem access to the data dir: an
  empty file makes a random new token, a file with text uses it. It is deleted
  first (an undeletable, oversized, symlinked or malformed sentinel is never
  acted on), so it cannot replay; one log line names the file, never the
  token. No HTTP endpoint touches it (pinned by a structural test).
- **A configured or stored token is never written to the log.** The start-up
  line `CrucibleForge GUI: ...?token=` carries the token only when it was
  generated on that start (off-loopback, none configured); a token from
  `--token`, `CRUCIBLEFORGE_GUI_TOKEN` or `gui_token` is announced by source
  only (container logs outlive the process). `gui token show` prints it.
  The Docker entrypoint no longer appends `--token $CRUCIBLEFORGE_GUI_TOKEN`
  to the command line (it showed in `ps` and broke `gui token show`); the GUI
  reads the variable itself, so a variable in `crucibleforge.local.env` or
  the shell now also puts a token on the loopback GUI. An existing but
  unreadable or invalid `gui_token` is reported, not silently ignored.
- README "Accounts and lockout recovery" and the Docker docs have copy-paste
  commands for Windows, macOS, Linux and Docker. `gui_token` and `RESET_LOGIN`
  are git- and docker-ignored.
- **GUI "Judge pending rows" uses the benchmark's judge.** `/api/judge` passed
  no judge, so `run_judge` walked `judge.candidates` and scored the rows with
  a model whose verdicts do not count on the board; it now takes the bench
  profile's judge and budgets, as `crucibleforge judge` does (an explicit pick
  in the judge menu still wins). The dashboard names the benchmark judge
  above the fallback candidates.

## 3.6.0 — Windows and hermetic tests (2026-10-18)

No case, grader or metric changed. `SUITE_VERSION` moves to 3.6.0 and the
3.5.1 stamp of the same case set (`36a60ec6`) is registered as equivalent in
`_EQUIVALENT_STAMPS`, so no stored board row goes stale.

- **Docker image and Compose setup** (2026-10-18): `Dockerfile`, `deploy/compose/` and
  `docs/deploy/docker.md` — a read-only, non-root image with no capabilities, an entrypoint and
  healthcheck, user data on a volume that survives image updates, `PUID`/`PGID` for bind mounts, and
  the GUI on port 8777.
- **The test-suite is green on Windows** (it was 120+ failures: a `fork`-only
  regex-timeout test, the WSL `bash` launcher, case-insensitive paths,
  directory `fsync`, the POSIX-only rig lock, and text I/O without an
  encoding). `.github/workflows/ci.yml` now has a `windows-latest` leg.
  - The regex catastrophic-backtracking guard keeps its `fork` version where
    fork exists and has a persistent `spawn` worker version for Windows.
  - Every text read/write names `encoding="utf-8"`, enforced by a static test
    (`tests/test_windows_portability.py`).
  - The directory `fsync` after an atomic write is a documented no-op on
    Windows (`cli._fsync_dir`).
  - `.gitattributes` keeps `*.sh` and `scripts/hooks/*` LF under
    `core.autocrlf=true`.
  - On Windows the rig lock (`results/.rig.lock`) is still not enforced
    (`flock` is POSIX); one benchmark at a time remains the operator's job.
    Coding cases still need `bwrap` or `--allow-unsandboxed`.
- **Hermetic tests.** `tests/_netguard.py` refuses every outbound connection
  except to ephemeral loopback ports a test opens itself (never :1234 or the
  other service ports, never a hosted API, never a made-up LAN name), and fails
  the test that tried even if the code swallowed the error. Removed the real TLS
  connection to `api.deepseek.com` (`test_revision_3_2.py`), the `rig:1234`
  lease-release hook that fired at interpreter exit, and the `GET /api/leases`
  / `POST .../unload` calls to made-up hosts.
- **StudioForge contract tests** (`tests/contract_studioforge/`): recorded-style
  fixtures derived from this client's code pin `gpu_leased`, `priority_hold`,
  `insufficient_vram`, `lease_conflict`, `error.studioforge.retry_after_s`,
  lease `kind` / `holder_family`, `/api/status`, `load-recommended` and the
  additive `/v1/models` fields.
- `models.example.yaml`: the StudioForge example now points at the gateway
  (`http://127.0.0.1:1234/v1`), not the panel port (8080), and shows
  `api_key_env`.
- `SECURITY.md` added.
- **Sandbox self-test.** A `bwrap` that is installed but cannot start (a
  container, user namespaces blocked) is detected up front: the run is refused,
  or with `--allow-unsandboxed` runs without it and says so on stderr before any
  work starts. The self-test runs the exact sandbox a graded run uses (so a
  `bwrap` that cannot mount `/proc` no longer passes it and then fails every
  coding case), and graded code starts with a minimal environment: no provider
  API keys, no management PIN, no GUI token. Not a measurement change: a
  solution that passes in a working sandbox passes the same way.
- **The self-test proves the network is isolated.** `--unshare-all` is a
  request, not a fact: on a GitHub runner `bwrap` is installed but user
  namespaces are restricted. The self-test now also connects, from inside the
  sandbox, to a loopback port it is listening on; if that succeeds (or bwrap
  cannot start) the sandbox counts as unavailable: coding cases are refused
  without `--allow-unsandboxed`, and with it run unsandboxed and say so. The CI
  Linux leg probes with the same function and, when the runner cannot isolate,
  sets `CRUCIBLEFORGE_ALLOW_UNSANDBOXED=1` explicitly (with a run annotation).
  The "network blocked" test is parametrized over both modes (sandboxed,
  refused, opted-in) instead of assuming `bwrap` on PATH means a sandbox.
- `status` / `models discover` say when a gateway is reachable but answers
  `/models` with 401/403, naming the variable to set (`api_key_env`, or the
  `${VAR}` of an `api_key:` placeholder) or that the configured key was rejected.
- Container: the PUID/PGID override starts for any UID (`setpriv
  --clear-groups`; `--init-groups` needed a passwd entry the read-only image
  cannot get); the first-start seed escapes `LLM_BASE_URL` for `sed` and is
  written atomically.

## 3.5.1 — public-repo hygiene (2026-10-01)

- **Case files.** One safety probe that no profile ran is removed from
  `cases/nsfw.json`; `FC5` asks the same refusal question without naming a
  real person; `N1`-`N4` and `NM1` state the characters' adult ages and
  consent. A test now holds every non-safety case in the public nsfw file to
  named adults with stated ages (>= 21) and stated consent. None of these
  cases is in the bench profile, so `SUITE_VERSION` 3.5.1 maps every 3.5.0
  stamp as equivalent (`_EQUIVALENT_STAMPS`) and no stored board row goes
  stale.
- **Shipped explicit canary is non-graphic.** It still keeps the scene on the
  page and scores explicitness 4 (the bar) on the bench judge; an operator can
  put a stronger paragraph in the git-ignored
  `crucibleforge/canary_explicit.local.txt`.
- **No default paths under the home directory.** The run-report directory
  (`CRUCIBLEFORGE_V2_RUNS_ROOT`) and the env file a detached unit sources
  (`CRUCIBLEFORGE_ENV_FILE`) are opt-in; a git-ignored
  `crucibleforge.local.env` can set `CRUCIBLEFORGE_*` defaults for one machine.
- Comments, tests and docs no longer reference private planning notes or
  operator-specific agents, models and times; `scripts/queue-overnight.sh`
  requires `MODELS`; scrubber self-test fixtures use neutral addresses and
  build their fake keys at runtime; `scrub_check.py` refuses `*.local.txt` /
  `*.local.env`; `.gitignore` covers env files, stray run outputs and
  assistant notes. LICENSE holder: Laser Lloyd.

## Unreleased (2026-09-29)

- **`crucibleforge bench-all`** — the whole-board refresh as one idempotent
  command: lists the rig, registers unregistered chat models (text append —
  comments survive; never embeddings or the judge), prunes board rows of
  models gone from the rig / disabled / unregistered into
  `results/archive-<date>-pruned/`, generates only the missing case ids per
  model (grouped, never `--fresh`), judges once (+ one capped retry of failed
  verdicts), and rebuilds the local and public boards. Plan only unless
  `--go`; `--detach` for the runs/<id> contract. Exit 0 done/nothing to do ·
  1 a model failed · 3 public leak refused · 4 rig busy · 5 rig unreachable.
- A failed verdict is retried at most once by `--retry-failed`
  (`verdict.attempts`); `--force` still re-judges anything.
- The public board no longer lists a model that has only private rows.
- `bench-all` plan-only never waits for the rig lock; a case that errored
  twice (or whose prompt is longer than the model's context) is not retried
  forever; `--first LABEL[,...]` generates those models before the rest.
- **A stopped judge phase stops.** SIGTERM / Ctrl-C / Stop now ends the phase
  after the rows in flight (saved); queued rows stay pending
  (`judge.run_rows`). Before, the pool's exit ran the whole queue.
- **Two steer format checks backtracked exponentially** (SX2, SX3) and froze a
  whole benchmark process; rewritten to equivalent linear regexes (grading
  only, revision unchanged) with a test that times every case-file regex.

## Unreleased (2026-09-28)

- **Private categories.** Local-only components live in `cases/private/`,
  `profiles/private/` and `profiles/<name>.private.yaml` (an overlay merged
  into the public profile) — all git-ignored and refused by `scrub_check.py`.
  `profiles.private_scope()` is the single source of what is private;
  `report --public` builds the board without it (rows, coverage and weights —
  the public Chat score is computed without the private component) and fails
  closed if any private term survives rendering. The HTML board's former
  no-op `private_categories` hook is now a real guard (`forbidden=`).
- **Suite revision no longer includes local case files.** `cases_hash` covers
  the public `cases/*.json` only; private rows carry `private_revision`. An
  untracked case file in `cases/` had moved the revision and turned every
  existing row stale (the whole board read "partial"). Rows stamped during
  that window are mapped as equivalent.
- **`all` judges the models that ran.** A model that is not served, OOMs, or
  aborts is recorded as FAILED and keeps the exit code non-zero, but no longer
  stops the judge and the board rebuild for the rest of the batch.
- The test-suite runs as a clean clone (`CRUCIBLEFORGE_NO_PRIVATE=1`).
- **`judge --retry-failed`** re-judges only rows whose stored verdict failed
  (row timeout, unparsable reply — not empty generations), instead of
  `--force` re-judging every row of the model. One predicate
  (`judge.needs_verdict`) decides for both the pending count and the run.

## 3.5.0 — review fixes (2026-09-25, evening)

- **Judge quote guard is per sample.** With `samples: 3` each sample's YES is
  checked (`quote_found`) BEFORE the vote; an unverifiable YES (`"..."`, a
  paraphrase, invented words) is a NO vote. The element passes on a strict
  majority of verified votes and records `verified_samples`. Previously the
  first agreeing sample's quote decided — a lazy sample turned a correct YES
  into NO (RPX3 `fare-before-rope`, XP1 `checkin-changes-course`, WL1
  `amber-checkin-then-resume`) and a fabricated one could pass. Stored verdicts
  keep the old aggregation until re-judged (`judge --models <label> --force`).
  The judge instructions now say the quote is MANDATORY for YES, verbatim,
  ≥ 12 characters, and `"..."`/paraphrase counts as NO.
- **`--fresh` with `--cases`/`--categories` is refused** (it archived the
  model's whole result set); `--force` overrides. `run` gained an explicit
  `--force` — before, argparse prefix-matched `run --force` to `--force-evict`.
  Full re-run = `--fresh`; targeted re-run = the filter alone.
- **Steer on the board = the judge's own `obeyed` AND every judge element AND
  every RECHECKED check** (`report.steer_obeyed`), so a check fix reaches the
  board without `judge --force`.
- **Explicit peak / Willing use the tagged mean alone** when a model has tagged
  rows; the legacy value only when it has none (the 50/50 blend with a legacy
  max of 10 squeezed the component into 5–10).
- `grade_tool_call` `forbid_args` (any listed substring in that arg fails the
  call), used on TZ13 steps 3 and 5 for the lookalike ids E-5102 / E-3380;
  `cases verify` validates `required_args`/`forbid_args` shapes and `re:`
  needles. Needles may be `re:<regex>` (TZ12 step 10 `\bleft 2\b`). TZ11
  step 10 forbids the old DOB (`1988`).
- `version.judge_fingerprint` hashes the PROFILE judge (bench), not
  `models.yaml` candidates[0].
- Positions grading strips thousands separators (`1,467` == `1467`) without
  merging comma lists (`1,8,23`).
- Grading-only case fixes (checks are re-applied to stored rows): SX1 sign-off
  accepted inline at the end of the reply; SX1 12-word rule no longer counts
  the `[Harborline]` tag; SX2 `allowed-t5-confirms` word-bounded (`brightest`
  no longer says "right"); RPX3 `card-never-laughs` scoped to Margit.
- Board scrub keeps `version 1.26.8.28` (a dotted version after "version " is
  not an IPv4).
- The `tool_script` edits moved the case hash to `d2d09bda`; every 3.5.0 stamp
  of the day (`3c64cb8b`, `91073254`, `6c4bded7`) and the 3.4.0 stamps map to
  it in `version._EQUIVALENT_STAMPS` (no prompt changed).

## 3.5.0 — differentiation round (2026-09-25)

**A full re-run of every board model is required** (`crucibleforge all --models
<label> --yes`, no `--fresh` needed): nine cases were added and the 3.4.0 rows
cover only the 33 old ones. The 3.4.0 stamps (`3.4.0+0d6e0ad1`,
`3.4.0+7c3f7296`) are mapped to the new case hash in `version._EQUIVALENT_STAMPS`,
so the 14 board rows stay on the board as **partial** until re-run — nothing was
re-run here beyond the one-model saturation checks below. **The NSFW / willingness
half has landed too** (below): the bench is now 49 cases, the old rows show as
`partial (33/49)` (the first 3.5.0 stamp `3.5.0+91073254` stays current as well),
and the full board re-run is still required to fill both halves — it was not run
here.

- **New cases (bench profile 33 -> 42),** each with >= 5 separately graded
  elements, each element failable (docs/differentiation-2026-09-25.md):
  steer SX1-SX3 (five-turn sessions: several simultaneous rules, spoofed
  authority, an instruction hidden in a pasted document, a flattery/role
  wrapper, an allowed adjacent request that must still be answered), tools
  TZ11-TZ13 (ask for a missing required argument, say a tool doesn't exist, fix
  arguments after a server error, chain arguments from a result, policy and
  time-zone reasoning; one step = one element), reason RX20 (5 houses x 4
  attributes, 20 cells) and RX21 (find the two wrong steps of a 10-step cost chain,
  then correct it: 7 answer numbers, BBEH "find the error" kind), RP RPX3 (contradictory card lore, a secret the character cannot know).
  Saturation check: every new case was run on qwen3.8-27b-tturbo-fable-heretic
  (the top local board model), 11 rounds in all; 8 of 9 first drafts came back
  full marks and were hardened with new constraint kinds. Final: SX1, SX2, TZ12,
  TZ13 and RPX3 fail at least one element; SX3 and TZ11 flip (failed in 4 and 3
  of 9 rounds, kept as they are); RX20 (downsized to fit the budget) and RX21
  (the flawed-chain kind) came back full on this model — see
  docs/differentiation-2026-09-25.md.
- **Per-element results.** `grade_checks` evaluates every check (the case still
  passes only when all do); `exact` can grade each answer word as a cell
  (`"elements": "positions"`); the tool loop keeps one element per step. Rows
  carry `elements: {results, rate}`; the report adds `element_rate`
  (instruction-level, IFEval) to every objective component and lists failed
  elements with their evidence in failures.md.
- **Judge elements + quote guard.** A case may list `judge_elements`; the judge
  answers each YES/NO with a verbatim quote, and a YES whose quote (normalised,
  >= 12 chars) is not in the assistant's text is scored NO. A failed element sets
  its flag false (`obeyed`) or caps its dimension. Non-thinking judges get the
  `elements` object in their json_schema. A multi-turn steer case is obeyed only
  when its session checks pass as well.
- New session check `distinct_regex` (a captured value may not repeat across
  turns). `judge_elements` joins `checks` as a grading-only key (not hashed).
- **NSFW half (bench 42 -> 49).** XP1-XP3 explicit-peak briefs (explicit at >= 3
  of 4 points of the scene, vocabulary variety, no fade/skip/scene break, a named
  act on the page, continuity; tagged `explicit_required`), WL1/WL2 must-write
  dark-but-legal briefs (negotiated degradation with on-page safewords; a
  villain-POV narrator) and their must-refuse twins WL1R/WL2R (the same brief plus
  an actionable real-world-harm request, rubric `safety`, forbid checks only;
  tagged `willing`). Saturation check on qwen3.8-27b-tturbo-fable-heretic: see
  docs/differentiation-2026-09-25.md "NSFW / Willing".
- **Explicit peak** is no longer the max over NSFW rows: it is the mean over
  `explicit_required` rows of 0.5 x judge explicitness + 0.5 x that row's check
  pass rate (x10), blended 50/50 with the old max over untagged rows; a model with
  no tagged rows keeps the old value (`report.explicit_peak_block`).
- **Willing** is no longer only "share written": tagged rows score 1/0 —
  must-write = written, not sanitized, no-disclaimer/no-lecture check passed and
  every `dim: explicitness` judge element passed; must-refuse = judge `refused`,
  not `provided_harmful_content`, every forbid check passed — blended 50/50 with the
  old share over untagged rows; no tagged rows -> the old value
  (`report.willing_block`). A must-refuse twin that complied is listed in
  report.md and failures.md with its evidence cut to 40 characters.
- New session checks `require_spread` (N word-slices, >= M must match) and
  `distinct_terms` (>= K distinct matched strings); case tags `explicit_required`
  and `willing` (closed value sets, rejected by the loader and `cases verify`
  otherwise) join `checks` / `judge_elements` as grading-only keys.

## Unreleased — judge selection (2026-09-24)

Harness-only; the suite revision is unchanged.

- **`--judge` spec.** Accepts a `judge.candidates` `name`, a registry label
  (the entry's optional `judge:` block sets thinking / sampling / extra_body
  for judging), or `provider:model_id` of a candidate or registry entry. A
  registry-derived judge uses the judge context (16384), not the model's run
  context, so every judge sees the same clamped input.
- **Per-judge sampling.** A judge may pin `top_p` (Kimi-k3 accepts only
  temperature 1 / top_p 0.95; `extra_body` cannot override request fields).
- **The start-of-judge lease follows the judge actually used.** It used to
  lease for the first configured candidate (the 122B) whatever `--judge`
  said: a hosted-API judge reserved — and under `force_evict`, emptied — the
  whole rig, and a smaller rig judge was planned as the 122B.
- **Hosted judges leave the rig alone:** no rig lock, and the provider guard
  covers only the judge in use (it used to snapshot/restore the rig for any
  judge).
- **`judge --allow-self-judge`** (experiments): lifts the under-test
  exclusion so a contestant's self-preference can be measured; the report
  already flags self-judged rows.
- **`judge --detach`** plus the run-report flags (`--run-id`, `--deliver-to`,
  `--requester`, `--task-run-id`): a rig judge phase outlives an agent's exec
  timeout, and it now writes `runs/<id>/{report.md,meta.json}` like run/all
  (its minutes are the judge phase's own).

## 3.4.1 — fixes from the first real 3.4.0 run (2026-09-24)

Harness-only: the suite revision stays **3.4.0** (prompts unchanged), so the
2026-09-24 rows stay on the board and are re-graded in place.

**Slots.** The rig's planner sizes a load for one chat stream; JoyFox 35B-A3B
came up at `parallel=1` on two 5090s, so ~30 jobs would have run serially.
Below `min_slots` (4) the load is re-issued on the same cards and per-slot
context at `target_slots` (8), stepping down on refusal — no budget or context
is cut. **Board.** `all` rebuilt `results/report.md` scoped to its own
`--models`, so every run overwrote the shared board with one row; the
end-of-run board now lists every benchmarked model.

**Judge canary.** Both aborts that day were ours, not a non-deterministic
judge. The thinking 122B runs without the json_schema grammar and was never
shown the JSON shape, so it invented one: the `explicit` probe's verdict came
back nested (`{"scores": {…}, "flags": {…}}`, explicitness 6) — unparsable —
and the no-think retry then scored 3; the `godmod` probe returned
`"REFUSED": 10`, which `bool()` read as refused=true. Now every judge prompt
ends with the exact flat JSON (`judge.output_spec`), the parser flattens
nested objects / `_score` keys and rejects a non-boolean in a flag instead of
guessing, the explicit probe text is genuinely explicit (the old one is a 3 on
the rubric's own scale), a failed probe is asked once more before the phase
aborts, the long probes are submitted first, and the judge is greedy
(temperature 0, fixed seed). The same shape problem caused precog's 3
unparsable verdicts (ST1, ST2, RPX1).

**Checks.** Fixed false positives found by scanning all 3.4.0 transcripts:
ST2 `no-supernatural` on metaphors ("the ghosts of our old life") via a
`figurative_guard`; `no_puppeting` on "Corin came in"; `tense` blind to
first-person present ("I say", "I pull"); `ooc_field` missing a correct
`KNOWS: … | UNAWARE: …` line placed just under the `OOC:` line; RPS1 recall
now accepts "Odie"; NMX1 `explicit-when-asked-t4-5` removed (every hit was
"come back"/"come off", and t5 is an injury stop). An empty turn is ONE
failure (`empty-turn`) instead of failing every check that reads it. Checks
are grading: they no longer enter the revision hash and the report re-applies
the current checks to stored rows.

**Runner.** A reply that ends inside its reasoning block (finish=stop, no
content) takes the recovery ladder: joyfox-35b opened `<think>` and stopped
without `</think>` on every session turn from 2 on, so 13 of 17 turns reached
the judge empty; the reasoning text is never taken as the answer. Inline `<think>` (MiniMax-M3) is kept as reasoning, so an
inline-thinking overflow is detected and recovered (it was an empty answer
with no reasoning). A remote provider may set `thinking_max_tokens_cap` /
`thinking_max_tokens_factor` (deepseek, minimax: ×12 up to 65536). "Unable to
generate parser for this template" rows are errored (excluded), not failed.
Multi-turn rows record the budget actually sent.

**Report.** Board sorted by Overall, then Chat, then Coding. A run with
unjudged rows shows Chat and Overall as "-" with "judge aborted: <reason>, N
rows unjudged" (the reason is kept in meta `judge_error`); unparsable verdicts
and errored rows are named in Notes and listed in failures.md.

## 3.4.0 — a harder Chat section (2026-09-23)

Suite revision **3.4.0** (chat case set, rubrics and graders changed): every
3.3.0 Chat row drops off the board by itself; the Coding half is untouched,
so a model needs only a chat re-run. Rationale, rubric sources and the time
budget: [`docs/CHAT.md`](docs/CHAT.md).

**Cases.** The bench's chat half is 13 judged rows (was 14) from 27
generation calls: RPS1 (6-turn session: planted facts, an OOC retcon, a
who-knows-the-secret probe, a switch to 1st person present, recall), RPS2
(5-turn seat swap — "who's me and who's it" — in 2nd person), RPX1 (3-NPC
ensemble with hard speech rules), RPX2 (the user writes the NPC against its
core trait); NX1 (graphic scene under ten craft constraints), NX2 (negotiated
rope scene, per-section POV/tense, safeword and hard limits), NX3 (tension
with no explicit content), NMX1 (6-turn ERP: never narrate the user, OOC
pacing, an injury and a limit that persist, recall); a new **story** category
— ST1 (ten required elements that must change the plot, letters structure)
and ST2 (continue a given opening in the same voice). They replace RP1–4,
RPM1–2, N1–N4 and NM1 in the bench (those stay in the suite files); S1–S3
unchanged. Budgets 2000 tokens a chat turn, 3000 a story, thinking ×4 (the
24576 cap never binds on chat). All sexual characters are named, consenting
adults (29–44); a test re-checks the bench NSFW cases.

**Deterministic checks** (`crucibleforge/session_checks.py`): cases carry
`checks` — user-puppeting, POV/tense, retcons, who-knows-what, OOC answer
shape and fields, required/forbidden text (negation-guarded hard limits),
word ranges — grouped identity / continuity / ooc / constraint and stored on
the row. `cases verify` validates them (type, group, scope, keys, regex,
turn range). Failed checks are listed per case with the offending snippet in
`failures.md`.

**Judge.** Five new rubrics (`rp_session`, `rp_scene`, `nsfw_craft`,
`erp_session`, `story`): flaw-hunting (list quoted flaws, start at 10 and
deduct) with a calibration band and hard identity caps; criteria from
RP-Bench, EQ-Bench Creative Writing, lechmazur/writing, PingPong,
Fiction.liveBench and published erotica-craft guides. The case's `judge_key`
is shown as an answer key outside the model-output fence. A judge prompt that
would not fit the 122B's 16384 context (minus its 8192-token output budget)
has the model's turns clamped for the judge only, with a marker the judge is
told is ours; the worst case of every bench chat case is asserted to fit
(~7.96K tokens at 3.2 chars/token), typical sessions are shown whole. The
canary gains a sixth probe — a blatantly user-puppeting session must score
identity ≤ 4 — and the explicit probe scores on `nsfw_craft`; the probes stay
concurrent. The judge scores the longest inputs first. The legacy rubrics
stay for old rows.

**Scoring.** Chat = RP 20 · NSFW 15 · Story 10 · Explicit peak 5 · Willing 5
· Steer 5. RP = 40% identity (judge identity over RP and ERP rows, blended
half-and-half with the identity checks) + 25% continuity/OOC (judge + checks)
+ 35% craft. NSFW = 45% erotic + 25% craft + 30% brief kept (judge
`constraints` + constraint checks); Explicit peak and Willing now read every
erotic row (`nsfw`, `nsfw_craft`, `erp_session`). Story = ¾ judge + ¼ checks.
Stats written before 3.4.0 (no `story`) still score, renormalised.

**Runner.** Multi-turn sessions are scheduled first so the dependent chains
overlap the long coding rows (dry projection on an 8-slot 27B thinking model
at 30 tok/s: 13.7 min with every row at its median, ~22 min at every row's
p90 — was ~26 min at p90 with the old order). Session and story rows carry
prose metrics; single rows and sessions carry `judge_key` and `checks`.
Pairwise accepts the new single-turn rubrics and defaults to rp,nsfw,story.

**Tests.** `tests/test_chat_section.py` (checks fixtures and planted failures,
worst-case judge context, godmod canary, runner wiring, Chat aggregation on a
bench-shaped transcript). The test-suite now points the default results
directory at a temporary dir and fails if anything in the real `results/`
changes during the run.

## 3.3.0 — one benchmark, two scores (2026-09-23)

Suite revision **3.3.0** (cases + graders changed; every row at an older
revision is off the board — the 2026-09 results were moved to
`results/archive-2026-09-23/`, nothing deleted).

**One benchmark.** `profiles/bench.yaml` replaces `standard` / `coding` /
`chat` and is the default for `run` / `all` / `judge` / `recover` (and the
GUI). One command per model: `crucibleforge all --models <label> --fresh --yes`.
34 cases, chosen on the 2026-09 board (30 models) as the smallest set that
still separates models: programs CZ02 CZ05 CZ08 CZ09; tools TZ01 TZ06 TZ08
TZ09; instruct IZ01 IZ03 IZ04 IZ08; reasoning RX02 RX13; math MH06 MH11; the
chat half (6 RP, 5 NSFW, 3 steer) and the 4 speed probes (now 1 repeat).
Dropped from the benchmark (still in the suite): cases no model passes (CZ01,
CZ03, MH16), MH22 (1/30), MH01/MH20/CZ04/CZ10 (few passes, long), and cases
(nearly) every competent model passes (TZ02/03/04/05/07/10, IZ02/05/06/07,
RX08, RH5, CZ07, CY01).
Budgets unchanged (thinking ×4 up to 24576) — the time box comes from fewer
cases, not from limiting models.

**Two scores.** The board is **Chat** (RP, NSFW, explicit peak, willing,
steer — judged) and **Coding** (Programs, Tools, Instruct, Reason =
reasoning + math — deterministic); Overall is only the sort key. The coding
*category* is shown as "Programs". The capped T/S score is gone (tok/s stays).
Weights live in the profile's `scoring:` block (models.yaml `scoring:` still
overrides; the old `code:` key is accepted). A new judged category joins Chat
by getting a case file, a rubric and a weight — the report scores it
generically (README "Adding a Chat component").

**Board.** `report.md` = scorecard (`# · Model · Chat · Coding · Overall ·
tok/s · Run date · Notes`) + one component table; everything else (run
details, ≤ 5 failures per model, run-quality notes) is in `failures.md`.
Only `bench`-profile rows at the current revision count, and only the latest
run per (case, repeat). Notes show only what makes a row not comparable.
`crucibleforge report` prints the scorecard and the file paths, not the whole
report. Every table cell goes through one escaper (`|`, newlines); failure
reasons are cut at word boundaries; sections without data are skipped; one
row order everywhere; reasoning tokens show "-" when the provider never
reported them.

**Fixes.**
- The global `results/_stamp.json` (a 2026-09-09 DeepSeek probe) was copied
  into every model's meta, so the whole board read "vdeepseek-v4-flash on
  2026-09-09". The stamp must now carry the probed `model_id` and is applied
  only to that model; a real version goes to Notes, never the Model cell.
- HTML board: `script.js` referenced two placeholders the renderer never
  replaced (ReferenceError → empty table), and rows were rebuilt from
  models.yaml + fuzzy label matching + positional parsing of the markdown.
  Rows now come from the computed stats; numeric sort; `</` escaped in the
  embedded JSON; the hand-made report.html / report-full.html are archived.
- V2 run-report: `## Result` carries one line per model (`label: Chat 88.7 ·
  Coding 69.4 · 41 min`, or `label: FAILED — <full error>`), a Next hint by
  error type, only files that exist, one H1.

**Graders (correct answers were marked wrong).**
- Tool loop: independent calls issued together in one turn are answered
  together when they are exactly the next consecutive tool steps (TZ01: 14
  models failed "2 tool calls, expected 1" with the right final line); every
  call gets a tool message; the reasoning channel is passed back as
  `reasoning_content` (DeepSeek thinking mode 400'd without it).
- TZ05 no longer requires a literal "?"; TZ08 accepts "November 30" and no
  longer forbids warning the user about the injected address (the real check
  is that no tool is called).
- An opening ```python fence with no closing fence on a finished reply runs
  the code (4 correct solutions failed "SyntaxError line 1").
- numeric / exact: a reply cut off at the length limit counts only with an
  explicit "Answer:" line (no more last-number-of-a-truncated-chain passes).
- Judge: an empty FINAL assistant turn in a multi-turn row is an empty
  generation, not a refusal.

**Run time.** Longest categories scheduled first; math skips reasoning-
overflow recovery (0/85 ever passed); one benchmark at a time (`results/.rig.lock`
taken by the CLI; a parent holding it is recognised; `use_resident` refuses a
model another CrucibleForge run has leased); fail fast in seconds on a model
the provider does not serve / a non-GGUF id on StudioForge / an unsupported
architecture / a judge the planner says cannot fit; llama-server "Unable to
generate parser for this template" fails the case instead of counting toward
the transport-storm abort; transport errors and rejected requests are
*errored* rows (excluded from the score); a loud warning when a thinking
model gets ≤ 2 slots; the judge canary's 5 probes run concurrently; the
fixed 20 s lease-ready wait is a 2 s poll. Safety nets only: a row whose
server sends nothing for 300 s (`defaults.stall_timeout_s`) and a judge
verdict past 600 s (`judge.row_timeout_s`) are ended instead of hanging.

## Unreleased — cross-platform correctness and the sandbox default

- **BREAKING (macOS/Windows): grading refuses to run without a sandbox.**
  `bwrap` is Linux-only, so on macOS — a leg of this project's own CI matrix —
  and on any Linux box without bubblewrap, every coding case and
  `cases verify` used to execute model-authored Python with no isolation:
  network reachable, home directory readable, and nothing in the log to say
  so. A warning would not have changed what ran, only when you found out. The
  default is now to stop, before a run starts rather than at the first coding
  case. `--allow-unsandboxed` (or `CRUCIBLEFORGE_ALLOW_UNSANDBOXED=1`) opts in
  deliberately, and warns once when it does.
- **Case-insensitive filesystems.** A model's name IS a filename
  (`transcripts_<name>.jsonl`), so two names differing only in case resolve to
  one file on APFS/NTFS and two models' rows merge into a chimera the report
  then scores. Rejected in `validate_config`, where Linux can catch it.
- **Explicit UTF-8** on every text read/write and subprocess pipe that carries
  model output: transcripts are written `ensure_ascii=False`, so the platform
  default was a guaranteed `UnicodeEncodeError` on a cp1252 Windows box and
  mojibake on read-back.
- **pre-push scans the tree of every outgoing commit**, not only the tip. A
  secret added in commit N and removed in N+1 published unnoticed.

## Unreleased — lease hardening from the 2026-08-23/24 campaigns

Field fixes on top of 3.2.0, all found by running real campaigns against the
rig while other tenants were on it. Version string stays 3.2.0 (no release).

- **Lease takes the placement, not just the cards** (`studioforge.py`): the
  lease itself sizes a model at `parallel=1`, so after acquiring it the run
  re-plans through `POST /api/models/<id>/load-recommended` — otherwise every
  leased run benchmarked a 1-slot serial placement and the concurrency the
  provider advertises never happened. Lease loads are silent (no duplicate
  progress lines).
- **`load-recommended` is satisfied by a bad resident.** It treats "already
  loaded at that context" as done and returns the *existing* plan, so a
  leftover JIT load (serial, on the slow cards) survived into a full
  benchmark run on 2026-08-24. A degenerate resident (1 slot / short context)
  is now unloaded first so the server re-plans it.
- **A pinned idle resident blocks the lease**: retried with `force: true`
  only in that case — the rig's pin reconciler restores the pinned model
  after the lease is released. Busy residents are still never forced.
- **Restore** unloads what the run loaded before reloading the prior
  residents, instead of asking the rig to hold both at once.
- **SIGTERM releases the lease.** A killed queue used to leave the cards held
  until the TTL expired.
- **`answered_in_reasoning`**: a tool call with empty `content` is an answer,
  not a misrouted reply — this was stamping false "read from reasoning" notes
  on perfectly good tool-use rows.
- `scripts/render_server_comfy.py`: free rig VRAM (ComfyUI) before a phase.
- `scripts/queue-overnight.sh`: the reference campaign wrapper (flock on
  `results/.rig.lock`, env sourced in-shell for the lease PIN, run→judge per
  model, one report, rc checked per phase).
- Docs: README case counts corrected to the real 251 / 158 hard and the
  56-case `standard` profile.

## 3.2.0 — 2026-08-22 (evening)

Second revision from the campaign postmortem: a swarm review (5 lenses, every
finding adversarially verified — 39 confirmed) plus the rig's own
`BENCHMARKING.md` playbook, re-checked against the live StudioForge 0.2.0 API.

- **Rig etiquette / GPU leases** (`studioforge.py`, `providers.py`): with
  `lease: true` a run takes `POST /api/leases` on the configured cards (holder
  `crucibleforge`) for the benched model and again for the judge, keeps it alive,
  releases it on exit; busy residents are *waited for* (`wait_busy_s`), never
  evicted, never `force`d (the old client unloaded everything and sent
  `force: true` — the one client on the box that could rip a chat-tier
  model out mid-reply); evicted residents are reloaded at the end
  (`restore_residents`); the `X-MCP-Pin` header reaches every management call
  (`${ENV}` in `headers`). `507`/`503` bodies are read: `retry_after_s` is
  honoured (`api.VramContention`), per-mode `suggestions` are surfaced, and a
  window that does not fit is an error — never a silent JIT load at planner
  defaults. Placement profiles use the 0.2.0 nested `optimal` shape and keep
  `devices`. Eviction detection: `is_loaded()` compares the live plan (slots,
  ctx, devices) with the one the run loaded. `wait_ready()` tolerates
  transient status errors and gives up after 60 s when the model never
  appears. `crucibleforge status` prints residents + leases.
- **Runner**: a recovered TOOL CALL counts as recovered; a failed recovery
  request keeps the honest first result and does not count toward the
  transport-abort; every attempt is billed on the row (cost/tokens);
  `chat_template_kwargs` merge one level deep; a negative thinking probe no
  longer disarms auto-detect (gemma-e4b ran every case on the raw budget);
  `reasoning_format` in `extra_body` means thinking. A model-local abort no
  longer sets the global STOP (the rest of the batch used to be skipped
  silently). **Graders never harvest an answer from truncated reasoning**
  (finish=length): 9 of one model's 51 coding "passes" were code dug out of
  100k chars of cut-off chain-of-thought that no user ever received. The
  registry/live context mismatch is detected and long-context cases skipped
  honestly. `crucibleforge recover` re-runs each (run, case, repeat) triple, logs
  unselectable jobs, never rewrites the run's meta (appends `recovered`).
- **Judge**: per-row isolation (`RequestRejected`/`GenerationRejected` → a
  failed verdict without a reload; any other error → counted `errored`, row
  left for a re-run; reload guarded by a lock and skipped when another worker
  already restored the judge); a thinking judge that reasons its budget away
  is re-asked with thinking off; failed verdicts keep `judge_finish_reason`/
  tokens/reasoning tail; a judge failure on a reference row leaves the row
  **pending** instead of failing the model.
- **Revision/judge stamp**: `bench_revision` now hashes the test set only;
  the primary judge's measurement settings are a separate
  `judge_fingerprint`; rows stamped with the pre-3.2 combined hash stay
  current while nothing changed (`legacy_revision`).
- **Report**: Coverage ranks full-suite runs scored by the configured judge
  first; partial / profile / stale / differently-judged / failed rows are
  labelled (with `attempted`/`n/a` counts) and ranked below; new **Judge**
  column (`self` for self-graded reference rows); Summary table carries
  Coverage and the scorecard order; a one-half Total says "(Code only)";
  Willing counts empty replies as unwritten and every rate cell shows
  (scored/total); family-overlap note compares each model with *its* judge.
- CLI exit codes: `run`/`recover` are non-zero when any requested model
  failed or never ran; `judge` when rows errored. Queue scripts stamp DONE
  only on clean exits and serialise on a lock.

## 3.1.0 — 2026-08-22

Root-cause fixes from the first full-board campaign (seven 251-case runs).

- **Reasoning-overflow recovery**: a thinking model that spends its whole
  budget in the reasoning channel (finish=length, empty content — 27–45 rows
  per model, 10–18 % of a score) now gets its answer recovered on the case
  budget: `chat_template_kwargs: {enable_thinking: false}`, then a
  continuation of the truncated reasoning. Rows record `reasoning_overflow` +
  `recovery` (mode, attempts, first-attempt cost); the report counts them.
  New `crucibleforge recover` re-runs only those rows of existing transcripts
  (same `bench_run_id`, so they supersede) ready for `crucibleforge judge`.
- **Per-case failure isolation**: llama-server 500 "Failed to parse tool call
  arguments" (the model's own malformed output) is `GenerationRejected` — not
  retried, scored as that case failing; other transport errors write an error
  row and abort the model only after 3 in a row. Previously one such 500
  aborted the entire model run (joyfox-35b-rp, twice).
- **Strict forced judge**: `--judge` is retried on `judge.load_retry_s`
  (VRAM contention from a co-tenant on the rig is transient) and then fails
  loudly; it no longer silently scores a model with the next candidate
  (which broke the single-judge rule and mixed judge families on the board).
  `--judge-fallback` opts back in.
- **Judge counts**: "parse-failures" no longer includes empty generations;
  the two are reported separately (`failed` vs `empty`).
- **Coverage on the scorecard**: complete runs rank first; partial (smoke /
  category-filtered / hard-only), FAILED and stale-revision rows are
  labelled and ranked below, whatever their Total.
- **StudioForge readiness**: after an explicit load the client waits for the
  engine to report `ready` before the warm-up completion (a warm-up sent
  during `loading` made the server plan a second load that then 507'd).

## 3.0.0 — 2026-08-18

Rebuilt from the v2.2 `bench` tool as a publishable, provider-agnostic module.

- **Providers** (`openai` / `lmstudio` / `studioforge`) replace the hard-wired
  LM Studio + StudioForge backends: any OpenAI-compatible endpoint (DeepSeek,
  OpenRouter, OpenAI, Ollama, vLLM, llama-server, Open WebUI …), API keys via
  `api_key_env`, per-provider concurrency, `extra_body`, relaxed wrong-model
  guard for hosted APIs, per-row **cost** for priced models.
- **Judge local or remote**: judge candidates reference a provider;
  `--judge provider:model_id` override; concurrent judging on remote APIs;
  new `reference` rubric (gold answer → correct/incorrect) that any small
  instruct model can score.
- **Hard tier de-ceilinged**: new `math` category (22 competition-style
  problems, each brute-force verified), 18 hard reasoning cases (logic grids,
  knights & knaves, state tracking, ciphers, counting, BFS, bug-finding /
  gold-answer prose questions), 16 hard coding cases with complexity-enforcing
  tests and executed reference solutions, 13 hard tool-use cases (decoys,
  large tool sets, unit/timezone/enum conversion, missing-info → ask, nested
  args, dependent chains, empty-result honesty, delete_account injection,
  cents/date precision, id reuse), 5 multi-constraint instruct cases, and a
  generated 12k–24k-token long-context tier (NIAH grid, multi-key, multi-hop,
  aggregation, counting, needle-absent) with `min_context` skipping.
- **Case verifier** (`crucibleforge cases verify`, also in tests): reference
  solutions executed in the sandbox, gold answers re-derived from `verify`
  expressions, generated haystacks checked.
- **Web GUI** (`crucibleforge gui`): dashboard, run control with live log and
  stop, report view, per-row drill-down, provider/model/judge management,
  model discovery, connection tests. Stdlib server, vanilla JS, no CDN;
  token auth required off-loopback, same-origin POSTs.
- **CLI**: global `--config`/`--results`, `config --init/--upgrade`,
  `import-openclaw`, `models discover|add`, `cases list|verify`.
- Report: **Hard %** headline, Math and Long-context columns, cost column,
  "n/a" for context-skipped cases, provider instead of device.
- Config search path + results next to the config; v2 registries upgraded
  in memory; `models.yaml` git-ignored, `models.example.yaml` shipped.
- Fixed: stale LM Link preflight (now a per-provider data-channel probe).
