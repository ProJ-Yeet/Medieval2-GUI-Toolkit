# Working on the toolkit

## Set up

```bash
git clone https://github.com/ProJ-Yeet/Medieval2-GUI-Toolkit
pip install pillow numpy lupa
python main/app.py --serve        # runs in this window; Ctrl+C stops it
```

Python 3.9 or newer. `main/` is the code root: every path in the documents and every
command below starts there. Node is needed by the tests that run the page's scripts,
Playwright only for screenshots. `main/dev/` never ships.

Run `git fetch origin` first, every time: more than one person pushes to `master`.
Rebase your commits onto it, do not merge over it.

## Find your way

| You want | Read |
|---|---|
| how it fits together | [ARCHITECTURE.md](ARCHITECTURE.md) |
| which module does what | [MODULES.md](MODULES.md) |
| the trap in the module you are about to change | [MODULE_NOTES.md](MODULE_NOTES.md) |
| what an address does | [API.md](API.md), [API_DETAILS.md](API_DETAILS.md) |
| what is being worked on | [STATE.md](STATE.md), then [ROADMAP.md](ROADMAP.md) |

## Add things

**An address.** A method in the `routes/` module of its area, marked `@get("/api/...")`
or `@post(...)`. Its first comment or docstring sentence is its line in the API list.
Then `python -m unittransfer.routes.apidoc`.

**A module.** A docstring whose first sentence says what it is, a line in `AREAS` in
`dev/docs/module_map.py`, then run that script.

**A page script.** A `<script>` line in `web/index.html` and a header comment.
`tests/test_web_modules.py` checks names, order and clashes.

**A sentence people read.** In the page `tt('area.id')`, in Python
`i18n.msg("eng.module.id", "English")`, and the English added by hand to
`web/i18n/en.json`. Then every language already started:
`python dev/checks/i18n_todo.py <tag>` shows what it lacks. A message can be a parameter
of another (`"{rel} could not be read. {e}"`): both are translated, so pass the error
itself and do not join strings. Write an ID out whole where the page asks for it; one
put together from pieces is not seen by `tests/test_i18n.py`.

**Something that reads a mod's file.** `gamepack.file_for(rel, mod)`, never
`mod.data / rel` alone: the file may be in an archive, or be the game's.

**Something that writes to a mod.** Plan and apply, as ARCHITECTURE.md describes, with a
test that undoes it and compares the bytes.

## Tests

```bash
python -m tests.test_edu                            # one suite
python dev/checks/run_suites.py test_edu test_edit  # several, side by side
python dev/checks/run_suites.py                     # all of them, about 15 minutes
```

The report is `dev/checks/suite_report.txt`. Suites build what they need in a temp folder
and clean up; the ones that read an installed mod only read it, and say `SKIPPED` when it
is not there. Set `UT_NO_BROWSER=1` for anything that starts the app.

A timing check that fails while the computer is busy is run again on its own before it is
believed. Any other failure is compared with the same suite on the commit before yours.
`test_card_coverage_ui.js` reads a file that is not in git (`main/.tmp/cards_strings.json`)
and fails in a fresh checkout.

## Style

- Match the file you are in. Change what the task needs and nothing beside it.
- Comments say why, not what. A date or a phase number is welcome where it explains why.
- No em dashes anywhere: a hyphen, a comma or a new sentence.
- Commit messages are one plain sentence about what changed for the person using it.

## Releases

Only when the maintainer says so, by [RELEASE.md](RELEASE.md).
