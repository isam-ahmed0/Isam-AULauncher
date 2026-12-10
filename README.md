# CrewLauncher

Linux and Windows launcher for the free Among Us client.

![ss](https://ik.imagekit.io/Isam/Images/crew/image.png)

## Features

- Installs and updates the game version pinned in `release/gameversion.txt`
  from the `isam-ahmed0/au_mods` releases.
- Runs **CrewFixer** after every install/update, or on demand from Home/Tools.
- BepInEx and isam-client are no longer installed automatically (opt-in via
  `AUTO_INSTALL_*` in `src/launcher/config.py`).
- Manages asset profiles, regions and Discord Rich Presence.
- Mods and the mod browser are temporarily disabled (coming back soon).

Sign-in is handled by the game itself; the launcher does not manage accounts.

## Disclaimer

This is not affiliated with Innersloth or Among Us.

This is a temporary fix.
This uses CrewFix.

This project is made by the help of AI.
## License

[Community Use License (CUL)](https://github.com/isam-ahmed0/Isam-AULauncher?tab=License-1-ov-file)
