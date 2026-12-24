"""Tests for main.py interface dispatch and fallback order."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src" / "launcher"))

import main as launcher_main  # noqa: E402
import ui_registry  # noqa: E402


def _config(mode="web"):
    return SimpleNamespace(
        get_ui_mode=lambda: mode,
        guis_dir=Path("/nonexistent"),
    )


class MainDispatchTests(unittest.TestCase):
    def _run(self, argv, mode="web", web_rc=0):
        cfg = _config(mode)
        with patch("config.Config", return_value=cfg), \
                patch("single_instance.ensure_single_instance",
                      return_value=object()), \
                patch.object(launcher_main, "_run_web",
                             return_value=web_rc) as run_web, \
                patch.object(launcher_main, "_notice"), \
                patch("main_lite.main", return_value=0) as lite_main:
            rc = launcher_main.main(argv)
        return rc, run_web, lite_main

    def test_web_success_does_not_start_lite(self):
        rc, run_web, lite_main = self._run([])
        self.assertEqual(rc, 0)
        run_web.assert_called_once()
        lite_main.assert_not_called()

    def test_web_failure_falls_back_to_lite(self):
        rc, run_web, lite_main = self._run([], web_rc=2)
        self.assertEqual(rc, 0)
        run_web.assert_called_once()
        lite_main.assert_called_once()

    def test_explicit_tk_skips_web(self):
        rc, run_web, lite_main = self._run(["--tk"])
        self.assertEqual(rc, 0)
        run_web.assert_not_called()
        lite_main.assert_called_once()

    def test_legacy_cli_qt_runs_web(self):
        rc, run_web, lite_main = self._run(["--ui", "qt"])
        self.assertEqual(rc, 0)
        run_web.assert_called_once()
        lite_main.assert_not_called()

    def test_failed_custom_gui_falls_back_to_web(self):
        cfg = _config("web")
        with patch("config.Config", return_value=cfg), \
                patch("single_instance.ensure_single_instance",
                      return_value=object()), \
                patch.object(ui_registry, "resolve_mode",
                             return_value="custom:broken"), \
                patch.object(ui_registry, "run_custom_gui",
                             side_effect=RuntimeError("boom")), \
                patch.object(launcher_main, "_run_web",
                             return_value=0) as run_web, \
                patch.object(launcher_main, "_notice"), \
                patch("main_lite.main", return_value=0) as lite_main:
            rc = launcher_main.main([])
        self.assertEqual(rc, 0)
        run_web.assert_called_once()
        lite_main.assert_not_called()


if __name__ == "__main__":
    unittest.main()
