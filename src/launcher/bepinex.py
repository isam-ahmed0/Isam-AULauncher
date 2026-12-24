"""BepInEx 6 (Unity IL2CPP) runtime management.

BepInEx is installed into the game directory, not into a profile. Profiles
only own their plugins. The runtime is downloaded from a pinned build, checked
against its SHA-256 digest, and unpacked from a staging directory so a failed
install never leaves a half-replaced runtime behind.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import shutil
import stat
import tempfile
import threading
import time
import zipfile
from pathlib import Path, PurePosixPath

log = logging.getLogger(__name__)

BEPINEX_VERSION = "6.0.0-be.794+54792c7"
BEPINEX_URL = (
    "https://builds.bepinex.dev/projects/bepinex_be/794/"
    "BepInEx-Unity.IL2CPP-win-x64-6.0.0-be.794%2B54792c7.zip"
)
BEPINEX_ARCHIVE_NAME = "BepInEx-Unity.IL2CPP-win-x64-6.0.0-be.794+54792c7.zip"
BEPINEX_SHA256 = "0db23e255f957d8c8e1eb5fa4c3a02487b14b9440eb2864abf30e9ec76ca1f60"

MARKER_REL = Path("BepInEx") / ".crewlauncher-bepinex.json"
ROOT_FILES = (
    "winhttp.dll",
    "doorstop_config.ini",
    ".doorstop_version",
    "changelog.txt",
)
MANAGED_DIRS = ("BepInEx/core", "dotnet")
REQUIRED_RUNTIME_FILES = (
    "winhttp.dll",
    "doorstop_config.ini",
    "BepInEx/core/BepInEx.Unity.IL2CPP.dll",
    "BepInEx/core/BepInEx.Core.dll",
    "dotnet/coreclr.dll",
)
# Runtime-owned paths are replaced on install. Everything else under BepInEx
# (plugins, config, patchers, cache) belongs to the user or a profile.
MANAGED_PATHS = ROOT_FILES + MANAGED_DIRS + (str(MARKER_REL).replace("\\", "/"),)

_INSTALL_LOCK = threading.Lock()


class BepInExInstallError(Exception):
    pass


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def profile_mod_count(config, profile_name: str | None = None) -> int:
    """Count enabled DLL mods in a profile (disabled mods keep another suffix)."""
    profile = Path(config.profiles_dir) / (profile_name or config.get_active_profile())
    if not profile.is_dir():
        return 0
    return sum(
        1
        for path in profile.rglob("*")
        if path.is_file() and path.suffix.lower() == ".dll"
    )


def runtime_status(game_path, version: str | None = None) -> dict:
    """Return whether game_path contains this launcher's supported runtime."""
    version = version or BEPINEX_VERSION
    result = {
        "installed": False,
        "ready": False,
        "version": "",
        "required_version": version,
        "reason": "Game folder is not set.",
        "legacy": False,
    }
    if not game_path:
        return result
    game_path = Path(game_path)
    result["reason"] = "BepInEx is not installed."
    result["legacy"] = (game_path / "BepInEx").exists()

    missing = [
        rel for rel in REQUIRED_RUNTIME_FILES
        if not (game_path / rel).is_file() or (game_path / rel).stat().st_size == 0
    ]
    marker_path = game_path / MARKER_REL
    if marker_path.is_file():
        try:
            marker = json.loads(marker_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            marker = {}
        result["version"] = str(marker.get("version", ""))
        if marker.get("version") == version and marker.get("sha256") == BEPINEX_SHA256:
            if missing:
                result["reason"] = "BepInEx files are incomplete."
                return result
            result["installed"] = True
            result["ready"] = True
            result["legacy"] = False
            result["reason"] = "BepInEx is ready."
            return result
        result["reason"] = f"BepInEx {result['version'] or 'unknown'} must be updated."
        return result

    if missing:
        if result["legacy"]:
            result["reason"] = "An older or incomplete BepInEx installation was found."
        return result
    result["reason"] = "BepInEx is present but was not installed by CrewLauncher."
    return result


def _progress_callbacks(progress_callback=None, status_callback=None):
    def progress(downloaded, total, speed=0):
        if progress_callback and total:
            progress_callback((float(downloaded) / float(total)) * 100.0)

    def status(text, level="info"):
        if status_callback:
            status_callback(text, level)

    return progress, status


class BepInExManager:
    """Download, verify and install the pinned BepInEx runtime."""

    def __init__(self, config, network, url: str = BEPINEX_URL):
        self.config = config
        self.network = network
        self.url = url

    @property
    def cache_path(self) -> Path:
        return Path(self.config.cache_dir) / "bepinex" / BEPINEX_ARCHIVE_NAME

    def status(self, game_path) -> dict:
        return runtime_status(game_path)

    def _valid_archive(self, path: Path) -> bool:
        try:
            return path.is_file() and _sha256(path) == BEPINEX_SHA256
        except OSError:
            return False

    def _download(self, progress=None, status=None) -> Path:
        cache = self.cache_path
        if self._valid_archive(cache):
            if status:
                status("Using cached BepInEx archive.", "info")
            return cache

        cache.parent.mkdir(parents=True, exist_ok=True)
        try:
            cache.unlink(missing_ok=True)
        except OSError:
            pass
        temp = cache.with_name(cache.name + f".{os.getpid()}.part")
        try:
            temp.unlink(missing_ok=True)
        except OSError:
            pass

        if status:
            status("Downloading BepInEx for mod support...", "info")
        if not self.network.download_file(self.url, temp, progress):
            temp.unlink(missing_ok=True)
            raise BepInExInstallError("Could not download BepInEx. Check your connection.")
        if not self._valid_archive(temp):
            temp.unlink(missing_ok=True)
            raise BepInExInstallError("The downloaded BepInEx archive failed verification.")
        os.replace(temp, cache)
        return cache

    @staticmethod
    def _safe_members(archive: zipfile.ZipFile):
        members = {}
        for info in archive.infolist():
            name = info.filename.replace("\\", "/")
            if not name or name.endswith("/"):
                continue
            path = PurePosixPath(name)
            if path.is_absolute() or ".." in path.parts or ":" in path.parts[0]:
                raise BepInExInstallError("The BepInEx archive contains an unsafe path.")
            mode = info.external_attr >> 16
            if stat.S_ISLNK(mode):
                raise BepInExInstallError("The BepInEx archive contains a symbolic link.")
            members[name] = info
        missing = [rel for rel in REQUIRED_RUNTIME_FILES if rel not in members]
        if missing:
            raise BepInExInstallError(
                "The BepInEx archive is missing required files: " + ", ".join(missing))
        return members

    def _extract(self, archive_path: Path, staging: Path):
        with zipfile.ZipFile(archive_path, "r") as archive:
            members = self._safe_members(archive)
            for name, info in members.items():
                target = staging / name
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(info, "r") as source, open(target, "wb") as dest:
                    shutil.copyfileobj(source, dest)

    def install(self, game_path, progress_callback=None, status_callback=None) -> tuple[bool, str]:
        """Install or repair the runtime in game_path. Returns (ok, message)."""
        with _INSTALL_LOCK:
            return self._install_locked(
                game_path, progress_callback, status_callback)

    def ensure(self, game_path, progress_callback=None, status_callback=None) -> tuple[bool, str]:
        """Install only if the supported runtime is not already present."""
        with _INSTALL_LOCK:
            if runtime_status(game_path).get("ready"):
                return True, ""
            return self._install_locked(
                game_path, progress_callback, status_callback)

    def _install_locked(self, game_path, progress_callback=None, status_callback=None):
        if not game_path:
            return False, "Select the game folder first."
        game_path = Path(game_path)
        if not game_path.is_dir():
            return False, "The game folder does not exist."
        if (game_path / "BepInEx").exists() and not (game_path / "BepInEx").is_dir():
            return False, "A file named BepInEx blocks installation in the game folder."

        progress, status = _progress_callbacks(progress_callback, status_callback)
        work = None
        try:
            if status:
                status("Preparing BepInEx...", "info")
            archive = self._download(progress, status)
            work = Path(tempfile.mkdtemp(prefix=".bepinex-install-", dir=str(game_path.parent)))
            staging = work / "staging"
            backup = work / "backup"
            staging.mkdir()
            backup.mkdir()
            self._extract(archive, staging)
            self._apply(game_path, staging, backup)
            if status:
                status("BepInEx installed.", "success")
            return True, "BepInEx installed."
        except (BepInExInstallError, OSError, zipfile.BadZipFile) as exc:
            log.exception("BepInEx install failed")
            return False, f"Could not install BepInEx: {exc}"
        finally:
            if work is not None:
                shutil.rmtree(work, ignore_errors=True)

    @staticmethod
    def _apply(game_path: Path, staging: Path, backup: Path):
        # The game folder can contain a profile junction named BepInEx/plugins.
        # Ensure the parent only; never move or recreate the plugins directory.
        bepinex_dir = game_path / "BepInEx"
        bepinex_dir.mkdir(parents=True, exist_ok=True)
        for keep in ("plugins", "config", "patchers"):
            keep_dir = bepinex_dir / keep
            if not keep_dir.exists() and not keep_dir.is_symlink():
                keep_dir.mkdir(parents=True, exist_ok=True)

        backed_up: list[tuple[Path, Path]] = []
        installed: list[Path] = []
        try:
            # Back up everything this launcher owns, including the marker.
            for rel in MANAGED_PATHS:
                target = game_path / rel
                backup_target = backup / rel
                if target.exists() or target.is_symlink():
                    backup_target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(target), str(backup_target))
                    backed_up.append((target, backup_target))

            for name in ROOT_FILES:
                source = staging / name
                if source.is_file():
                    target = game_path / name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    os.replace(source, target)
                    installed.append(target)

            for rel in MANAGED_DIRS:
                source = staging / rel
                target = game_path / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(source), str(target))
                installed.append(target)

            marker = game_path / MARKER_REL
            temp_marker = marker.with_suffix(".json.tmp")
            temp_marker.write_text(json.dumps({
                "version": BEPINEX_VERSION,
                "sha256": BEPINEX_SHA256,
                "source": BEPINEX_URL,
                "installed_at": time.time(),
            }, indent=2), encoding="utf-8")
            os.replace(temp_marker, marker)
            installed.append(marker)
        except Exception:
            # Remove whatever was installed in this attempt, then restore the
            # previous runtime. User plugins/config were never moved.
            for target in reversed(installed):
                try:
                    if target.is_dir() and not target.is_symlink():
                        shutil.rmtree(target)
                    else:
                        target.unlink(missing_ok=True)
                except OSError:
                    log.exception("Could not clean up failed BepInEx install path %s", target)
            for target, backup_target in reversed(backed_up):
                try:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(backup_target), str(target))
                except OSError:
                    log.exception("Could not restore previous BepInEx path %s", target)
            raise


def ensure_for_launch(
    config,
    network,
    game_path,
    profile_name: str | None = None,
    progress_callback=None,
    status_callback=None,
) -> tuple[bool, str, bool]:
    """Install the runtime when a profile has mods. Returns (ok, message, installed)."""
    if profile_mod_count(config, profile_name) == 0:
        return True, "", False
    manager = BepInExManager(config, network)
    ok, message = manager.ensure(
        game_path, progress_callback=progress_callback, status_callback=status_callback)
    # ensure() returns an empty message when the runtime was already ready.
    return ok, message, bool(ok and message)


def install_runtime(config, network, game_path, progress_callback=None, status_callback=None):
    return BepInExManager(config, network).install(
        game_path, progress_callback=progress_callback, status_callback=status_callback)
