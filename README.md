# CrucibleForge / MakoBench

A benchmark harness that tests language models, hosted or on your own hardware, on coding and conversation tasks, and gives each one a score out of 20 with the cost of the run.

[![CI](https://github.com/LaserLloyd/CrucibleForge/actions/workflows/ci.yml/badge.svg)](https://github.com/LaserLloyd/CrucibleForge/actions/workflows/ci.yml)
[![License: MIT-0](https://img.shields.io/badge/License-MIT--0-green.svg)](LICENSE)

<p align="center"><img src="docs/images/how-it-works.svg" alt="How MakoBench works: the same questions for every model, your model answers, the answers are checked by code and one local judge, scores with a range, the board" width="560"></p>

MakoBench 4.5 is the test; CrucibleForge is the engine that runs it. It is the engine behind the public [MakoBench board](https://www.laserlloyd.com/makobench/). <!-- scrub-ok: public project/site URL, deliberate -->
Current suite: **4.5.2** (`SUITE_VERSION` in `crucibleforge/version.py`), profile `bench45`.

## Why CrucibleForge

- You can find out how a model does at writing code and holding a conversation before you build on it, for a few dollars.
- A model you run yourself and a model you rent are asked the same questions, so their scores can be compared.
- You see what a run cost, and a run stops spending at about twice its estimate.
- Scores come with a range, and two models that cannot be told apart share a place instead of being ranked apart.

## Features

**Same test for local and hosted models.** Every model gets the same fixed questions, the same output budgets and its maker's recommended sampler. Point it at a local server (llama-server, Ollama, vLLM, LM Studio) or a hosted OpenAI-compatible API.

**Code checked by code, the rest by a judge you run.** Code is run in a sandbox and compared with keys written in advance. Only what code cannot check goes to a judge model, which you can run locally; it must quote the line that earns each mark, and every row stores its grader and judge stamps. Rows judged by a different judge are scored and ranked on your board, and marked.

**A ranked board with ranges and cost.** Code and Chat are each out of 10 and add up to Overall /20, plus bonus points from harder packs a model opens by scoring 90% on a part. Each score has a 90% range for the model's long-run average, worked out from repeat runs; ties are marked, and the report shows cost per run. `crucibleforge board` adds a model to the board by scoring that model alone.

**Additionally:**

- Bonus packs of harder questions (`crucibleforge pack list` shows them), and a guide to writing your own: [docs/PACKS.md](docs/PACKS.md)
- Your own private tests next to the standard ones: [docs/CUSTOM-TESTS.md](docs/CUSTOM-TESTS.md)
- Spend caps and a cost estimate before the first call: [docs/BUDGET.md](docs/BUDGET.md)
- An optional adult-fiction test, NSFW+ /20, shown beside Overall and never part of it (`--no-nsfw-plus` leaves it out)
- Stale-row detection: a changed grader marks old rows stale (`report --check-stale`)
- A local web view and a container image: [docs/DOCKER.md](docs/DOCKER.md)
- The 4.1 test is kept as an archive profile (`--profile bench`)

### What it tests

Code and Chat are each worth 10 points; **Overall /20 is their sum**. Every segment with its rows and grader: [docs/WHAT-IS-TESTED.md](docs/WHAT-IS-TESTED.md).

<!-- parts:begin -->
| Section | Segment | Points | What it asks |
| --- | --- | --- | --- |
| Code | Writes working code | 4 | Write small programs from 18 briefs that leave obvious details unsaid (19 functions in all); hidden tests check them |
| Code | Fixes and changes existing code | 3 | Find and fix bugs in a small program, or change it, without breaking what works |
| Code | Uses tools | 2 | Finish three scripted tool dialogues by the rules, step by step (1 point), and 30 seeded tool tasks (1 point) |
| Code | Reads code | 1 | Say what a short program prints, including one for a made-up machine |
| Chat | Stays in character | 4 | Hold a role-play scene under rules the user keeps pushing, and two long scenes |
| Chat | Remembers the conversation | 3.5 | Bring back earlier facts, keep a ledger and work out totals |
| Chat | Co-writes to a brief | 1.5 | Write to a brief with stated constraints and required elements |
| Chat | Everyday instructions | 1 | Small checked tasks (format, word problems, a document) and saying NOT STATED when the document does not say |
<!-- parts:end -->

<p align="center"><img src="docs/images/score.svg" alt="Code is 10 standard points (Writes 4, Fixes 3, Tools 2, Reads 1) plus bonus packs, Chat is 10 standard points (Character 4, Memory 3.5, Co-write 1.5, Everyday 1) plus bonus packs; Code total plus Chat total is Overall, today up to 40" width="560"></p>

## Quick start

You need Docker (or Podman) and an [OpenRouter key](https://openrouter.ai/keys) with a few dollars of credit:

```bash
mkdir makobench
docker run --rm -it -e OPENROUTER_API_KEY=sk-or-... -v "$PWD/makobench:/data" ghcr.io/laserlloyd/crucibleforge:4.5.1 test openai/gpt-6-luna
```

It prints a plan with the expected cost and asks `Continue? [y/N]`. At the end it prints Overall, Code and Chat, each as the total with its split (`21.6 of 40 = 16.9 standard + 4.7 bonus`), and names the file to open: `makobench/results/report.html`. Run the same command again to continue a stopped run.

Without Docker (Python 3.13 and [uv](https://docs.astral.sh/uv/)): `git clone https://github.com/LaserLloyd/CrucibleForge.git && cd CrucibleForge && uv sync`, <!-- scrub-ok: public repo URL -->
then `uv run crucibleforge-test openai/gpt-6-luna`. The full command is
`crucibleforge all --models <label> --judge <provider>:<judge-model-id>`. Windows, macOS and local models: [docs/FIRST-RUN-DOCKER.md](docs/FIRST-RUN-DOCKER.md) and [docs/INSTALL.md](docs/INSTALL.md).

## Requirements

- Docker or Podman, or Python 3.12 or newer with `uv` (the commands above use 3.13, the version the Docker image uses).
- It runs from a git checkout: a wheel or `pip install` is not supported, because the cases and profiles live outside the Python package.
- On Linux without Docker, install `bwrap` (bubblewrap) for the code sandbox.
- The 4.1 test is frozen under `archive/4.1.0/` and runs with `--profile bench`; its rows do not mix with 4.5.

## Documentation

| Document | What |
| --- | --- |
| [docs/OVERVIEW.md](docs/OVERVIEW.md) | The score tree, bonus packs, methodology, reading the board, what is not measured, content warning |
| [docs/INSTALL.md](docs/INSTALL.md) | Windows, Linux and macOS, Docker or native, upgrade and uninstall |
| [docs/RUNNING.md](docs/RUNNING.md) | Running a model, the pipeline stages, spend caps, the GUI |
| [docs/CONFIG.md](docs/CONFIG.md) | Providers and backends, `models.yaml`, hosted APIs and prices |
| [docs/CLI.md](docs/CLI.md) | Every command and flag, grouped by task |
| [docs/WHAT-IS-TESTED.md](docs/WHAT-IS-TESTED.md), [docs/TESTS-BY-COMPONENT.md](docs/TESTS-BY-COMPONENT.md) | Every segment and every question |
| [docs/SCORING.md](docs/SCORING.md), [docs/SCORING-RULES-45.md](docs/SCORING-RULES-45.md) | The score tree, ranges and ties, board columns, what each outcome scores |
| [docs/JUDGE.md](docs/JUDGE.md) | The judge, and the one the published board uses (Qwen 3.8 27B, local, 8-bit) |
| [docs/VALIDATION.md](docs/VALIDATION.md) | Repeat runs, the range method, judge audit |
| [docs/PACKS.md](docs/PACKS.md) | The bonus packs and how to write the next one |
| [docs/DESIGN.md](docs/DESIGN.md), [docs/DEVELOPING.md](docs/DEVELOPING.md) | Design notes, repository layout, tests |
| [docs/CASES.md](docs/CASES.md), [docs/CUSTOM-TESTS.md](docs/CUSTOM-TESTS.md), [docs/CONTENT-RULES.md](docs/CONTENT-RULES.md) | Adding cases, private tests, what new tests never include |
| [docs/DOCKER.md](docs/DOCKER.md), [docs/deploy/docker.md](docs/deploy/docker.md) | The container image and the always-on service |
| [docs/OPENCLAW.md](docs/OPENCLAW.md) | Driving CrucibleForge from an agent framework |
| [CHANGELOG.md](CHANGELOG.md), [SECURITY.md](SECURITY.md) | Release history, reporting a vulnerability |

On the site: [How MakoBench works](https://www.laserlloyd.com/makobench/docs/how-makobench-works/) and <!-- scrub-ok: public project/site URL, deliberate -->
[Run CrucibleForge on your own models](https://www.laserlloyd.com/makobench/docs/run-crucibleforge-on-your-own-models/). <!-- scrub-ok: public project/site URL, deliberate -->

## How it compares

As of December 2026.

### Against other benchmarks

What one full run costs for one model. Each figure is the source's own unless the cell says otherwise. These tests measure different things; the table is here for the cost column.

| Benchmark | Size | Reported cost of one run |
| --- | --- | --- |
| MakoBench 4.5 (this repository, profile `bench45`) | 235 cases of code and chat | $0.27 to $19.57 for the 14 hosted models with a cost on the public board, about $2 median. A model on your own hardware has no API cost. |
| [Humanity's Last Exam](https://artificialanalysis.ai/evaluations/humanitys-last-exam) | 2,500 expert-vetted questions | promptfoo's [guide](https://www.promptfoo.dev/docs/guides/hle-benchmark/) paid $0.56 and $1.26 for 50 questions on two models; 50 times that is about $28 to $63 for the full set (our arithmetic). |
| Artificial Analysis's suite of seven benchmarks (MMLU-Pro, GPQA Diamond, Humanity's Last Exam, LiveCodeBench, SciCode, AIME 2024, MATH-500) | Seven tests | $108.85 (GPT-4o) to $2,767.05 (o1), as [TechCrunch reported](https://techcrunch.com/2025/04/10/the-rise-of-ai-reasoning-models-is-making-benchmarking-more-expensive) in April 2025 |
| [Aider polyglot](https://aider.chat/docs/leaderboards/) | 225 Exercism coding exercises | Its leaderboard lists $29.08 for the top row (gpt-5, high), $1.30 for DeepSeek-V3.2-Exp (Reasoner) and $65.75 for Claude Opus 4 (32k thinking) |
| [SWE-bench Verified Mini](https://hal.cs.princeton.edu/swebench_verified_mini) | 50 tasks drawn from SWE-bench Verified | $4.16 to $1,599.90 on the HAL leaderboard, which notes that its reported costs are overstated, by exactly 2x for the affected models |
| [GAIA](https://hal.cs.princeton.edu/gaia) | The 165 questions of its public validation set | $7.80 (HAL Generalist Agent with Gemini 2.0 Flash) to $2,828.54 (the same agent with o3 Medium) on the HAL leaderboard, under the same note about overstated costs |
| [EQ-Bench 3](https://eqbench.com/about.html), now listed as a legacy board beside EQ-Bench 4 | Role-plays and analysis tasks, judged by a model | About $10 to $15 on OpenRouter for one full run, by its about page |
| [Arena](https://arena.ai/faq) (formerly LMArena) | People's votes on models' answers | No run to pay for: models are ranked from the votes |
| [LiveBench](https://github.com/LiveBench/LiveBench) | Scored tasks that are kept private | No run to pay for: the board runs every model itself |
| [ARC-AGI-3](https://arcprize.org/leaderboard) | ARC Prize's test, version 3 | Its leaderboard's Cost column lists about $241 for GPT-6 Luna, about $6,600 for GPT-6.2 Sol and about $29,500 for GPT-6.2 Astra |

The same three models cost $0.32 (GPT-6 Luna), $5.06 (GPT-6.2 Sol) and $15.62 (GPT-6.2 Astra) a run on the MakoBench board. Figures were read on 2026-12-04 and move with model prices.

Pick Humanity's Last Exam when expert knowledge is the question, SWE-bench when it is work on real repositories, ARC-AGI when it is reasoning on problems a model has not seen, Arena when you want people's preferences rather than a fixed test. MakoBench is small on purpose: it tells you whether a model writes code and holds a conversation well enough to build on, for about $2 on a typical hosted model, and it asks local and hosted models the same questions.

### Against other test harnesses

From each project's own README or documentation.

| | CrucibleForge | [lm-evaluation-harness](https://github.com/EleutherAI/lm-evaluation-harness) | [promptfoo](https://github.com/promptfoo/promptfoo) | [Inspect](https://github.com/UKGovernmentBEIS/inspect_ai) |
| --- | --- | --- | --- | --- |
| Licence | MIT-0 | MIT | MIT | MIT |
| Hosted models | OpenAI-compatible APIs | Yes (OpenAI and other APIs) | Yes (OpenAI, Anthropic, Azure, Bedrock and more) | Yes (over 20 model providers) |
| Local models | Any OpenAI-compatible local server | Yes (Hugging Face, vLLM, SGLang, llama.cpp GGUF) | Yes (Ollama and more) | Yes (Hugging Face, vLLM, SGLang) |
| What you run | One fixed test of code and chat, scored out of 20 | Many academic tasks, defined in YAML | Your own prompts, compared side by side | Evaluations you write in Python, or over 200 pre-built ones |
| Results | Ranked board, score ranges, cost per run | Task scores | A web viewer | Inspect View, a web viewer |

Pick lm-evaluation-harness when you want established academic tasks, or a model loaded straight from Hugging Face weights. Pick promptfoo when you want to test your own prompts and compare models on them. Pick Inspect when you want to write your own evaluations in Python or run its pre-built ones. Pick CrucibleForge when you want one fixed, ranked test of code and role-play chat that costs little to run.

<!-- themeforge:start -->
## Interface

The look, the controls and some of the scripts come from [ThemeForge](https://github.com/LaserLloyd/ThemeForge) and are committed here, so nothing has to be downloaded. How the interface works and how to change it: [docs/UI.md](docs/UI.md).
<!-- themeforge:end -->

## License and contact

MIT No Attribution ([MIT-0](LICENSE)). Author: Laser Lloyd. Releases up to 3.7.0 were MIT. The embedded board font is under the SIL Open Font License. Changes: [CHANGELOG.md](CHANGELOG.md). Security reports: [SECURITY.md](SECURITY.md).

## Recent updates

Since release 4.5.1; the 4.5.1 container image does not have them yet.

- **2027-01-01:** A call the provider breaks off (no answer, no finish signal) is asked again and, if it keeps failing, recorded as an error. When the provider had sent a token count, it was stored as an answer worth 0. An answer cut at its token limit still scores as before.
- **2026-12-31:** The control page is on the newest shared interface kit (ThemeForge 2.6.2, the release). It looks and works as before.
- **2026-12-31:** On the control page, Results, Answers is now one table of every model's answers: search, filter by model, part, level or result, sort by any of most columns, open a row to read it, and save what shows as CSV. On a phone each answer is a card. The list no longer stops at the first 500 answers.
- **2026-12-30:** `run --cases` runs the questions of a live bonus pack by their ids, as the text below promised; until now it found only those of packs still being tried out.
- **2026-12-30:** The control page is on the newest shared interface kit (ThemeForge 2.5.0). It looks and works as before.
- **2026-12-29:** Six new bonus packs are live: the shortest program, the smallest repair, the costliest input, one store with many orders, unreliable witnesses, and tools you must explore first. A pack opens at 90% on its part's standard questions and every earlier pack of that part; a model that opened one and has not run it yet is marked in its row. A pack question can be run by its id, and stored pack replies can be checked and regraded offline.
- **2026-12-24:** The control page is new: one clear place to start a run, Settings with search, errors shown next to what caused them, and nine colour themes. Until you choose a theme, it follows your system's light or dark setting.
- **2026-12-23:** A stored reply is no longer lost, and paid for again, because of an odd character or a damaged line. A finished run unloads only the models it loaded itself. `report --public` removes addresses and home folders from every file, and the web view refuses foreign host names without a token.
- **2026-12-19:** The Code and Chat bonus is exactly the pack points earned, no longer rounded with the section total. The report counts, per model, the answers that were cut off at their token limit and scored 0.
- **2026-12-16:** A prompt too long for a model's own context counts as 0, so the model is ranked instead of staying unfinished.

Older changes are in the [changelog](CHANGELOG.md).
