# CrucibleForge / MakoBench

A benchmark harness that tests language models, hosted or on your own hardware, on coding and conversation tasks, and gives each one a score out of 20 with the cost of the run.

[![CI](https://github.com/LaserLloyd/CrucibleForge/actions/workflows/ci.yml/badge.svg)](https://github.com/LaserLloyd/CrucibleForge/actions/workflows/ci.yml)
[![License: MIT-0](https://img.shields.io/badge/License-MIT--0-green.svg)](LICENSE)

<p align="center"><img src="docs/images/how-it-works.svg" alt="How MakoBench works: the same questions for every model, your model answers, the answers are checked by code and one local judge, scores with a range, the board" width="560"></p>

MakoBench 4.5 is the test; CrucibleForge is the engine that runs it. It is the engine behind the public [MakoBench board](https://www.laserlloyd.com/makobench/). <!-- scrub-ok: public project/site URL, deliberate -->
Current suite: **4.5.1** (`SUITE_VERSION` in `crucibleforge/version.py`), profile `bench45`.

## Why CrucibleForge

- You can find out how a model does at writing code and holding a conversation before you build on it, for a few dollars.
- A model you run yourself and a model you rent are asked the same questions, so their scores can be compared.
- You see what a run cost, and a run stops spending at about twice its estimate.
- Scores come with a range, and two models that cannot be told apart share a place instead of being ranked apart.

## Features

**Same test for local and hosted models.** Every model gets the same fixed questions, the same output budgets and its maker's recommended sampler. Point it at a local server (llama-server, Ollama, vLLM, LM Studio) or a hosted OpenAI-compatible API.

**Code checked by code, the rest by a judge you run.** Code is run in a sandbox and compared with keys written in advance. Only what code cannot check goes to a judge model, which you can run locally; it must quote the line that earns each mark, and every row stores its grader and judge stamps. Rows judged by a different judge are scored and ranked on your board, and marked.

**A ranked board with ranges and cost.** Code and Chat are each out of 10 and add up to Overall /20, plus bonus points from harder packs a model opens by scoring 90% on a part. Each score has a 90% range, ties are marked, and the report shows cost per run. `crucibleforge board` adds a model to the board by scoring that model alone.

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

<p align="center"><img src="docs/images/score.svg" alt="Code is 10 standard points (Writes 4, Fixes 3, Tools 2, Reads 1) plus bonus packs, Chat is 10 standard points (Character 4, Memory 3.5, Co-write 1.5, Everyday 1) plus bonus packs; Code total plus Chat total is Overall, today up to 34" width="560"></p>

## Quick start

You need Docker (or Podman) and an [OpenRouter key](https://openrouter.ai/keys) with a few dollars of credit:

```bash
mkdir makobench
docker run --rm -it -e OPENROUTER_API_KEY=sk-or-... -v "$PWD/makobench:/data" ghcr.io/laserlloyd/crucibleforge:4.5.1 test openai/gpt-6-luna
```

It prints a plan with the expected cost and asks `Continue? [y/N]`. At the end it prints Overall, Code and Chat, each as the total with its split (`21.6 of 34 = 16.9 standard + 4.7 bonus`), and names the file to open: `makobench/results/report.html`. Run the same command again to continue a stopped run.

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

As of December 2026, from each project's own README.

| | CrucibleForge | [lm-evaluation-harness](https://github.com/EleutherAI/lm-evaluation-harness) | [promptfoo](https://github.com/promptfoo/promptfoo) |
| --- | --- | --- | --- |
| Licence | MIT-0 | MIT | MIT |
| Hosted models | OpenAI-compatible APIs | Yes (OpenAI and other APIs) | Yes (OpenAI, Anthropic, Azure, Bedrock and more) |
| Local models | Any OpenAI-compatible local server | Yes (Hugging Face, vLLM, SGLang, llama.cpp GGUF) | Yes (Ollama and more) |
| What you run | One fixed test of code and chat, scored out of 20 | Many academic tasks, defined in YAML | Your own prompts, compared side by side |
| Results | Ranked board, score ranges, cost per run | Task scores | A web viewer |

Pick lm-evaluation-harness when you want established academic tasks, or a model loaded straight from Hugging Face weights. Pick promptfoo when you want to test your own prompts and compare models on them. Pick CrucibleForge when you want one fixed, ranked test of code and role-play chat that costs little to run.

## License and contact

MIT No Attribution ([MIT-0](LICENSE)). Author: Laser Lloyd. Releases up to 3.7.0 were MIT. The embedded board font is under the SIL Open Font License. Changes: [CHANGELOG.md](CHANGELOG.md). Security reports: [SECURITY.md](SECURITY.md).
