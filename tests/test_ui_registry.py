"""Tests for built-in Web interface availability reporting."""
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src" / "launcher"))

import ui_registry  # noqa: E402
from config import Config, DISCORD_SERVER_URL  # noqa: E402


class InterfaceSelectionTests(unittest.TestCase):
    def test_only_web_and_tk_are_builtin(self):
        self.assertEqual([g["id"] for g in ui_registry.BUILTIN_GUIS],
                         ["web", "tk"])

    def test_legacy_qt_modes_map_to_web(self):
        for legacy in ("qt", "gui", "ctk"):
            with self.subTest(legacy=legacy):
                cfg = SimpleNamespace(get_ui_mode=lambda: legacy)
                self.assertEqual(ui_registry.resolve_mode("", cfg), "web")

    def test_unknown_and_missing_custom_fall_back_to_web(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = SimpleNamespace(
                guis_dir=Path(tmp),
                get_ui_mode=lambda: "web",
            )
            self.assertEqual(ui_registry.resolve_mode("custom:missing", cfg),
                             "web")
            self.assertEqual(ui_registry.resolve_mode("unknown", cfg), "web")

    def test_existing_custom_gui_is_kept(self):
        with tempfile.TemporaryDirectory() as tmp:
            guis = Path(tmp)
            (guis / "mygui.py").write_text("def main(ctx): pass\n",
                                          encoding="utf-8")
            cfg = SimpleNamespace(guis_dir=guis, get_ui_mode=lambda: "web")
            self.assertEqual(ui_registry.resolve_mode("custom:mygui", cfg),
                             "custom:mygui")

    def test_config_maps_saved_legacy_modes(self):
        cfg = Config.__new__(Config)
        for legacy in ("qt", "gui", "ctk"):
            with self.subTest(legacy=legacy):
                cfg.settings = {"ui_mode": legacy}
                self.assertEqual(cfg.get_ui_mode(), "web")

    def test_shared_discord_server_url(self):
        self.assertEqual(DISCORD_SERVER_URL, "https://discord.gg/4Vqyp4563W")


class WebAvailabilityTests(unittest.TestCase):
    def test_missing_pywebview(self):
        with patch.object(ui_registry, "_module_available", return_value=False):
            self.assertEqual(
                ui_registry._web_available(),
                (False, "missing pywebview"),
            )

    def test_missing_web_assets(self):
        with patch.object(ui_registry, "_module_available", return_value=True), \
                patch("gui_web.assets.index_exists", return_value=False):
            self.assertEqual(
                ui_registry._web_available(),
                (False, "web assets not built"),
            )

    def test_web_available(self):
        with patch.object(ui_registry, "_module_available", return_value=True), \
                patch("gui_web.assets.index_exists", return_value=True):
            self.assertEqual(ui_registry._web_available(), (True, ""))

    def test_list_guis_reports_web_reason(self):
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(ui_registry, "_web_available",
                             return_value=(False, "missing pywebview")):
            guis = ui_registry.list_guis(SimpleNamespace(guis_dir=Path(tmp)))
        web = next(g for g in guis if g["id"] == "web")
        self.assertFalse(web["available"])
        self.assertEqual(web["reason"], "missing pywebview")


if __name__ == "__main__":
    unittest.main()
