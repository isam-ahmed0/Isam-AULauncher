"""CrewLauncher - main entry point.

Interface selection (first match wins):

- ``--ui web|tk|custom:<name>``  explicit choice
- ``--web`` / ``--tk`` (``--lite``)  shortcuts
- ``--event winter``            force a seasonal event on for testing
- config ``ui_mode``            saved preference (Settings > Interface)
- default                      Web (pywebview)

The default Web interface falls back to the lightweight Lite (tkinter)
interface when pywebview or the built Web assets are unavailable. Custom GUIs
are plain Python files in ``<appdata>/IsamAULauncher/guis/`` - see
``DOC/CUSTOM_GUI.md``.
"""
import os
import sys
import argparse
import logging


def _ensure_import_path():
    """Make the launcher modules importable when run as a script."""
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        sys.path.insert(0, here)


_ensure_import_path()

from config import APP_NAME, LAUNCHER_VERSION  # noqa: E402


def _notice(title, text):
    """Best-effort graphical notice; falls back to stderr."""
    try:
        import tkinter as tk
        from tkinter import messagebox
        root = tk.Tk()
        root.withdraw()
        messagebox.showinfo(title, text)
        root.destroy()
        return
    except Exception:
        pass
    print(f"{title}: {text}", file=sys.stderr)


def _parse_args(argv):
    parser = argparse.ArgumentParser(prog="CrewLauncher", description=APP_NAME)
    parser.add_argument("--ui", default=None,
                        help="Interface to start: web, tk or custom:<name>")
    parser.add_argument("--tk", "--lite", "-tk", "-lite", dest="tk",
                        action="store_true", help="Use the Lite (tkinter) interface")
    parser.add_argument("--web", dest="web",
                        action="store_true", help="Use the Web (pywebview) interface")
    parser.add_argument("--gui-2", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--event", default=None, metavar="NAME",
                        help="Force a seasonal event on (e.g. winter; 'none' disables)")
    parser.add_argument("--version", action="store_true",
                        help="Print version and exit")
    args, rest = parser.parse_known_args(argv)
    args.rest = rest
    return args


def _run_custom(mode, config):
    """Run a custom GUI. Returns True on success, False if no entry point,
    or the exception when loading/running failed."""
    from ui_registry import run_custom_gui
    try:
        return run_custom_gui(mode, config)
    except Exception as e:
        logging.exception("Custom GUI failed to start")
        return e


def _run_web(args, lock_held):
    """Run the Web interface. Returns its exit code (0 on success)."""
    from gui_web.main import main as web_main
    web_argv = list(args.rest)
    if args.event is not None:
        web_argv += ["--event", args.event]
    try:
        return web_main(web_argv, lock_held=lock_held)
    except Exception as e:
        logging.exception("Web interface failed to start")
        _notice(APP_NAME,
                "The web interface could not start.\n\n"
                f"{type(e).__name__}: {e}\n\n"
                "Starting the Lite interface instead.")
        return 1


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    args = _parse_args(argv)

    if args.version:
        print(f"{APP_NAME} {LAUNCHER_VERSION}")
        return 0

    if args.gui_2:
        _notice(APP_NAME, "Dear PyGui is no longer supported.\n"
                          "Please use the default Web interface.")
        return 0

    from config import Config
    from single_instance import ensure_single_instance
    config = Config()
    lock = ensure_single_instance(config)  # keep alive for the whole process
    if lock is None:
        return 0

    cli_mode = (args.ui or "").strip()
    if not cli_mode:
        if args.web:
            cli_mode = "web"
        elif args.tk:
            cli_mode = "tk"

    from ui_registry import resolve_mode
    mode = resolve_mode(cli_mode, config)

    if mode.startswith("custom:"):
        result = _run_custom(mode, config)
        if result is True:
            return 0
        detail = ""
        if isinstance(result, BaseException):
            detail = f"\n\nReason: {type(result).__name__}: {result}"
        _notice(APP_NAME,
                "The custom GUI could not be started (see the launcher log)."
                f"{detail}\n\nStarting the Web interface instead.")
        mode = "web"

    if mode == "web":
        rc = _run_web(args, lock_held=True)
        if rc == 0:
            return 0
        # rc 2/3 = pywebview or the built assets are missing; the reason has
        # already been printed to stderr. Fall through to Lite.
        logging.warning("Web interface unavailable (code %s); falling back to Lite", rc)

    from main_lite import main as lite_main
    return lite_main(args.rest, lock_held=True)


if __name__ == "__main__":
    raise SystemExit(main())
