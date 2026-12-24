# How the control page works

One page served by `crucibleforge gui`: Overview, Run, Results, Questions, Settings.

| Change | Where (under `crucibleforge/gui/`) |
|---|---|
| The parts of the page, the icons, the scripts and stylesheets it loads | `static/index.html` |
| What the parts show and do, the forms and questions in dialogs | `static/app.js` (`section()` makes a settings section, `form()` a dialog, `ask()` a yes-or-no question) |
| Layout; no colours of its own, a test refuses them | `static/style.css` |
| Addresses, the token, the page policy | `server.py` |
| The themes in the list | `settings` in `forgeui.json` and the first `<script>` in `static/index.html`; a test compares them |

- **Never change questions, answer keys, grading or judge prompts for the page.** It shows them; a change moves every score.
- The board and the reports (`templates/board/`) are not part of this and keep their own look.
- The page takes ThemeForge's look but not its component script: `app.js` has the few things it needs.
- The page policy allows no inline script and nothing from another host. Text goes in as text, never as markup; only the report, made by `markdown.py`, is markup.
- Building every generated question takes over a minute: the page asks for names first (`/api/cases?quick=1`).
- An error stays beside the field or row it is about and says what to do.

Try it: `uv run crucibleforge gui`. Test it: `uv run pytest -q tests/test_gui_page_20261224.py`.

<!-- themeforge:start 2.2.0, generated: change ThemeForge, not this -->
## Shared parts in this repository

Copied from ThemeForge 2.2.0 into `crucibleforge/gui/static/ui-theme/`. **Never edit files there.**

| Part | Use it for | Directions |
|---|---|---|
| core | themes, buttons, fields, lists, dialogs, menus, toasts, settings | `crucibleforge/gui/static/ui-theme/parts/core.md` |

This app carries only these files of core: `ui-theme.js`, `ui-theme-base.css`, `ui-components.css`, `ui-theme.css`.

- Read the one page above that you need, never the scripts and stylesheets themselves.
- Something else needed? `crucibleforge/gui/static/ui-theme/parts/index.md` lists every part; add its name to `parts` in `forgeui.json`.
- Colours, sizes and order on the page: only the `var(--...)` names in `core.md`.
- Wrong in a shared part? Fix it in ThemeForge, then refresh. Needed only here? This app's own files.
- `python scripts/themeforge/check.py`: finds a copied file that was edited, is missing or is out of date.
- Update: `python -m forgeui refresh <this folder>` from a ThemeForge checkout. Undo: revert that one commit. `forgeui.lock.json` says what is here.
<!-- themeforge:end -->
