# AGENTS.md

CrewLauncher is a Python 3.10+ desktop launcher for the free itch.io Among Us
client on Windows and Linux. It has a toolkit-free backend and three built-in
front-ends: Web (default, pywebview), Qt (PySide6) and Lite (Tk), plus
user-supplied custom GUIs.

Full details live in `docs/ARCHITECTURE.md` and `docs/DEVELOPMENT.md`.

## Architecture

### Entry chain

1. `src/launcher/main.py` parses `--ui web|qt|tk|custom:<name>` (plus `--web`,
   `--qt`, `--tk`/`--lite`, `--event`, `--version`), takes the single-instance
   lock, resolves the mode via `ui_registry.resolve_mode()` and dispatches.
2. **Web** (`gui_web/main.py`): serves built Astro assets on `127.0.0.1`,
   opens a frameless pywebview window and exposes `LauncherApi` as
   `window.pywebview.api`. Push events go through `window.__clEvent`.
   Missing assets or pywebview fall back to Qt.
3. **Qt** (`main_qt.py` → `gui_qt.window.LauncherApp`): prepares the Qt
   platform with `qt_platform.py` before importing PySide6. If Qt cannot start
   on Linux, falls back to Lite.
4. **Lite** (`main_lite.py` → `gui_tk.app.LauncherLiteApp`): lightweight Tk
   interface.
5. **Custom** GUIs are plain Python files in `<appdata>/IsamAULauncher/guis/`.
   They receive an `AppContext` and must never import built-in GUIs. Contract:
   `DOC/CUSTOM_GUI.md`; starter templates: `src/launcher/resources/custom_*`.

### Shared backend (`src/launcher/*.py`)

Must never import PySide6 or tkinter at module level. Import GUI toolkits
lazily inside functions so Lite and custom GUIs stay lightweight.

| Module | Responsibility |
|--------|----------------|
| `config.py` | `Config` settings, per-user paths, service URLs, branding, `LAUNCHER_VERSION`, pinned `GAME_VERSION_FALLBACK` |
| `game_core.py` | Install / update / launch / stop, CrewFixer extraction, opt-in BepInEx / isam-client helpers; reports through callbacks |
| `network.py` | HTTP sessions, retries, downloads, `DiscordRPC` |
| `platform_utils.py` | Cross-platform data dirs, Wine prefix, Lutris/Steam/desktop helpers |
| `graphics.py` | GPU detection, DRI/NV prime env, Wine binary lookup |
| `file_manager.py` | Zip extraction with progress, file verification, shortcuts |
| `assets_manager.py` | Toolkit-free AU-Assets-Swapper pack manager |
| `mod_inspector.py` | BepInEx plugin metadata, duplicates, missing deps, conflicts |
| `mod_catalog.py` | Remote mod catalog (fresh fetch, no cache), profile `mods.json` metadata (`docs/MOD_CATALOG.md`) |
| `news.py` | Remote announcement: change detection, offline cache, Markdown rendering |
| `seasonal_events.py` | Remote `events.txt` parsing, date/CLI resolution, offline cache |
| `single_instance.py` | Advisory single-instance lock in app data dir |
| `app_restart.py` | Re-exec launcher after UI/theme changes |
| `qt_platform.py` | Qt display backend selection and distro hints |
| `ui_registry.py` | Built-in GUI discovery, custom GUI loading, `AppContext` |

### Web interface (`gui_web/` + `web/`)

- `gui_web/main.py` — pywebview window, lock handling, dev-server mode, callback wiring.
- `gui_web/api.py` — `LauncherApi` JSON-envelope calls, worker threads, shared-state lock.
- `gui_web/events.py` — throttled Python → JS events queued until `api.ready()`.
- `gui_web/assets.py` — bundled asset resolution via loopback HTTP server.
- `web/` — Astro 7 + vanilla TypeScript. No React/Vue. `npm run build` writes
  to `src/launcher/resources/web/` (gitignored). `npm run dev` runs Astro on
  `127.0.0.1:4321`; pass `--dev` to the launcher to use it.
