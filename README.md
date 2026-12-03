# Grandchild

**Explains why your computer is slow, in plain English, and fixes the easy things.**

Grandchild is a Windows app for people who've never heard of Task Manager and don't want to. It looks at what's using memory, the processor, storage, start-up time, restarts and updates, and the battery. Then it explains each one in a sentence or two and offers a safe button to fix it.

The name comes from the fact that it's usually a grandchild who gets the call when Nan's laptop is "being slow again". This app is that grandchild, available any time.

![The Overview screen: a speedometer score with a plain-English summary and cards for each part of the computer](docs/screenshots/overview.png)

<details>
<summary>More screenshots</summary>

| | |
|---|---|
| ![Overview in dark mode](docs/screenshots/overview-dark.png) | ![Memory: a colour-coded ring showing which programs use the most](docs/screenshots/memory.png) |
| ![Start-up programs with on and off switches](docs/screenshots/startup.png) | ![Restart and updates, with a calendar showing the last restart](docs/screenshots/restart.png) |
| ![Storage, with safe ways to free up space](docs/screenshots/storage.png) | ![Make it easier to use: bigger text, a bigger mouse pointer and more](docs/screenshots/ease.png) |

</details>

---

## Contents

- [What it does](#what-it-does)
- [What it will and won't change](#what-it-will-and-wont-change)
- [Installing it](#installing-it)
- [Running it from the source code](#running-it-from-the-source-code)
- [How the code is organised](#how-the-code-is-organised)
- [Common changes](#common-changes)
- [Tests](#tests)
- [Building the installer](#building-the-installer)
- [Forking and contributing](#forking-and-contributing)
- [Plans](#plans)
- [Licence](#licence)

## What it does

| Screen | What it shows | One-click fixes |
|---|---|---|
| **Overview** | A 0 to 100 score on a Slow-to-Fast speedometer, a one-sentence summary of what's holding the computer back, and a card for each area. | **Fix the easy things** switches off optional start-up programs and clears old temporary files. The start-up changes can be undone. |
| **Memory** | A ring chart of which programs are using memory, with a short explanation of each. | **Close** a program (the same as clicking its X, so it still asks to save your work), then **Reopen** it. |
| **Processor** | A live graph of the last minute and the busiest programs. | None needed. It explains what's normal. |
| **Storage** | A bar showing what fills the drive: photos, downloads, temporary files, the Recycle Bin and so on. | Empty the Recycle Bin (asks first), clear temporary files over a week old, and open Downloads so you can decide what to delete. |
| **Start-up** | Every program that launches with Windows, marked *Recommended* or *Optional*, with a bar showing the start-up time. | On/off switches, **Apply recommendations** and **Restore original settings**. |
| **Restart and updates** | A calendar showing when the computer was last properly restarted, and which Windows updates are waiting. | **Restart now** (gives a minute's warning), **Restart tonight at 3 AM**, **Cancel**, and a weekly reminder. |
| **Battery** (laptops only) | Charge, time remaining, and battery health compared with when it was new. | Turn on battery saver at 30%, and lower the screen brightness to 70%. |
| **Easier to use** | Windows settings that are normally several menus deep. | Make text bigger, use a bigger mouse pointer, turn off Windows tips and pop-ups, and shortcuts to Night light, quiet hours and microphone testing. |
| **Settings** | Light, dark or system theme, larger text inside Grandchild, a weekly check-up and a restart reminder. | |

The bottom of the sidebar always shows the computer's make and model, Windows version and serial number. That's handy when someone needs to phone for support.

### How it's written

All the wording is meant to sound like a patient friend, never like a manual or a telling-off. It uses the real name of each thing with a short explanation, for example "Memory (RAM) holds the programs and browser tabs you have open." If you change any wording, please keep to that.

## What it will and won't change

Grandchild is built to be safe for people who will click whatever button looks helpful.

- **It never deletes personal files.** For documents, photos and downloads it only opens the folder.
- **It only deletes things Windows treats as disposable:** the Recycle Bin (after asking, because that can't be undone) and files in the user's temporary folder that are over a week old. Files in use are skipped.
- **Start-up switches can be undone.** It uses the same on/off flag as Task Manager's Start-up tab and never deletes start-up entries. It remembers how things were, so **Restore original settings** puts them back.
- **Closing a program is polite.** It sends the same message as clicking the window's X, so unsaved work still gets a "Do you want to save?" prompt. Windows' own processes are never offered for closing.
- **It doesn't need administrator rights.** It installs for the current user only. Start-up entries that belong to all users are shown, but they can only be changed when Grandchild is run as an administrator.
- **It doesn't send any data anywhere.** There are no accounts, no analytics and no internet connection, except Windows Update's own check for waiting updates.

## Installing it

1. Go to the [Releases](../../releases) page and download `Grandchild-Setup-x.y.z.exe`.
2. Run it. It installs for the current user, so it doesn't ask for an administrator password. It adds Grandchild to the Start menu and, if you like, the desktop.
3. Because the installer isn't code-signed yet, Windows SmartScreen may say *"Windows protected your PC"*. Click **More info**, then **Run anyway**.

**Requirements:** Windows 10 or 11 (64-bit). The window is drawn by Microsoft Edge WebView2, which is already part of Windows 11 and almost every up-to-date Windows 10 PC. If the window stays blank, install the [WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/) from Microsoft.

To remove it, use **Settings > Apps > Installed apps > Grandchild > Uninstall**. This also removes the weekly check-up task.

## Running it from the source code

You'll need Python 3.10 or newer.

```bash
git clone https://github.com/<you>/grandchild.git
cd grandchild
python -m venv .venv
.venv\Scripts\activate          # on Mac or Linux: source .venv/bin/activate
pip install -e ".[dev]"
```

Then:

| Command | What happens |
|---|---|
| `python -m grandchild` | Opens the app with this computer's real data (Windows). |
| `python -m grandchild --demo` | Opens the app with made-up example data. Nothing you click changes anything, so it's good for trying things out. |
| `python -m grandchild --serve` | Shows the interface in your web browser at <http://127.0.0.1:8765>, with demo data. This works on **any** computer, including Mac and Linux, and is the quickest way to work on the design. Add `--real` on Windows to use real data. |
| `python -m grandchild --page restart` | Opens on a particular screen. |
| `python -m grandchild --reminder` | What the weekly check-up runs. It opens the app only if something needs attention. |

The interface is plain HTML, CSS and JavaScript with no build step, so you can edit a file and refresh.

## How the code is organised

```
grandchild/
├── app.py                 Starts the window (pywebview), the browser dev server and the command-line options
├── api.py                 Everything the interface can ask for or do. Turns raw facts into plain-English wording
├── core/
│   ├── status.py          Thresholds (when is memory "nearly full"?), the score, and number formatting
│   ├── knowledge.py       Looks up friendly names and advice for programs
│   ├── settings.py        Grandchild's own settings, saved in %APPDATA%\Grandchild\settings.json
│   └── windows_text.py    Tidies up raw Windows text (maker names, update titles, start-up flags)
├── backend/
│   ├── windows.py         Reads facts from Windows and carries out fixes
│   ├── winutil.py         Small Windows helpers (registry, windows, Recycle Bin, PowerShell)
│   └── demo.py            Realistic made-up data, used by --demo, --serve and the tests
├── data/known_apps.json   Friendly names, advice and "keep on" recommendations for common programs
└── web/                   The interface: index.html, app.css (light and dark themes), app.js
packaging/                 PyInstaller recipe, Inno Setup installer script, icon
tests/                     pytest tests (see below)
.github/workflows/ci.yml   Runs the tests on Linux and Windows and builds the installer
```

**How a screen gets its data:** `web/app.js` calls a method on `Api` (for example `get_memory()`). In the installed app the call goes through pywebview. With `--serve` it's a small local web request. `Api` asks the *backend* for raw facts, then adds the status, wording and colours. So all the wording lives in Python, where it can be tested, and all the drawing lives in `app.js`.

**Where facts come from on Windows:** `psutil` (memory, processor, disk, battery, uptime), the registry (start-up programs, settings), PowerShell and CIM (make, model, serial, Windows Update, start-up time), `powercfg` (battery health and battery saver) and a few Windows API calls through `ctypes`. There are no other dependencies.

## Common changes

- **Teach it about a program.** Add an entry to `grandchild/data/known_apps.json`. Use the lower-case program file name without `.exe`, a friendly `name`, a `startup_note`, and `"keep": true` if it should stay on at start-up. This is the easiest way to contribute.
- **Change when something counts as a problem.** The thresholds are at the top of `grandchild/core/status.py`.
- **Change wording.** Most of it is in `grandchild/api.py`, and page introductions are in `grandchild/web/app.js`. Please keep the tone described in [How it's written](#how-its-written).
- **Change colours or spacing.** The colour tokens for both themes are at the top of `grandchild/web/app.css`.
- **Add a new screen.** Add a `get_something()` method to `Api`, a matching method to both backends (`demo.py` and `windows.py`), a view in `VIEWS` in `app.js`, and an entry in `PAGES`.

## Tests

```bash
pip install -e ".[dev]"
python -m playwright install chromium   # only needed once, for the interface tests
python -m pytest
```

- `test_status.py`, `test_windows_text.py`, `test_knowledge_and_settings.py`: the wording, thresholds and text tidying.
- `test_api.py`: every screen and button, using the demo backend.
- `test_server.py`: the `--serve` web server, including that it refuses unknown methods and files outside `web/`.
- `test_ui.py`: opens every screen in a real browser, in light and dark mode, and clicks the main buttons. It's skipped if Playwright isn't installed.
- `test_windows.py`: runs against a real Windows computer and is skipped elsewhere. It only reads information. The one exception adds its own harmless start-up entry, switches it off and on, then removes it.

GitHub Actions runs all of these on Linux and Windows for every push and pull request.

## Building the installer

On Windows:

```powershell
pip install -r requirements.txt pyinstaller
pyinstaller packaging/grandchild.spec --noconfirm      # makes dist\Grandchild\Grandchild.exe
dist\Grandchild\Grandchild.exe --self-test check.json  # quick check that the build works
iscc packaging\installer.iss                           # makes dist\Grandchild-Setup-0.1.0.exe (needs Inno Setup 6)
```

You don't have to build it yourself. Every push to `main` builds the installer on GitHub and attaches it to the workflow run under **Artifacts**. Pushing a tag such as `v0.1.0` also publishes it as a release.

To release a new version:

1. Update `__version__` in `grandchild/__init__.py`, `version` in `pyproject.toml` and the numbers in `packaging/version_info.txt`, and push to `main`.
2. On GitHub, open **Releases > Draft a new release**. Under **Choose a tag**, type the new version, such as `v0.2.0`, and pick **Create new tag on publish**. Add a few lines on what's changed, then click **Publish release**.
3. GitHub builds and tests the installer, then adds `Grandchild-Setup-x.y.z.exe` to the release. This takes about 10 minutes.

If you prefer the command line, `git tag v0.2.0` then `git push origin v0.2.0` does the same thing.

## Forking and contributing

Forks are very welcome. You might want a version in another language, for a particular brand of laptop, or for a charity that helps older people with technology.

1. Fork the repository on GitHub and clone your fork.
2. Follow [Running it from the source code](#running-it-from-the-source-code). `--serve` and `--demo` let you work without touching a real computer's settings.
3. Make your change, add or update a test, and run `python -m pytest`.
4. Open a pull request with a sentence or two on what it changes for the person using it.

Ground rules for changes:

- **Safety first:** anything that removes data must ask first and say plainly that it can't be undone. Prefer changes that can be switched back.
- **Plain English:** no jargon without a short explanation, and never talk down to the reader.
- **Accessible:** use real buttons, keep text contrast high, keep click targets at least 44 pixels, and don't rely on colour alone. Every status also has a word.
- **No tracking:** don't add analytics or anything that sends data off the computer.

## Plans

- **Mac and Linux.** The interface, wording and tests already run anywhere. A new platform needs a backend with the same methods as `backend/windows.py`. `psutil` already covers memory, processor, disk and battery on both.
- **Security check:** confirm Windows Security is on, and warn about two antivirus programs or unwanted "PC cleaner" software.
- **Unused programs:** list programs that haven't been opened in months, with an easy way to uninstall them.
- **Code signing,** so Windows doesn't show the SmartScreen warning.

## Licence

[MIT](LICENSE). The Inter font in `grandchild/web/fonts` is © The Inter Project Authors and is used under the [SIL Open Font License](grandchild/web/fonts/LICENSE.txt).
