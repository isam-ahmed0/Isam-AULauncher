# Archive

Historical code kept for reference only. **Nothing in this folder is imported,
built, packaged or shipped.** The build scripts, installers and CI only look at
`src/`, `release/`, `DOC/`, `ux/` and the repository root.

Everything here is still available in the Git history as well.

| Item | What it was | Why it is archived |
|------|-------------|--------------------|
| `gui_qt-legacy/` | The previous PySide6 interface (pre-redesign) | Replaced by `gui_qt/` (also archived); nothing imports it |
| `gui_qt/`, `main_qt.py`, `qt_platform.py` | Standalone PySide6 interface, entry point and display backend helper | Replaced by Web (default) with Lite (Tk) fallback; shared `ProfileManager` and `RegionManager` moved to `src/launcher/profiles.py` and `src/launcher/regions.py` |
| `GUI_REFERENCE.md` | Reference documentation for the Qt interface | The standalone Qt frontend was archived |
| `gui_ctk/` | CustomTkinter interface prototype (+ `main_ctk.py` entry) | Never finished; custom interfaces now use `--ui custom:<name>`. Imports are relative to `src/launcher/`, so it does not run from here |
| `dummy/` | Layout sketch (`sidebar-and-game.py`) used while designing the UI | Design scratch file |
| `circleci-draft/` | Older CircleCI draft config | Superseded by `.circleci/config.yml` |
| `setup-useless.sh` | Early draft of `ux/setup.sh` | Superseded by `ux/setup.sh` |
| `itch-login/` | Itch Login Fixer app, launcher OAuth flow (`itch_oauth.py`, `itch_auth.py`), Qt/Tk login dialogs and the Qt profile page | Login is no longer launcher-managed; the game now handles sign-in itself and builds never include the fixer |