- Views: TS modules in `web/src/scripts/views/`, Astro components in
  `web/src/components/views/`, registered in `web/src/scripts/router.ts`.
- Themes: `web/src/styles/tokens.css`, `themes.css`, `web/src/scripts/theme.ts`;
  8 presets (Aurora, Aurora Light, Forest, Violet, Ember, Slate, Mono, Winter).
- Bridge reuses toolkit-free `gui_qt/profiles.py`, `regions.py`,
  `zipextract.py` and `assets_manager.py`; never imports Qt widgets.
- Mods / Browse Mods are temporarily disabled in Web and Qt (placeholder pages);
  keep their bridge methods and pages in place.

### Qt interface (`gui_qt/`)

- `window/main.py` — `LauncherApp`; pages built in `_build_*` methods.
- Behavior mixins in `window/`: `game_actions.py`, `mod_manager.py`,
  `mod_browser.py`, `region_editor.py`, `updater.py`.
- `window/news.py` — Markdown news viewer.
- `theme.py` + `themes/` — palettes/QSS; `theme_maker.py` for custom themes.
- `dialogs.py` — Settings / About / help; `splash.py`, `video_splash.py`.
- `assets_manager/` — asset-pack page and manager.
- Feature modules: `mod_browser.py`, `mod_details.py`, `mod_warnings.py`,
  `profiles.py`, `regions.py`, `version_picker.py`, `setup_wizard.py`,
  `widgets.py`, `icons.py`, `worker.py`, `zipextract.py`, `game.py`.

For a new Qt screen: page module in `gui_qt/` plus a mixin under
`gui_qt/window/` if it has behavior.

### Lite interface (`gui_tk/`)

`app.py` (single window), `setup_wizard.py`, `settings.py`, `theme.py`,
`util.py`, `news.py`.

### Per-user data

Created by `config.config_data_dir()` (`%APPDATA%\IsamAULauncher`,
`~/.local/share/IsamAULauncher`, `~/Library/Application Support/IsamAULauncher`):

```text
config.json
current_version.txt / game_path.txt
Profiles/          profiles, each with mods.json metadata
guis/              user custom GUIs
cache/             game downloads (mod catalog/downloads are never cached)
logs/launcher.log
```

### Assets and release pipeline

- `DOC/` — user docs, bundled into builds and fetched from raw GitHub URLs; do
  not move or rename.
- `docs/` — developer docs, screenshots, plans.
- `release/` — files served by the update hosting repo (`scripts/sync_release.py`)
  and bundled into builds: `gameversion.txt` (pinned game version),
  `LauncherVersion.txt`, `message.txt`, `events.txt`, `bepmods.zip`, `7z.exe`.
- `isam-client.zip` — repo-root asset downloaded when
  `AUTO_INSTALL_ISAM_CLIENT` is enabled; do not move.
- `build/`, `installer/`, `ux/` — PyInstaller/NSIS/packaging scripts and Linux/
  Windows user installers.
- `archive/` — historical code, never imported or built. See `archive/README.md`.

## Repository map

- `src/launcher/` — main app and shared backend.
- `src/bootstrapper/` — legacy console downloader.
- `web/` — Astro + TypeScript front-end source.
- `tests/` — unittest suite.
- `DOC/`, `docs/` — user and developer documentation.
- `release/` — staged release assets.
- `build/`, `installer/`, `ux/`, `scripts/` — build, packaging, release tooling.
- `archive/` — historical code (never imported or built).
- `au_mods/` — nested checkout of the mod catalog repository (gitignored).

## Commands

### Setup and run

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r src/launcher/requirements.txt
cd web && npm ci && npm run build && cd ..

