# A proper Windows program: the plan

_Planned 2026-12-25. Phases 144 to 146 are built, 145 and 146 as an experiment beside the normal zip. The user: "in the future i want to start
making our tool a proper exe file rather than html", then "ok go with the free routes and
write the plan". `ROADMAP.md` holds the phase numbers. This file holds the design, the
steps, and what each claim rests on. Paths are relative to `main/`._

## In short

- **What people get:** an installer, an icon, and the toolkit in a window of its own. No
  .bat file, no console window, no browser tab.
- **What stays:** the Python server and the web pages. The window shows the same pages, so
  every mode keeps working, and 150,000 lines of Python and 78,000 of JavaScript are not
  written again.
- **How Windows comes to trust it, for nothing:**
  1. The program and its installer stay the same file for weeks, so the trust a file earns
     is not thrown away with every release.
  2. The Microsoft Store. Microsoft signs that copy, and nobody sees a warning.
  3. The SignPath Foundation, a free signature for the GitHub download. It would turn the
     project down today, so it comes last.
- **Order:** phases 144 to 148 below. The user is not needed before the Store account
  in 147, except to object to a choice under *The design*.

## What stands between a download and a user

There is no single "verified by Microsoft". Four things can warn or block, and each has a
cure of its own.

| What | It looks at | People see | What we do |
|---|---|---|---|
| SmartScreen | how well known this exact file and its publisher are | "Windows protected your PC", then *More info* and *Run anyway* | keep the file the same; the Store; later a signature |
| Antivirus, Defender included | what a file looks like and does | "Threat found", and the file is gone | no program that unpacks itself; a scan before each release; a report when it is wrong |
| Smart App Control, on some Windows 11 PCs | every program file as it is loaded | a block, with no way round it for one app | fewer unsigned files; the Store copy |
| Store review | the whole app | nothing | phase 147 |

