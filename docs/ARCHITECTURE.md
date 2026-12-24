# Architecture

CrewLauncher is a Python 3 desktop app. One **toolkit-free backend** does all
the real work (downloads, game process, config), and two front-ends sit on
top of it: a modern pywebview interface (the default) and a lightweight Tk
"Lite" interface (the automatic fallback). Users can also supply their own
interface as a plain Python file (see [../DOC/CUSTOM_GUI.md](../DOC/CUSTOM_GUI.md)).

```text
src/launcher/main.py            entry point + interface selection
    |
    +-- gui_web/main.py         Web front-end  -> gui_web/ (pywebview, default)
    |   +-- web/                Astro + TypeScript UI (built -> resources/web)
    +-- main_lite.py            Lite front-end -> gui_tk/  (tkinter/ttk, fallback)
    +-- ui_registry.py          custom:<name>  -> user's file in <appdata>/guis/
    |
    +---------------- shared backend (no GUI imports ever) ----------------+
    |  config.py         settings, per-user paths, URLs, branding          |
    |  game_core.py      install / update / launch / stop, CrewFixer        |
    |  network.py        HTTP helpers, downloads, Discord RPC              |
    |  platform_utils.py OS paths, Wine prefix, Lutris/Steam lookups       |
    |  graphics.py       GPU selection, Wine binary resolution (Linux)     |
    |  file_manager.py   zip extraction, verify, shortcuts                 |
    |  profiles.py       per-profile mod enable/disable and ordering       |
    |  regions.py        Among Us regionInfo.json read/write               |
    |  mod_inspector.py  BepInEx DLL scanning (dupes/deps/metadata)        |
    |  single_instance.py / app_restart.py                                 |
    +----------------------------------------------------------------------+
```

## Entry chain

1. `main.py` parses `--ui web|tk|custom:<name>` (`--web` / `--tk` are
   shortcuts), acquires the single-instance lock, resolves the mode via
   `ui_registry.resolve_mode()` and dispatches. Legacy saved Qt modes
   (`qt`, `gui`, `ctk`) map to Web.
2. `gui_web/main.py` serves the built Astro assets on 127.0.0.1, opens a
   frameless pywebview window, exposes `LauncherApi` as `window.pywebview.api`
   and pushes backend events with `window.__clEvent`. Missing assets or an
   unavailable pywebview makes `main.py` fall through to Lite. On Linux,
   pywebview uses WebKitGTK when available and otherwise Qt WebEngine as an
   embedded renderer (`qtpy`); this is not a separate launcher interface.
3. `main_lite.py` runs `gui_tk.app.LauncherLiteApp` (also the fallback when a
   custom GUI fails to load).
4. Custom GUIs are loaded by `ui_registry.run_custom_gui()` and receive an
   `AppContext` (config + network + game core). They never import the built-in
   GUIs.

## Backend modules (`src/launcher/`)

| Module | Responsibility |
|--------|----------------|
| `config.py` | `Config` class (settings JSON, game path, version, profiles), all service URLs, the pinned game version (`release/gameversion.txt` + `GAME_VERSION_FALLBACK`), `APP_NAME` / `LAUNCHER_VERSION` branding |
| `game_core.py` | `GameCore`: download game releases from `isam-ahmed0/au_mods`, update/install/launch/stop, CrewFixer extraction; BepInEx / `isam-client` helpers are opt-in (`AUTO_INSTALL_*` in `config.py`). Reports through callbacks only (`on_status`, `on_progress`, `on_started`, `on_stopped`) |
| `network.py` | `NetworkManager` (sessions, retries, progress, text/JSON fetch), `DiscordRPC` |
| `platform_utils.py` | Cross-platform data dirs, Wine prefix discovery, Lutris/Steam/desktop integration helpers |
| `graphics.py` | `lspci` GPU detection, `DRI_PRIME`/`__NV_PRIME_RENDER_OFFLOAD` env, Wine binary lookup |
| `file_manager.py` | Extract zips with progress, file verification helpers |
| `profiles.py` | `ProfileManager`: isolated mod profiles, enable/disable (`.disabled`), ordering and metadata |
| `regions.py` | `RegionManager`: read/write Among Us `regionInfo.json` |
| `assets_manager.py` | Toolkit-free AU-Assets-Swapper pack manager used by the Web interface (packs, files, metadata, active config, zip import/export) |
| `bepinex.py` | Pinned BepInEx 6 IL2CPP download/verification, install and repair, launch requirement checks |
| `mod_inspector.py` | Reads BepInEx plugin metadata; finds duplicates, missing deps, incompatibilities |
| `mod_catalog.py` | Remote mod catalog: fetch a JSON manifest fresh on every load (no cache), install/reinstall/remove mods into profiles from fresh downloads, per-profile `mods.json` metadata (see [MOD_CATALOG.md](MOD_CATALOG.md)) |
| `single_instance.py` | Cross-platform advisory lock in the app data dir |
| `news.py` | Remote announcement (`MESSAGE_URL`): fetch, change detection via seen-hash/`<!-- id -->` marker, offline cache, Markdown→plain text for Tk |
| `seasonal_events.py` | Generic `release/events.txt` parser (`name: YYYY-MM-DD`), date/CLI resolution, cached offline fallback and effective event theme |
| `app_restart.py` | Re-exec the launcher (used after UI/theme changes) |
| `ui_registry.py` | Builtin GUI list, custom GUI discovery/loading, `AppContext` |