python src/launcher/main.py                  # default Web interface
python src/launcher/main.py --ui web --dev   # Web + Astro dev server
python src/launcher/main.py --ui qt          # full Qt interface
python src/launcher/main.py --ui tk          # lightweight Lite interface
python src/launcher/main.py --ui custom:mygui
python src/launcher/main.py --event winter   # force seasonal event
python src/launcher/main.py --version
```

Web needs Node.js 22.23.4+ and built Astro assets. On Linux pywebview uses
WebKitGTK when `gi` is installed, otherwise Qt WebEngine (`qtpy`).

### Checks (run before committing)

```bash
ruff check src/launcher                     # lint (config in ruff.toml)
python -m compileall -q src/launcher        # syntax check
python src/launcher/main.py --version       # entry smoke test
python -m unittest discover -s tests -v     # test suite
cd web && npx tsc --noEmit && npm run build # web types + assets
```

Then run the app and exercise the affected screen in `--ui web` (and `--ui qt`
/ `--ui tk` when shared code changes).

### Build

| Target | Command | Output |
|--------|---------|--------|
| Linux launcher | `bash build/build_launcher_linux.sh` | `dist/linux/CrewLauncher/` |
| Linux packages | `bash build/build_packages_linux.sh` | `.deb` / `.rpm` / tarball |
| Windows launcher | `build\build_launcher.bat` | `dist\CrewLauncher\` |
| Windows Lite | `build\build_launcher_lite.bat` | `dist\CrewLauncher_Lite\` |
| Windows installers | `build\build_offline.bat`, `build\build_installer.bat` | `dist\` + NSIS setup |
| cx_Freeze variant | `build\build_launcher_cx.bat` | `dist\CrewLauncher_cx\` |

Linux builds are thin packages using system Python/Qt/pywebview dependencies
and build Web assets via `build/web_assets.sh`. Windows builds are PyInstaller +
NSIS and use system WebView2. CI: CircleCI (`.circleci/config.yml`) for Linux,
AppVeyor (`appveyor.yml`) for Windows; older workflows in `.github/workflows/`.
See `docs/CICD_MIGRATION.md`.

## Rules

- Backend modules (`src/launcher/*.py`, not `gui_*`) must stay free of PySide6
  and tkinter imports at module scope.
- Do not move or rename `DOC/`, `isam-client.zip`, or anything under
  `release/`: builds, raw-GitHub URLs and runtime downloads depend on those
  exact paths.
- Move superseded code to `archive/` instead of deleting it, and add an entry
  to `archive/README.md`.
- Keep `LAUNCHER_VERSION` (`src/launcher/config.py`) in sync with
  `release/LauncherVersion.txt`.
- New release-served assets go in `release/`; user docs in `DOC/`; developer
  docs in `docs/`.
- Never commit build outputs (`dist/`, `build/pkg-work/`, etc.),
  `__pycache__`, `.venv`, `web/node_modules`, `web/dist`,
  `src/launcher/resources/web/`, session dumps or new binaries.
- Tests use `unittest`; add cases under `tests/` (see existing modules for
  patterns).
- Mods and mod browser are intentionally disabled UI-wise; don't remove the
  underlying backend/bridge code.

## Release process

1. Bump `LAUNCHER_VERSION` in `src/launcher/config.py` and
   `release/LauncherVersion.txt` so they match.
2. Commit, then tag with a bare version (`1.0`, `1.0-beta.7`; no `v` prefix).
3. Push the tag — CI builds and uploads artifacts.
4. If `release/` staging changed, run `python scripts/sync_release.py`
   (`--dry-run` to preview).

Game builds are published as releases in `isam-ahmed0/au_mods` with tag = game
version and asset `game.zip`. Pinning a new game version means bumping
`release/gameversion.txt` and publishing a matching release there.

News (`release/message.txt` on the `crew` branch) is a Markdown feed separated
by `---`, newest first; change the `<!-- id: ... -->` marker to force
re-notification. Seasonal events are read from `EVENTS_URL`; the checked-in
`release/events.txt` is an empty template.
