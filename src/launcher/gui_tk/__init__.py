"""CrewLauncher Lite — lightweight tkinter front-end.

Reuses the same toolkit-free backend as the Web interface (``config``,
``network``, ``file_manager``, ``platform_utils``, ``game_core``) and is the
automatic fallback when the Web interface cannot start.
"""
from gui_tk.app import LauncherLiteApp

__all__ = ["LauncherLiteApp"]
