# Architecture

How the toolkit is put together, for somebody about to change it. Every module is
listed in [MODULES.md](MODULES.md), every address in [API.md](API.md), and what has
bitten people before in [MODULE_NOTES.md](MODULE_NOTES.md).

## In one paragraph

A local web server (Python, the standard library plus Pillow, numpy and lupa for Lua scripts) and one web
page (plain JavaScript, no framework, no build step). The page asks, the server reads
the mod's own files, and every change is planned, shown, backed up, written and logged
with an Undo. There is no database: the mod's files are the data, and what the toolkit
remembers is in `config/`, or in the folder `UT_DATA_DIR` names.

```
browser: web/index.html + web/js/*.js
   |  JSON over HTTP, 127.0.0.1 only, the toolkit's own page only (origin.py)
server.py ......... one request in, one answer out: headers, errors, dispatch
   |
routes/ ........... one class per area; a method per address (@get, @post)
   |                payloads.py shapes answers, webstate.py holds job progress
registry.py ....... each mod read once, read again when its files change
   |
the modules ....... one per file format or feature: parse, check, plan, apply
   |
the mod's files, config/backups, config/transfers.json (the log)
```

## The layers

**The launcher.** `app.py` checks the machine (`startup.py`), then starts the server as
a second process and mirrors its log until it answers. The launcher does not import the
server: that is some 400 files Windows has to open, paid once instead of twice.

**The server.** `server.Handler` is the classes of `routes/` together with the request
handling. `routes/table.py` finds the method for an address: exact addresses first, then
prefixes; two routes for one address stop the server from starting. A route reads its
arguments, calls the module that does the work and answers with JSON. It holds no
parsing and no writing of its own.

**The registry.** `registry.Registry` hands out `Mod` objects. A `Mod` finds its files
and parses each on first use. The files are looked at again after a second, so an edit
made in another program shows on the next click. A route that wrote something calls
`registry.invalidate(name)`.

**The modules.** One owner per file format, for reading and for writing. A second parser
for a format that has one is not accepted.

**The page.** All scripts share one global scope and load in the order `index.html`
names them. `core.js` holds `state`, the `api` client and the list of modes; a mode is
an entry there plus its own script. Text comes from `web/i18n/`, through `tt('id')`.

## How a change is saved

1. **Plan.** `POST /api/<area>/plan` works out every write and answers with a summary,
   warnings and refusals. Nothing is written.
2. **Confirm.** The page shows that. Where files may have changed since, it sends back a
   token from the plan, and a stale one is refused.
3. **Apply.** The same plan is made again, each file it touches is copied to
   `config/backups/<id>/`, the new files are written, the compiled `.strings.bin` is
   rebuilt where text changed, and one record goes into `config/transfers.json`.
4. **Undo.** The Log puts back exactly the files of that record.

Two rules hold everywhere:

- **Splice, never re-print.** A writer replaces the lines it changed and leaves every
  other byte, comments and spacing included, as it was. "Parse, write, same bytes" is
  the first test of any parser.
- **Refuse in words.** What cannot be done safely stops at the plan with a sentence that
  names the file and the line, not at the write with a traceback.

## Where a mod's file comes from

The engine reads a loose file under `mods/<mod>/data/` first, then the mod's own archives
(the Kingdoms campaigns), then the game's `data/`, where an unpacked game has its files,
then the game's archives. `gamepack.lookup(rel, mod)` follows that order and says which
it was; `gamepack.file_for(rel, mod)` is the path to read.

- **To read**, ask `file_for`. A plain `is_file()` under the mod calls a packed file
  missing, and a mod without the file plays the game's.
- `Mod.game_or(path)` is the same gate for the files `Mod` parses itself.
- The game is the one the mod sits in. A folder outside any game (a mounted unit pack) is
  read alone; only `lookup` falls back to the install named in Settings.
- **To write**, start from what `file_for` read and write to `mod.data / rel`. That gives
  the mod its own copy, whole. A file written from nothing hides the game's: a table of
  climates with one climate in it is a map without the others.
- **Never tell a person to unpack.** Say something only when nobody has the file, and
  then that the game folder in Settings may be wrong.

## Two games

Rome: Total War goes through the same modules as Medieval II. There is no second set.

- `Mod.game` says which game a mod is for, read off its files (`rome.game_root`), never
  asked. A module that has to differ asks `rome.is_rome(mod)` at that one place.
- Each parser learned Rome's variant of its format (`cas.py`, `edu.py`, `modeltext.py`,
  `animpack.py`, `gamepack.RomePack`). `rome.py` holds only what has no counterpart.
- `rome.is_own` marks the game's own folders, which are never written to. A mod is a folder
  beside them, and what it lacks is read from the game (`rome.or_game`).
- The screens Rome has are `ROME_MODES` in `core.js`; the menu, the Home cards and the tab
  strips follow that list.
- **A port has no planner of its own.** `romeport.py` (into Medieval II) and `romeback.py`
  (into Rome) write the unit as a small mod of the other game in the toolkit's cache, and
  `transfer.plan_transfer` takes it from there as it takes any mod. Names that clash, the
  faction map, backups and Undo are the transfer's. The folder is named by a hash of all it
  is made from, so what was planned is what is applied; one a week old is cleared away.
- `animcross.py` turns one game's animations into the other's, as a small pack that
  `animpack.plan_port` brings in.

## Errors

| Raised | Answer | Meant for |
|---|---|---|
| a module's own error (`MapError`, `BulkError`, ...) | 4xx and the sentence | the person, who can act on it |
| `ModDataError` | 409, the file and line, `repair` when it can be mended | a broken file in the mod |
| `KeyError` | 404, the name that was not found | something renamed or removed since |
| anything else | 500, `_fault`, the traceback in `config/server.log` | a bug report |

A message a person may read is `i18n.msg("eng.<module>.<id>", "English", ...)`, so it can
be shown in the interface language. Errors for programmers (a route declared twice) are
plain text.

## Security

- The server binds to 127.0.0.1 only.
- `origin.py` refuses a request made by another website or under another name. Without
  that, any page open in the browser could have changed a mod.
- A path that comes from the page is resolved and checked to be inside the mod, `web/` or
  `config/` before it is used. A name that comes from an archive is checked before
  anything is unpacked.
- The Discord address problem reports go to ships in the release zip and is never in git.

## Decisions, and what they cost

- **The package is flat, apart from `routes/`.** Some 200 modules in one folder is a lot,
  but every import, test, translation id and phase write-up names them there, and
  outside contributors have work based on it. `MODULES.md` gives the grouping without
  the move. A new area of several modules may start as a package.
- **No JavaScript build step.** A contributor needs a text editor. The price is one
  shared scope, which `tests/test_web_modules.py` guards against name clashes.
- **Tests are scripts, not pytest.** The bundled Python has no pytest, and a suite can be
  handed to a user to run.
