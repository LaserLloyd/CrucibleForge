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
- The page takes ThemeForge's look; its own dialogs, toasts and fields are `app.js`'s. Of the component script only one part is used: the table under Results, Answers (`tables`: columns and result words in `ANSWER_COLUMNS` of `app.js`). The server gives it every row without the long texts (`/api/rows?slim=1`); a row's texts are asked for when it is opened.
- The page policy allows no inline script and nothing from another host. Text goes in as text, never as markup; only the report, made by `markdown.py`, is markup.
- Building every generated question takes over a minute: the page asks for names first (`/api/cases?quick=1`).
- An error stays beside the field or row it is about and says what to do.

Try it: `uv run crucibleforge gui`. Test it: `uv run pytest -q tests/test_gui_page_20261224.py`.

<!-- themeforge:start 2.6.2, generated: change ThemeForge, not this -->
## Shared parts in this repository

Copied from ThemeForge 2.6.2 into `crucibleforge/gui/static/ui-theme/`. **Never edit files there.**

| Part | Use it for | Directions |
|---|---|---|
| core | themes, buttons, fields, lists, dialogs, menus, toasts, settings | `crucibleforge/gui/static/ui-theme/parts/core.md` |
| layers | the phone's Back button, dragging and swiping for your own panels | `crucibleforge/gui/static/ui-theme/parts/layers.md` |
| lists | lists put in order by dragging, tables that sort and filter | `crucibleforge/gui/static/ui-theme/parts/lists.md` |
| menus | menus from a list, right-click menus, search and pick, a command palette, shortcuts | `crucibleforge/gui/static/ui-theme/parts/menus.md` |
| select | a drop-down with search, pictures, several at once, free text, choices from a server | `crucibleforge/gui/static/ui-theme/parts/select.md` |
| dates | days, times, months and weeks in fields one can type in, a span of two days, a calendar, the hours of a week | `crucibleforge/gui/static/ui-theme/parts/dates.md` |
| tables | tables with search, filters, columns to move and resize, rows to choose, open and edit, groups, totals, any number of rows | `crucibleforge/gui/static/ui-theme/parts/tables.md` |

This app carries only these files of core: `ui-theme.js`, `ui-theme-base.css`, `ui-components.css`, `ui-theme.css`, `ui-components.js`, `icons.svg`.

Its `ui-components.js` holds the base, `copy`, `fields`, `menus`, `settings`, `states`, `toasts` and no more: name others under `core` in `forgeui.json`.

- Read the one page above that you need, never the scripts and stylesheets themselves.
- Something else needed? `crucibleforge/gui/static/ui-theme/parts/index.md` lists every part; add its name to `parts` in `forgeui.json`.
- Colours, sizes and order on the page: only the `var(--...)` names in `core.md`.
- Wrong in a shared part? Fix it in ThemeForge, then refresh. Needed only here? This app's own files.
- `python scripts/themeforge/check.py`: finds a copied file that was edited, is missing or is out of date.
- Update: `python -m forgeui refresh <this folder>` from a ThemeForge checkout or the installed package. Undo: revert that one commit. `forgeui.lock.json` says what is here.
<!-- themeforge:end -->