- SmartScreen trust cannot be asked for. Microsoft gives no number, only ["several weeks
  and hundreds of clean installs"](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/smartscreen-reputation).
- It counts per file, and by the same page an unsigned file starts again with every update.
  There were 22 releases between 2026-09-26 and 2026-12-21: a program built anew for each
  of them would never become known.
- Money does not skip it. The expensive EV certificates
  [lost that in 2024](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/code-signing-options).
- Defender [takes no requests](https://learn.microsoft.com/en-us/defender-xdr/developer-faq)
  to approve a program in advance.
- Smart App Control checks [each file as it loads](https://learn.microsoft.com/en-us/windows/apps/develop/smart-app-control/test-your-app-with-smart-app-control)
  and [cannot be told to allow one app](https://support.microsoft.com/en-us/topic/what-is-smart-app-control-285ea03d-fa88-4d56-882e-6698afdb7003).

## The design

Taken unless the user says otherwise.

| Decision | Choice | Why |
|---|---|---|
| The window | a small C# program on .NET Framework 4.8 that shows the pages through WebView2, the engine of Edge | Windows brings both: .NET Framework 4.8 [from Windows 10 1903 on](https://learn.microsoft.com/en-us/dotnet/framework/install/versions-and-dependencies), WebView2 [with Windows 11 and on nearly all Windows 10 PCs](https://learn.microsoft.com/en-us/microsoft-edge/webview2/concepts/distribution) |
| Not PyInstaller or Nuitka | - | they pack Python into the program, which is a new file with every release, and [antivirus programs flag them](https://github.com/pyinstaller/pyinstaller/blob/develop/.github/ISSUE_TEMPLATE/antivirus.md) by the makers' own account |
| Python | the official build, as today | every program file of it is signed, by the Python Software Foundation or by Microsoft |
| Where the exe sits | `vendor/shell/` | installed copies refuse a zip with a new name at its top. Tested with the updaters of v2.4.12 and v2.5.6: the top level and a new folder are refused, `vendor/shell/` is taken |
| The exe's version | its own, changed only when the window changes | the same bytes go out with every release |
| The installer | Inno Setup, for one user, no administrator | [free](https://github.com/jrsoftware/issrc/blob/main/license.txt), [no elevation](https://jrsoftware.org/inno-setup/documentation/topic_setup_privilegesrequired.htm), silent switches, an uninstaller, built from a script |
| Updates | today's zip updater, for installed copies too | one updater. The installer is for the first install only, so one build of it can stay up for weeks |
| The user's data | one folder for the installed and the Store copy, `%USERPROFILE%\M2 GUI-Kit` | AppData is [redirected in a Store app and removed with it](https://learn.microsoft.com/en-us/windows/msix/desktop/desktop-to-uwp-behind-the-scenes). OneDrive syncs Documents, and a well-used `config/` is 3.7 GB |
| The portable zip | stays | installed copies update from it and from nothing else (`updater.select_release`) |
| The name | M2 GUI-Kit, for the window, the installer and the Store | the Store allows no [other product's name](https://learn.microsoft.com/en-us/windows/apps/publish/store-policies) in a title (10.1.1), and every release is already called that |

## What the trial showed

A throwaway window was built on 2026-12-25 with the C# compiler that is part of Windows:
265 lines, and a program that with its WebView2 files is under 1 MB. It ran the v2.5.6
release as it is, on Divide and Conquer. Source and pictures: `Reference/ExePlan/trial-window/`
(local only).

| Tried | Result |
|---|---|
| The pages, the mode menu, a 3D model view | work, drawn by the graphics card |
| Links that open a unit card, a building, the Lua guide | each opened a second window of the program |
| A link to another site | caught, ready to be handed to the browser |
| Downloads: the saved log, a file made by the page | saved |
| The folder dialog | in front of the window |
| Started twice | the second one leaves |
| Restart from Settings | a new server took over and the page came back |
| Program files marked as downloaded from the internet | load all the same |
| Clipboard, a file picker | work |
| Closing the window | the server quits and nothing is left |
| The window's process killed | **the server went on running**; since 144e it notices by itself |
| Start | 15 to 33 s to the page, on a PC at full load with the game running. WebView2 was ready in 2 to 4 of them, so the wait is the toolkit's own start. Measure again on a quiet PC |
| Fullscreen, an update with the window open, a second screen with other scaling | not seen yet, all part of 145 |

**What it does to speed.** Nothing is expected to change: it is the engine of Edge and the same
server. The window adds under 1 MB on disk and should take the memory of a browser window of its
own, on top of a browser that is open anyway. That was not measured, nor the start on a quiet PC:
both belong to 145. A faster start is work on the toolkit's own start, and helps the browser too.

**Firefox's trouble with 3D** does not reach the window, which never uses Firefox. It stays for
people who keep the browser, and where WebView2 is missing (*Blank 3D views*, `ROADMAP.md`).

## Phase 144 - Groundwork, inside normal releases

**Built on 2026-12-26**, uncut on `master`. No exe yet. Every piece is worth having without
one. **144c and 144d have to be out at least one release before the exe is.**

| Piece | What it does now |
|---|---|
| 144a | Undo, and *back to here*, look for every backup first. One missing: refused in words, the file and its place named, nothing touched (`transfer._check_backups`). It used to pass over it, still delete the files the job made, and mark the job undone |
| 144b | `UT_DATA_DIR` names the data folder (`config.CONFIG_DIR`). The Log holds backup paths from that folder on and gives full ones; an older record's full path is looked for in the folder as it is now. So does Armory Studio with the sheets it made, which its sessions name in full. `config/updates` stays beside the program: the updater swaps folders and needs the same drive |
| 144c | What the browser kept is kept by the server (`kept.py`, `web/js/kept.js`): card maker sessions, export folders, folded sections, keyframe drafts, when reports were last looked for. A browser that still has some hands it over once |
| 144d | A file missing in `vendor/shell/` no longer stops an update, whose copy puts it back. One that was changed there, or any other file missing, still does (`update_worker.MAY_BE_MISSING`) |
| 144e | `app.py --window N FILE`: port, process and version in FILE, or the reason there is no server, and no message box. Exit codes 6, 7 and 8 for already running, restarting and updating (`startup.py`). No tab, no console settings, and closing a tab does not stop it: the end of process N does, so a killed window leaves nothing behind. Restart and an update start the next server for the same window. Without the flag nothing is different, except that Restart keeps `--no-browser` |
| 144f | NVIDIA's converter is gone. `dxt.py` makes DXT5 in numpy: colours within 8 % of nvcompress's error on twelve of DaC's sheets, cut-out edges closer, in a fifth of the time (a 2048 sheet with its smaller copies takes about 4 s). Skins made by it were seen in a DaC battle in M2EX; no sprite came into view there, so those are not seen yet |
| 144g | 13 program files of numpy and Pillow that nothing uses stay out of the release, and the other Lua versions as before (`UNUSED` in `build_release.py`). A name that is not there any more stops the build. 19 stay, one of them signed by Microsoft |
| 144h | The server runs with `CREATE_NO_WINDOW` in place of `DETACHED_PROCESS`, and `tasklist` is no longer started. `tests/test_no_console_windows.py` reads every place that starts a program |

What 145 can count on: start `runtime\pythonw.exe app.py --port P --window <own process id> <file>`,
wait for the file to name a process that is not the last one's, and open its port. When the
server ends: 0 is Quit, 6 is a server already there (the file says where), 7 and 8 mean the
same file will name the next one, anything else is a fault with its `error` in the file.

## Phases 145 and 146 as built, 2026-12-27

The user: "attach the exe file as well", "mention that the exe is an experimental and lmk if anyone has any issues with
it". So they came before a release with 144 in it was out, and are laid out so that this is safe:

- **The exe is not in the zip.** `M2-GUI-Kit-Setup-<version>-experimental.exe` is a second file of the release. The
  updaters of older versions take the zip by its full name (`updater.select_release`) and never see it.
- **The program sits one folder above the toolkit**, not in `vendor/shell/`: `M2 GUI-Kit.exe` with WebView2's three
  files, and in `toolkit/` the release as it is in the zip. The updater replaces what is in `toolkit/` and cannot reach
  a program that is running, and nothing of an antivirus can stop an update. `vendor/shell/` stays free for 145d, the
  window for portable copies.
- `shell/M2GuiKit.cs`, 400 lines, C# 5, built by the compiler in Windows (`dev/release/build_installer.py`). The few
  words it shows are `shell.*` in the catalogues, read by `ui_lang`.
- The data folder is `%USERPROFILE%\M2 GUI-Kit`; what only the window keeps (WebView2's profile, its size and place)
  is in `%LOCALAPPDATA%\M2 GUI-Kit`.

Tried by a script over WebView2's debugging port, off screen (`--at`, `--data`): the start (3 s to the window, 9 to 13 s
to the page), a second start, a unit and a middle click in windows of their own, links to outside, a download,
fullscreen, Restart, the server killed and started again, the window killed and closed, **an update going in with the
window open** (49 s on a PC at full load), an install into a folder with an umlaut and a space, one over it, and the
uninstall, which leaves the user's data. `test_shell` holds the two sides together.

Not tried: Windows 10, a PC without WebView2, SmartScreen and antivirus programs elsewhere, two screens of different
scaling, folder dialogs. Not built: 145d, taking over a portable copy's data (146b), winget (146d). The exe is not byte
for byte the same from one build to the next (145e), as this compiler stamps the time.

## Phase 145 - The window

| Piece | What | Done when |
|---|---|---|
| 145a | The program, in `shell/`: one copy at a time, a free port, the server started hidden, a start page at once that shows what went wrong when it fails, sharp text on every screen, the server closed with the window | started twice there is one window; closed, no process is left; models draw on an NVIDIA and an AMD card, or the page says why not (`gl3d.js`); the start and the memory are measured on a quiet PC |
| 145b | What the browser did for us: links that open a unit in a new window (`window.open` in `editor.js`, `edrecruit.js`, `cardgen.js` and `healthx.js`, and a middle click), outside links in the user's own browser, downloads (several in a row without a question), fullscreen, folder dialogs in front of the window | each one tried by hand |
| 145c | Hand-overs. The server replaces itself on Restart and on an update, and the update worker starts `python.exe`, not the exe (`update_worker.main`). The window waits for the new server. The programs the server opens (Explorer, Blender, an editor) must outlive the window, so no kill-on-close job object: the server itself stops when the window's process is gone (144e) | Restart, an update and a crash of the server, each with the window open |
| 145d | It goes out in `vendor/shell/`. The launcher .bat (`PORTABLE_BAT` in `build_release.py`) starts it when *Open in its own window* is ticked: off in the first release, on for everybody after one without trouble. No WebView2: the browser, as today. The `:done` label stays, because an old .bat may still be running while it is replaced | an update from v2.4.12 and from the release before, with the .bat still open |
| 145e | The build makes the exe with `dotnet build` only when its source has changed. WebView2's own folder is set outside the program: [its default is beside the exe](https://learn.microsoft.com/en-us/microsoft-edge/webview2/concepts/user-data-folder), and files the updater does not know block every update | two builds in a row hold the same exe, byte for byte |

## Phase 146 - The installer

| Piece | What | Done when |
|---|---|---|
| 146a | An Inno Setup script. It lays down the same tree as the zip, manifest included, so the updater works. A reinstall clears the program folders first, WebView2 is offered where it is missing, and the uninstaller keeps the user's data unless told otherwise | install, update, reinstall and uninstall as a normal user, with a non-English user name, and on Windows 10 without WebView2 |
| 146b | Data from a portable copy: offered at the first start, copied and never moved, without `updates/` | an old change undoes in the installed copy |
| 146c | One installer file, attached unchanged to every release until it has to change. The toolkit it installs brings itself up to date | its checksum is the same on two releases |
| 146d | Optional: `winget install`. A pull request to Microsoft's list, no signature is asked of an .exe installer, and they scan it for viruses | the listing is merged |

`RELEASE.md` gets the new steps when this ships, and stays the only place that has them.

## Phase 147 - The Microsoft Store

| Piece | What | Done when |
|---|---|---|
| 147a | Proof first, on this PC: a test package. No page of Microsoft's says that a bundled Python and WebView2 run inside one. **If they do not, the phase stops here** | the window opens, a save reaches a mod under Steam, the data folder outlives an uninstall |
| 147b | The Store build: no updater of its own (the package is read-only), the GPL text and a link to the source in it | it never offers an update, and the licence opens from it |
| 147c | The page: the name, the game mentioned only in the description and [first thing in it](https://learn.microsoft.com/en-us/windows/apps/publish/store-policies) (10.2.4), "unofficial, not affiliated with SEGA", pictures without the game's art (11.2), a privacy page (10.5.1). That page says what a report sends (`report.py`), that updates are looked for on GitHub, and which map services are asked | the user has read it |
| 147d | Sent in by the user, then a Store update now and then, not with every release | it is in the Store |

The GPL is no obstacle: Microsoft's [agreement](https://learn.microsoft.com/en-us/legal/windows/agreements/app-developer-agreement)
provides for it, and [Krita](https://apps.microsoft.com/detail/9n6x57zgrw96) and
[Inkscape](https://apps.microsoft.com/detail/9pd9bhglfc7h) are there.

## Phase 148 - The free signature

The [SignPath Foundation](https://signpath.org/terms) signs open-source programs with its
own name as the publisher. Between October and December 2026 it turned down four small
projects ([one](https://github.com/Nyxaliths/kovrel/pull/4),
[two](https://github.com/PhyberApex/hibiki/pull/605),
[three](https://github.com/JUhalt/PaperRoute-Tracker/pull/275),
[four](https://github.com/ghaidapy/miftah/pull/106)) for being too little known: stars, forks,
contributors, articles, discussions. They had 0 to 3 stars. This project has 14, and about
5,700 downloads. All four were told they may apply again.

| Piece | What | Done when |
|---|---|---|
| 148a | Everything shipped is open source and says so. `Full Cleaner.bat` goes (no author, no licence; `cleaner.py` does its work), Keyforce gets its licence line, the icon its maker's written yes, `web/img/card_guide.png` is redrawn as our own. The build stops deleting the licences of Pillow, numpy and lupa, and `NOTICE` names all of it. 144f comes before this | every shipped file has a licence |
| 148b | The release built by GitHub from the public source, on [GitHub's own machines](https://docs.signpath.io/trusted-build-systems/github), with Python and the three libraries pinned by checksum. Signing comes before `release-manifest.json`, because a signature changes the file | GitHub's zip passes the same checks as ours |
| 148c | The pages SignPath asks for: a code signing policy, who writes, reviews and approves, the privacy page of 147c. Two-step sign-in for everybody who can push | the README links the pages, and everybody who can push has said yes |
| 148d | Becoming known, then applying: topics on the repository, Discussions, a thread on the modding forums and sites that links to GitHub | accepted |
| 148e | The window, the uninstaller and the installer signed. Each signing is approved by hand, and Inno Setup's uninstaller only [when its version or icon changes](https://jrsoftware.org/ishelp/topic_setup_signeduninstaller.htm) | the installed files show the publisher |

## What only the user can do

**The Store account, before 147c**

1. Know two things first. The developer [agrees](https://learn.microsoft.com/en-us/legal/windows/agreements/app-developer-agreement)
   to defend Microsoft against claims about the app, and an individual account is for publishing ["under your own name"](https://learn.microsoft.com/en-us/windows/apps/publish/partner-center/open-a-developer-account).
   That page does not say whether a nickname can be shown, so look before confirming.
2. Have a personal Microsoft account (a work account is not taken), a government ID, and a
   phone for the photo of it and a selfie. There is no fee.
3. Sign up at <https://storedeveloper.microsoft.com> as an individual. Microsoft speaks of
   [nearly 200 markets](https://blogs.windows.com/windowsdeveloper/2025/09/10/free-developer-registration-for-individual-developers-on-microsoft-store/)
   and no list of countries was found, so signing up is how to find out.
4. Reserve the name in Partner Center and pass on the package identity it shows.
5. Send it in: the package, the page's text and pictures, the address of the privacy page,
   and why the program needs full trust, which Partner Center asks. The review takes
   [up to three business days](https://learn.microsoft.com/en-us/windows/apps/publish/publish-your-app/msix/app-certification-process).

**SignPath, in 148d:** apply at <https://signpath.org/apply>, and later approve each signing.

**A false alarm**, whenever Defender or another antivirus flags the program:

1. Note the detection's name and the exact file. Take that one file, not the installer.
2. Open <https://www.microsoft.com/en-us/wdsi/filesubmission>, choose *Software developer*,
   and sign in so the answer can be followed.
3. Upload the file (50 MB at most), choose *Incorrectly detected as malware/malicious*, give
   the detection's name, and say what the program is, with a link to its source.
4. If the answer is wrong, the result has a contact form for developers.
5. Other makers: [Avast and AVG](https://www.avast.com/report-false-positive),
   [Avira](https://www.avira.com/en/analysis/submit),
   [ESET](https://support.eset.com/en/kb141-submit-a-virus-website-or-potential-false-positive-sample-to-the-eset-lab),
   [McAfee](https://www.mcafee.com/en-us/consumer-support/dispute-detection-allowlisting.html),
   [Norton](https://submissions.norton.com/submitsample),
   [Sophos](https://support.sophos.com/support/s/filesubmission),
   [Trend Micro](https://helpcenter.trendlife.com/en-us/article/tmka-14388).

## Not known yet

- Whether a file that never changes keeps its SmartScreen trust. It follows from Microsoft's
  page, which ties trust to "this specific file", but is not said there.
- Whether Python and WebView2 run in a Store package. 147a finds out.
- The exact words of Store policies 11.2 and 11.12 (other people's content, game mods). They
  were read in summary only: read them again before 147c.
- What Defender makes of the exe on other PCs. The release zip, its folder and two PyInstaller
  test programs all scanned clean, but by a local scan, without Defender's cloud check.
- How SmartScreen treats a program installed with winget.

## If the free routes are not enough

A certificate ends "Unknown publisher" at once and the SmartScreen warning only with time.
Individuals in the US and Canada can use Microsoft's
[Artifact Signing](https://learn.microsoft.com/en-us/azure/artifact-signing/quickstart) for about
$10 a month. Elsewhere the cheapest found is Certum's
[certificate for open-source developers](https://shop.certum.eu/open-source-code-signing-on-simplysign.html),
€49 and by users' accounts bought again every year. Ask Certum first whether it takes the ID.