**Rule:** nothing under the backend may import PySide6 or tkinter, so Lite and
custom GUIs stay lightweight. GUI imports are always inside functions.

## Web interface (`src/launcher/gui_web/` + `web/`)

- `main.py` — pywebview window (frameless, custom drag region), lock, dev-server
  handling and backend callback wiring.
- `api.py` — `LauncherApi`: fast JSON envelope calls from JavaScript, worker
  threads for network/disk work, one lock around shared config/game state.
- `events.py` — throttled Python → JS event push (queued until the page calls
  `api.ready()`).
- `assets.py` — resolves bundled assets and serves them from a loopback HTTP
  server so ES modules behave the same in dev and in frozen builds.
- `web/` — Astro 7 project: layouts/components plus vanilla TypeScript
  (`scripts/bridge.ts`, `store.ts`, `events.ts`, `router.ts`, `views/`). No React,
  Vue or framework runtime. `npm run build` writes to
  `src/launcher/resources/web/` (gitignored). `npm run dev` starts Astro at
  `http://127.0.0.1:4321`; pass `--dev` to load it instead of the build.

`web/src/styles/tokens.css` holds the base design tokens and `themes.css`
defines eight self-contained presets (Aurora, Aurora Light, Forest, Violet,
Ember, Slate, Mono and Winter), each with its own button recipes rather than a
single shared style. `web/src/scripts/theme.ts` owns the registry, maps legacy
`dark`/`light` values and writes `data-theme` on `<html>`; Settings renders a
live gallery and persists through `settings_set("web_theme", id)`.

The remote `EVENTS_URL` (the same raw-GitHub host as `message.txt`) is the only
event source; the checkout's `release/events.txt` is a date-free template.
`--event winter` overrides the hosted file for testing; `--event none` suppresses
all event visuals for that launch. The Winter preset card, event status and
effects/background switches are hidden from Settings unless an event is active.
Outside an event the snow canvas, frost CSS and background are inert: saved
choices are retained but never paint or animate without `events.txt` or
`--event <name>`.

The web screens cover: Home (install/update/launch/stop, progress, version
picker, folder inspection, home card, Discord invite), Regions
(add/apply/ping/reset), News (live feed with offline cache), Settings (web
themes, interface choice, Wine/GPU, behavior toggles), Updates (game/launcher
checks with skip), Assets (AU-Assets-Swapper packs with add files/folder,
activate, info, rename, duplicate, import/export), Mods (profiles, installed
plugins, BepInEx install/repair), Browse Mods (remote catalog install/remove)
and About (versions, links, log tail). The Python bridge reuses the
toolkit-free `profiles.py`, `regions.py` and `assets_manager.py` helpers; it
never imports Qt widgets.

## Tk interface (`src/launcher/gui_tk/`)

- `app.py` — `LauncherLiteApp` (single window: install/play/uninstall, Discord
  invite, settings, Discord RPC). Used when Web cannot start or when Lite is
  selected explicitly.
- `setup_wizard.py`, `settings.py`, `theme.py`, `util.py`.
- `news.py` — `NewsDialog`: shows the remote announcement with clickable links.

## Other executables

| Folder | Executable | Purpose |
|--------|-----------|---------|
| `src/bootstrapper/` | `bootstrapper.py` | Legacy console downloader kept for old installs |

## Per-user data

Created by `config.config_data_dir()` (`%APPDATA%\IsamAULauncher`,
`~/.local/share/IsamAULauncher`, `~/Library/Application Support/IsamAULauncher`):

```text
config.json        settings
current_version.txt / game_path.txt
Profiles/          launcher profiles (each has a mods.json with mod metadata)
guis/              user custom GUIs (see DOC/CUSTOM_GUI.md)
cache/             game downloads (mod catalog/downloads are never cached)
logs/launcher.log  log file
```

## Assets and release pipeline

- `DOC/` is bundled into the build and also fetched from raw GitHub URLs, so
  its path must not change.
- `release/` mirrors files served by the update hosting repo (see
  `scripts/sync_release.py`); `7z.exe` and `gameversion.txt`
  (the pinned game version) are also inputs to builds and installers.
- `isam-client.zip` in the repo root is downloaded by `game_core.py` when the
  optional `AUTO_INSTALL_ISAM_CLIENT` path is enabled; do not move it.
- `archive/` contains historical code that is never imported or built.
