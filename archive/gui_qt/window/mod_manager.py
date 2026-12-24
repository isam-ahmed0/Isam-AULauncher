import logging
from pathlib import Path

from PySide6.QtWidgets import (
    QMessageBox, QInputDialog, QListWidgetItem, QFileDialog,
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor

from file_manager import FileManager
from gui_qt.mod_details import ModInfoDialog
import gui_qt.theme as theme


class ModManagerMixin:
    # ------------------------------------------------------------------ profiles
    def _refresh_profile_list(self):
        """Reload profile combo box and update active profile label."""
        self._profile_combo.blockSignals(True)
        self._profile_combo.clear()
        profiles = self.profile_mgr.list_profiles()
        self._profile_combo.addItems(profiles)
        active = self.config.get_active_profile()
        idx = self._profile_combo.findText(active)
        if idx >= 0:
            self._profile_combo.setCurrentIndex(idx)
        self._profile_combo.blockSignals(False)
        self._update_profile_label()
        self._cb_refresh_mods()
        if hasattr(self, "_refresh_home_mods_card"):
            self._refresh_home_mods_card()

    def _update_profile_label(self):
        active = self.config.get_active_profile()
        self._profile_active_label.setText(f"Active profile: {active}")
        self._profile_active_label.setObjectName("infoText")
        self._profile_active_label.style().polish(self._profile_active_label)

    def _on_profile_selected(self, name):
        """When user selects a different profile in the combo (not the active one)."""
        if not name:
            return
        active = self.config.get_active_profile()
        if name != active:
            self._profile_active_label.setText(f"Selected: {name}  (click Switch to activate)")
            self._profile_active_label.setObjectName("statusText")
            self._profile_active_label.style().polish(self._profile_active_label)
        else:
            self._update_profile_label()
        self._cb_refresh_mods()

    def _cb_create_profile(self):
        name, ok = QInputDialog.getText(self.window, "Create Profile", "Profile name:")
        if not ok or not name.strip():
            return
        name = name.strip()
        if not self.profile_mgr.create_profile(name):
            QMessageBox.warning(self.window, "Error", f"Could not create profile '{name}'.\nIt may already exist.")
            return
        self._refresh_profile_list()
        self.config.set_active_profile(name)
        gp = self.config.get_game_path()
        if gp:
            self.profile_mgr.switch_to(name, gp)
        self._refresh_profile_list()

    def _cb_rename_profile(self):
        name = self._profile_combo.currentText()
        if not name:
            return
        new_name, ok = QInputDialog.getText(self.window, "Rename Profile", "New name:", text=name)
        if not ok or not new_name.strip() or new_name.strip() == name:
            return
        new_name = new_name.strip()
        if not self.profile_mgr.rename_profile(name, new_name):
            QMessageBox.warning(self.window, "Error", f"Could not rename to '{new_name}'.\nName may already exist.")
            return
        active = self.config.get_active_profile()
        if active == name:
            self.config.set_active_profile(new_name)
            gp = self.config.get_game_path()
            if gp:
                self.profile_mgr.switch_to(new_name, gp)
        self._refresh_profile_list()

    def _cb_delete_profile(self):
        name = self._profile_combo.currentText()
        if not name:
            return
        active = self.config.get_active_profile()
        if name == active:
            QMessageBox.warning(self.window, "Error", "Cannot delete the active profile.\nSwitch to another profile first.")
            return
        reply = QMessageBox.question(
            self.window, "Confirm",
            f"Delete profile '{name}' and all its mods?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        if self.profile_mgr.delete_profile(name, active):
            self._refresh_profile_list()

    def _cb_switch_profile(self):
        name = self._profile_combo.currentText()
        if not name:
            return
        gp = self.config.get_game_path()
        if not gp:
            QMessageBox.warning(self.window, "Error", "Game not installed!")
            return
        if self.game.is_running:
            QMessageBox.warning(self.window, "Error", "Close Among Us before switching profiles!")
            return
        if not self.profile_mgr.switch_to(name, gp):
            QMessageBox.warning(self.window, "Error", f"Failed to switch to profile '{name}'.")
            return
        self.config.set_active_profile(name)
        self._refresh_profile_list()
        self._set_status(f"Switched to profile: {name}", "success")

    def _run_first_time_migration(self):
        """If no profiles exist yet, create defaults from existing plugins."""
        gp = self.config.get_game_path()
        if not gp:
            return
        profiles = self.profile_mgr.list_profiles()
        if profiles:
            return
        active = self.profile_mgr.ensure_first_profiles(gp)
        if active:
            self.config.set_active_profile(active)
            self._refresh_profile_list()

    # ------------------------------------------------------------------ mods in profile
    def _refresh_bepinex_status(self):
        """Show whether the game folder has the required BepInEx runtime."""
        if not hasattr(self, "_bepinex_status_label"):
            return
        from bepinex import profile_mod_count, runtime_status
        gp = self.config.get_game_path()
        status = runtime_status(gp)
        mods = profile_mod_count(self.config)
        active = self.config.get_active_profile()
        label = self._bepinex_status_label
        button = self._bepinex_install_btn
        button.setEnabled(bool(gp and gp.is_dir()) and self.game.is_running is False)

        if not gp or not gp.is_dir():
            text = "BepInEx: set the game folder to enable mod support."
            style = "mutedText"
        elif status.get("ready"):
            text = f"BepInEx {status['version']} is ready for modded profiles."
            style = "successText"
            button.setText("Repair BepInEx")
        elif mods:
            text = (f"{status.get('reason', 'BepInEx is missing.')} "
                    f"Required before launching '{active}'.")
            style = "dangerText"
            button.setText("Install BepInEx")
        else:
            text = (f"{status.get('reason', 'BepInEx is not installed.')} "
                    "It installs automatically when you launch a profile with mods.")
            style = "mutedText"
            button.setText("Install BepInEx")
        label.setText(text)
        if label.objectName() != style:
            label.setObjectName(style)
            label.style().polish(label)

    def _cb_install_bepinex(self):
        gp = self.config.get_game_path()
        if not gp or not gp.is_dir():
            QMessageBox.warning(self.window, "Error", "Set a valid game folder first.")
            return
        if self.game.is_running:
            QMessageBox.warning(self.window, "Error", "Close Among Us before installing BepInEx.")
            return
        from bepinex import install_runtime

        label = self._bepinex_status_label
        button = self._bepinex_install_btn
        button.setEnabled(False)

        def go():
            def on_status(text, level):
                style = {"success": "successText", "danger": "dangerText",
                         "warning": "dangerText"}.get(level, "infoText")
                self._invoke_main(lambda t=text, s=style: (
                    label.setText(t), label.setObjectName(s), label.style().polish(label)))

            ok, message = install_runtime(
                self.config, self.network, gp,
                progress_callback=lambda pct: self._invoke_main(
                    lambda p=pct: self._set_status(f"Installing BepInEx... {p:.0f}%", "info")),
                status_callback=on_status,
            )

            def done():
                self._refresh_bepinex_status()
                self._mods_status.setText(message)
                self._mods_status.setObjectName("successText" if ok else "dangerText")
                self._mods_status.style().polish(self._mods_status)
                if not ok:
                    QMessageBox.warning(self.window, "BepInEx install failed", message)

            self._invoke_main(done)

        self._run(go)

    def _cb_refresh_mods(self):
        self._refresh_bepinex_status()
        self._mods_list.clear()
        name = self._profile_combo.currentText()
        if not name:
            self._mods_status.setText("No profile selected")
            self._mods_status.setObjectName("mutedText")
            self._mods_status.style().polish(self._mods_status)
            return
        profile_dir = self.profile_mgr.profile_path(name)
        if not profile_dir.exists():
            self._mods_status.setText("Profile folder not found")
            self._mods_status.setObjectName("mutedText")
            self._mods_status.style().polish(self._mods_status)
            return
        dlls = self.profile_mgr.list_mod_files(name)
        if not dlls:
            self._mods_status.setText("No mods in this profile")
            self._mods_status.setObjectName("mutedText")
            self._mods_status.style().polish(self._mods_status)
            return

        for dll in dlls:
            size = FileManager.format_size(dll.stat().st_size)
            enabled = self.profile_mgr.is_enabled(name, dll.name)
            label = f"{'●' if enabled else '○'} {dll.name}  ({size})"
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, str(dll))
            if not enabled:
                item.setForeground(QColor(theme.TEXT_MUTED))
            self._mods_list.addItem(item)

        count = sum(1 for dll in dlls if self.profile_mgr.is_enabled(name, dll.name))
        self._mods_status.setText(f"{len(dlls)} mod(s) in '{name}'  ·  {count} enabled")
        self._mods_status.setObjectName("infoText")
        self._mods_status.style().polish(self._mods_status)

    def _cb_move_mods(self):
        selected = self._mods_list.selectedItems()
        if not selected:
            QMessageBox.information(self.window, "Info", "Select mod(s) to move first.")
            return
        current_profile = self._profile_combo.currentText()
        profiles = self.profile_mgr.list_profiles()
        others = [p for p in profiles if p != current_profile]
        if not others:
            QMessageBox.information(self.window, "Info", "No other profiles to move to.")
            return
        item, ok = QInputDialog.getItem(
            self.window, "Move Mods", "Move to profile:", others, 0, False,
        )
        if not ok:
            return
        names = [Path(item.data(Qt.ItemDataRole.UserRole)).name for item in selected]
        reply = QMessageBox.question(
            self.window, "Confirm",
            f"Move {len(names)} mod(s) to '{item}'?\n" + "\n".join(names),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        moved = self.profile_mgr.move_mods(current_profile, item, names)
        self._mods_status.setText(f"Moved {moved} mod(s) to '{item}'")
        self._mods_status.setObjectName("successText")
        self._mods_status.style().polish(self._mods_status)
        self._cb_refresh_mods()
        if hasattr(self, "_refresh_home_mods_card"):
            self._refresh_home_mods_card()

    def _cb_remove_mods(self):
        selected = self._mods_list.selectedItems()
        if not selected:
            QMessageBox.information(self.window, "Info", "Select mod(s) to remove first.")
            return
        names = [Path(item.data(Qt.ItemDataRole.UserRole)).name for item in selected]
        reply = QMessageBox.question(
            self.window, "Confirm",
            f"Remove {len(names)} mod(s)?\n" + "\n".join(names),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        profile_name = self._profile_combo.currentText()
        removed = 0
        for item in selected:
            dll_path = Path(item.data(Qt.ItemDataRole.UserRole))
            record = self.catalog_mgr.record_for_file(profile_name, dll_path.name)
            if record:
                ok, _ = self.catalog_mgr.uninstall(record[0], profile_name)
                removed += int(ok)
                continue
            try:
                dll_path.unlink()
                removed += 1
            except OSError as e:
                logging.error(f"Failed to remove mod {dll_path}: {e}")
        self._mods_status.setText(f"Removed {removed} mod(s)")
        self._mods_status.setObjectName("successText")
        self._mods_status.style().polish(self._mods_status)
        self._cb_refresh_mods()
        if hasattr(self, "_refresh_home_mods_card"):
            self._refresh_home_mods_card()

    def _cb_mod_info(self):
        selected = self._mods_list.selectedItems()
        if not selected:
            QMessageBox.information(self.window, "Info", "Select a mod from the list first.")
            return
        item = selected[0]
        dll_path = Path(item.data(Qt.ItemDataRole.UserRole))
        name = self._profile_combo.currentText()
        profile_dir = self.profile_mgr.profile_path(name) if name else Path()
        dlg = ModInfoDialog(dll_path, profile_dir, parent=self.window)
        dlg.exec()

    def _cb_add_mods(self):
        name = self._profile_combo.currentText()
        if not name:
            QMessageBox.warning(self.window, "Error", "Select or create a profile first.")
            return
        gp = self.config.get_game_path()
        if not gp:
            QMessageBox.warning(self.window, "Error", "Game not installed! Set a game location first.")
            return
        files, _ = QFileDialog.getOpenFileNames(
            self.window, "Select Mod Files", "", "DLL Files (*.dll);;All Files (*)"
        )
        if not files:
            return
        copied = self.profile_mgr.import_mods(name, [Path(f) for f in files])
        self._mods_status.setText(f"Added {copied} mod(s) to '{name}'")
        self._mods_status.setObjectName("successText")
        self._mods_status.style().polish(self._mods_status)
        self._cb_refresh_mods()
        if hasattr(self, "_refresh_home_mods_card"):
            self._refresh_home_mods_card()

    # ------------------------------------------------------- enable / order / update
    def _cb_toggle_mod(self):
        """Enable or disable the selected DLLs (BepInEx ignores ``.disabled``)."""
        selected = self._mods_list.selectedItems()
        if not selected:
            QMessageBox.information(self.window, "Info", "Select mod(s) to toggle first.")
            return
        profile_name = self._profile_combo.currentText()
        if not profile_name:
            return
        changed = 0
        for item in selected:
            dll_path = Path(item.data(Qt.ItemDataRole.UserRole))
            enabled = not self.profile_mgr.is_enabled(profile_name, dll_path.name)
            if self.profile_mgr.set_enabled(profile_name, dll_path.name, enabled):
                changed += 1
        last_path = Path(selected[-1].data(Qt.ItemDataRole.UserRole))
        state = "disabled" if not self.profile_mgr.is_enabled(profile_name, last_path.name) else "enabled"
        self._mods_status.setText(f"{state.capitalize()} {changed} mod(s)")
        self._mods_status.setObjectName("successText")
        self._mods_status.style().polish(self._mods_status)
        self._cb_refresh_mods()

    def _cb_move_mod(self, delta: int):
        """Reorder a single mod in the profile's display/load preference list."""
        selected = self._mods_list.selectedItems()
        if len(selected) != 1:
            QMessageBox.information(self.window, "Info", "Select exactly one mod to reorder.")
            return
        profile_name = self._profile_combo.currentText()
        if not profile_name:
            return
        dll_path = Path(selected[0].data(Qt.ItemDataRole.UserRole))
        if not self.profile_mgr.reorder_mod(profile_name, dll_path.name, delta):
            return
        self._cb_refresh_mods()
        for i in range(self._mods_list.count()):
            item = self._mods_list.item(i)
            if Path(item.data(Qt.ItemDataRole.UserRole)) == dll_path:
                self._mods_list.setCurrentItem(item)
                break

    def _cb_update_mods(self):
        """Reinstall selected catalog mods, pulling the latest release asset."""
        selected = self._mods_list.selectedItems()
        if not selected:
            QMessageBox.information(self.window, "Info", "Select mod(s) to reinstall first.")
            return
        profile_name = self.config.get_active_profile()
        if not profile_name:
            return
        if self.game.is_running:
            QMessageBox.warning(self.window, "Error", "Close Among Us before reinstalling mods.")
            return

        entries = []
        for item in selected:
            record = self.catalog_mgr.record_for_file(
                profile_name, Path(item.data(Qt.ItemDataRole.UserRole)).name)
            if not record or not self.catalog_mgr.catalog:
                continue
            entry = self.catalog_mgr.catalog.by_id(record[0])
            if entry and entry not in entries:
                entries.append(entry)
        if not entries:
            QMessageBox.information(
                self.window, "Info",
                "Those mods were added manually. Use Browse Mods to install them "
                "from the catalog.",
            )
            return

        self._mods_status.setText(f"Reinstalling {len(entries)} mod(s)...")
        self._mods_status.setObjectName("infoText")
        self._mods_status.style().polish(self._mods_status)

        def go():
            results = []
            for entry in entries:
                ok, message = self.catalog_mgr.install(
                    entry, profile_name,
                    is_running=lambda: self.game.is_running,
                )
                results.append((ok, message))

            def done():
                failed = [msg for ok, msg in results if not ok]
                self._mods_status.setText(
                    f"Reinstalled {len(results) - len(failed)} mod(s)"
                    if not failed else f"Reinstall failed: {failed[0]}"
                )
                self._mods_status.setObjectName("successText" if not failed else "dangerText")
                self._mods_status.style().polish(self._mods_status)
                self._cb_refresh_mods()
                self._refresh_mod_browser()
                if not failed:
                    self._show_mod_warnings(profile_name)

            self._invoke_main(done)

        self._run(go)
