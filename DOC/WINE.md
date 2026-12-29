# Wine / Proton setup for CrewLauncher

CrewLauncher uses a Wine or Proton runner on Linux to run Among Us. The
launcher does not install or modify Wine, Steam or your existing prefixes.

## Runner choices

The **Settings → Wine / Proton** dropdown lists every detected runner:

- **Wine** — `wine`, `wine-staging`, Lutris, Bottles, Heroic and custom builds.
- **Proton** — the `proton` script from GE-Proton / Steam Proton compatibility
  tools, including:
  `~/.local/share/Steam/compatibilitytools.d/<name>/proton`.

When the dropdown is set to **Auto-detect**, a detected Proton script is
preferred, otherwise the first Wine binary is used. Select a specific entry to
override that choice.

For GE-Proton, pick the `proton` script itself, for example:

```
/home/isam/.local/share/Steam/compatibilitytools.d/GE-Proton11-11-x86_64/proton
```

CrewLauncher runs it as `proton run "Among Us.exe"` with Steam's compat
variables set. The `files/bin/wine` binary inside the same folder is still
listed as a plain Wine runner if you want to avoid Proton's Steam wrapper;
older configs that pointed at that internal binary are upgraded to the
`proton` script automatically.

## Install a runner

Install Wine with your distribution's package manager (see
https://wiki.winehq.org/Download), or keep a Proton/GE-Proton build installed
through Steam. Confirm plain Wine with:

```sh
wine --version
```

## The default prefix

The launcher's game and its config files all use one prefix:

- `$WINEPREFIX` if that environment variable is set, otherwise
- `~/.amongus/pfx`

`~/.amongus` is the Proton **compat data root**. Proton stores its real Wine
prefix in the `pfx` child. An advanced override is still possible by setting
`wine_prefix` in `config.json`. The prefix is read-only in the GUI. For Proton,
set `STEAM_COMPAT_DATA_PATH` before starting the launcher if you want to use a
different compat root; otherwise `~/.amongus` is used.

The launcher never runs `wineboot`, `winetricks` or any command that rebuilds
the prefix.

## GPU selection

On first Linux run (and anytime in **Settings → Graphics**), pick the GPU the
game should use. The launcher injects these environment variables:

| GPU choice                | Environment variables injected |
|---------------------------|--------------------------------|
| System default (auto)     | *(none)* — system decides      |
| NVIDIA discrete           | `__NV_PRIME_RENDER_OFFLOAD=1`, `__GLX_VENDOR_LIBRARY_NAME=nvidia`, `__VK_LAYER_NV_optimus=NVIDIA_only`, `DRI_PRIME=1` |
| AMD / Intel discrete      | `DRI_PRIME=pci-...` (PCI id)   |

## Running Among Us

The launcher runs either:

```sh
WINEDLLOVERRIDES="version=n,b;winmm=n,b;winhttp=n,b" wine "Among Us.exe"
```

or, for a Proton runner:

```sh
STEAM_COMPAT_DATA_PATH=~/.amongus \
STEAM_COMPAT_CLIENT_INSTALL_PATH=<steam root> \
WINEDLLOVERRIDES="version=n,b;winmm=n,b;winhttp=n,b" \
proton run "Among Us.exe"
```

with the selected GPU variables. No Lutris is involved. Sign in to Among Us
inside the game.

## DLL overrides (`version`, `winmm`, `winhttp`)

CrewFixer extracts its own native `winmm.dll` into the game folder, BepInEx
uses `winhttp.dll`, and mods may provide a native `version.dll`. The launcher
always sets:

```
WINEDLLOVERRIDES=version=n,b;winmm=n,b;winhttp=n,b
```

`n,b` tells Wine/Proton to try the **native** (game-folder) DLL first and fall
back to the builtin one. If you already export `WINEDLLOVERRIDES` for other
DLLs, the launcher appends whichever of these entries are missing (or leaves
your existing entry for that DLL alone). The value is also baked into desktop
shortcuts. Without these overrides the game may ignore CrewFixer's DLL or
game-folder proxy DLLs.

## Desktop shortcut

**Create Shortcut** writes a freedesktop `.desktop` file with the selected GPU
variables, runner path and Proton compat variables baked in, so launching from
the desktop uses the same settings.

## Troubleshooting

- **Runner not found** — install Wine or point the dropdown at a `proton`
  script.
- **Wrong prefix** — check `$WINEPREFIX`, the `wine_prefix` value in
  `config.json`, and (for Proton) `STEAM_COMPAT_DATA_PATH`.
- **Wrong GPU** — open Settings → Graphics, pick the correct GPU, re-launch.
- **Logs** — `~/.local/share/IsamAULauncher/logs/launcher.log`.
