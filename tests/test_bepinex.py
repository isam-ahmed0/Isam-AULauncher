"""Tests for the pinned BepInEx installer and launch requirement."""
import hashlib
import io
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src" / "launcher"))

import bepinex  # noqa: E402
from bepinex import (  # noqa: E402
    BepInExManager, ensure_for_launch, profile_mod_count, runtime_status,
)


class _Config:
    def __init__(self, root):
        self.cache_dir = root / "cache"
        self.profiles_dir = root / "profiles"
        self.cache_dir.mkdir()
        self.profiles_dir.mkdir()

    def get_active_profile(self):
        return "Default"


class _Network:
    def __init__(self, payload=None):
        self.payload = payload
        self.calls = 0

    def download_file(self, url, output_path, progress_callback=None):
        self.calls += 1
        if self.payload is None:
            return False
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(self.payload)
        return True


def _archive(extra=None):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("winhttp.dll", b"loader")
        archive.writestr("doorstop_config.ini", b"enabled = true")
        archive.writestr(".doorstop_version", b"4")
        archive.writestr("changelog.txt", b"changes")
        archive.writestr("BepInEx/core/BepInEx.Unity.IL2CPP.dll", b"il2cpp")
        archive.writestr("BepInEx/core/BepInEx.Core.dll", b"core")
        archive.writestr("dotnet/coreclr.dll", b"runtime")
        archive.writestr("BepInEx/plugins/", b"")
        for name, payload in (extra or {}).items():
            archive.writestr(name, payload)
    return buffer.getvalue()


class BepInExTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.game = self.root / "game"
        self.game.mkdir()
        self.payload = _archive()
        self.sha = hashlib.sha256(self.payload).hexdigest()
        self.patches = patch.multiple(
            bepinex,
            BEPINEX_VERSION="test-version",
            BEPINEX_SHA256=self.sha,
            BEPINEX_ARCHIVE_NAME="test-bepinex.zip",
        )
        self.patches.start()
        self.config = _Config(self.root)

    def tearDown(self):
        self.patches.stop()
        self._tmp.cleanup()

    def _cache(self, payload=None):
        payload = self.payload if payload is None else payload
        cache = self.config.cache_dir / "bepinex" / bepinex.BEPINEX_ARCHIVE_NAME
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_bytes(payload)
        return cache

    def test_install_preserves_plugins_config_and_profile_link(self):
        profile = self.config.profiles_dir / "Default"
        profile.mkdir()
        (profile / "CoolMod.dll").write_bytes(b"mod")
        (profile / "Disabled.dll.disabled").write_bytes(b"disabled")
        (self.game / "BepInEx" / "plugins").parent.mkdir(parents=True)
        (self.game / "BepInEx" / "plugins").symlink_to(
            profile, target_is_directory=True)
        config_file = self.game / "BepInEx" / "config" / "user.cfg"
        config_file.parent.mkdir(parents=True)
        config_file.write_text("keep me", encoding="utf-8")
        old_core = self.game / "BepInEx" / "core" / "Old.Core.dll"
        old_core.parent.mkdir(parents=True)
        old_core.write_bytes(b"old")
        self._cache()

        ok, message = BepInExManager(self.config, _Network()).install(self.game)

        self.assertTrue(ok, message)
        status = runtime_status(self.game)
        self.assertTrue(status["ready"])
        self.assertFalse(status["legacy"])
        self.assertEqual(status["version"], "test-version")
        self.assertTrue((self.game / "winhttp.dll").is_file())
        self.assertFalse(old_core.exists())
        self.assertTrue((self.game / "BepInEx" / "core" / "BepInEx.Core.dll").is_file())
        self.assertTrue((self.game / "dotnet" / "coreclr.dll").is_file())
        self.assertEqual(config_file.read_text(encoding="utf-8"), "keep me")
        self.assertTrue((self.game / "BepInEx" / "plugins").is_symlink())
        self.assertTrue((profile / "CoolMod.dll").is_file())
        self.assertEqual(profile_mod_count(self.config), 1)

    def test_unsafe_archive_is_rejected_without_touching_user_files(self):
        payload = _archive({"../escaped.dll": b"bad"})
        self._cache(payload)
        self.patches.stop()
        self.patches = patch.multiple(
            bepinex,
            BEPINEX_VERSION="test-version",
            BEPINEX_SHA256=hashlib.sha256(payload).hexdigest(),
            BEPINEX_ARCHIVE_NAME="test-bepinex.zip",
        )
        self.patches.start()
        user_file = self.game / "BepInEx" / "config" / "user.cfg"
        user_file.parent.mkdir(parents=True)
        user_file.write_text("keep", encoding="utf-8")

        ok, message = BepInExManager(self.config, _Network()).install(self.game)

        self.assertFalse(ok)
        self.assertIn("unsafe path", message)
        self.assertFalse((self.root / "escaped.dll").exists())
        self.assertEqual(user_file.read_text(encoding="utf-8"), "keep")
        self.assertFalse((self.game / "winhttp.dll").exists())

    def test_bad_download_digest_is_rejected(self):
        network = _Network(b"not a BepInEx archive")

        ok, message = BepInExManager(self.config, network).install(self.game)

        self.assertFalse(ok)
        self.assertIn("failed verification", message)
        self.assertEqual(network.calls, 1)
        self.assertFalse(
            (self.config.cache_dir / "bepinex" / bepinex.BEPINEX_ARCHIVE_NAME).exists())

    def test_runtime_required_only_for_profiles_with_enabled_mods(self):
        network = _Network(self.payload)
        ok, message, installed = ensure_for_launch(self.config, network, self.game)
        self.assertTrue(ok)
        self.assertFalse(installed)
        self.assertEqual(network.calls, 0)

        profile = self.config.profiles_dir / "Default"
        profile.mkdir()
        (profile / "OnlyDisabled.dll.disabled").write_bytes(b"disabled")
        ok, _, installed = ensure_for_launch(self.config, network, self.game)
        self.assertTrue(ok)
        self.assertFalse(installed)
        self.assertEqual(network.calls, 0)

        (profile / "Real.dll").write_bytes(b"mod")
        ok, message, installed = ensure_for_launch(self.config, network, self.game)
        self.assertTrue(ok, message)
        self.assertTrue(installed)
        self.assertEqual(network.calls, 1)
        self.assertTrue(runtime_status(self.game)["ready"])

        # A ready runtime is reused on the next launch.
        ok, _, installed = ensure_for_launch(self.config, network, self.game)
        self.assertTrue(ok)
        self.assertFalse(installed)
        self.assertEqual(network.calls, 1)

    def test_legacy_runtime_is_replaced(self):
        (self.game / "BepInEx" / "core").mkdir(parents=True)
        (self.game / "BepInEx" / "core" / "Legacy.dll").write_bytes(b"old")
        (self.game / "BepInEx" / ".crewlauncher-bepinex.json").write_text(
            json.dumps({"version": "5.4.21", "sha256": "old"}), encoding="utf-8")
        self._cache()

        status = runtime_status(self.game)
        self.assertTrue(status["legacy"])
        self.assertFalse(status["ready"])
        self.assertIn("must be updated", status["reason"])

        ok, message = BepInExManager(self.config, _Network()).install(self.game)
        self.assertTrue(ok, message)
        self.assertFalse((self.game / "BepInEx" / "core" / "Legacy.dll").exists())
        self.assertTrue(runtime_status(self.game)["ready"])


if __name__ == "__main__":
    unittest.main()
