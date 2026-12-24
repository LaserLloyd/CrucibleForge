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
