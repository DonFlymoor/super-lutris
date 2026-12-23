"""Tests for the 'X11 Driver' registry values in the Wine runner options."""

import os
import tempfile
from unittest import TestCase
from unittest.mock import patch

from gi.repository import Gtk

from lutris.config import LutrisConfig
from lutris.gui.config.boxes import RunnerBox
from lutris.runners import wine as wine_module
from lutris.util.test_config import setup_test_environment
from lutris.util.wine.prefix import WinePrefixManager

setup_test_environment()

USER_REG = r"""WINE REGISTRY Version 2

[Software\\Wine\\X11 Driver] 1700000000
"UseTakeFocus"="N"
"""


class TestX11DriverOptions(TestCase):
    PATH = "HKEY_CURRENT_USER/Software/Wine/X11 Driver"

    def setUp(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        self.prefix = temp_dir.name
        with open(os.path.join(self.prefix, "user.reg"), "w", encoding="utf-8") as registry:
            registry.write(USER_REG)

        self.config = LutrisConfig(runner_slug="wine")

    def apply(self, **runner_config):
        self.config.runner_config.clear()
        self.config.runner_config.update({"version": "test", **runner_config})
        runner = wine_module.wine(self.config, prefix=self.prefix, wine_arch="win64")
        with (
            patch.object(wine_module, "get_runner_files_dir_for_version", return_value=None),
            patch.object(wine_module.wine, "get_executable", return_value="/usr/bin/wine"),
        ):
            runner.set_regedit_keys()
        prefix_manager = WinePrefixManager(self.prefix)
        return [prefix_manager.get_registry_key(self.PATH, key) for key in ("UseTakeFocus", "UseEGL")]

    def test_what_winetricks_set_is_left_alone(self):
        self.assertEqual(self.apply(), ["N", None])
        self.assertEqual(self.apply(UseTakeFocus="auto"), ["N", None])

    def test_on_off_and_reset(self):
        self.assertEqual(self.apply(UseEGL=True), ["N", "Y"])
        self.assertEqual(self.apply(UseEGL=False), ["N", "N"])
        self.assertEqual(self.apply(), ["N", None])

    def test_values_of_the_earlier_dropdowns(self):
        self.assertEqual(self.apply(UseEGL="Y", UseTakeFocus="Y"), ["Y", "Y"])

    def test_egl_default_depends_on_the_version(self):
        library = os.path.join(self.prefix, "lib/wine/x86_64-unix/ntdll.so")
        os.makedirs(os.path.dirname(library))
        for version, is_off in ((b"10.13", True), (b"10.17", False), (b"11.0", False)):
            with open(library, "wb") as file:
                file.write(b"x\0" + version + b"\0y")
            wine_module._is_egl_off_by_default.cache_clear()
            self.assertEqual(wine_module._is_egl_off_by_default(self.prefix), is_off)

    def test_switches_in_a_folded_section(self):
        self.config = LutrisConfig(runner_slug="wine", level="game")
        self.config.raw_runner_config.update({"UseEGL": "auto", "GrabFullscreen": True})
        self.config.update_cascaded_config()
        with patch.object(wine_module, "_is_x11_driver_option_available", return_value=True):
            box = RunnerBox("game", self.config)
            box.generate_widgets()
        self.assertNotIn("UseEGL", self.config.raw_runner_config)
        generator = box.get_widget_generator()
        frame = next(frame for frame in generator.section_frames if frame.section == "X11")
        self.assertFalse(frame.expander.get_expanded())
        states = {}
        for key in ("UseEGL", "GrabFullscreen", "EmulateModeset"):
            self.assertNotIn(key, LutrisConfig(runner_slug="wine").runner_config)  # the default is only shown
            switch = next(w for w in generator.wrappers[key].get_children() if isinstance(w, Gtk.Switch))
            states[key] = switch.get_active()
        self.assertEqual(states, {"UseEGL": True, "GrabFullscreen": True, "EmulateModeset": False})
        box.filter = "egl"
        self.assertTrue(frame.expander.get_expanded())

    def test_only_options_the_build_has_are_offered(self):
        library = os.path.join(self.prefix, "lib/wine/x86_64-unix/winex11.so")
        os.makedirs(os.path.dirname(library))
        with open(library, "wb") as file:
            file.write(b"\0UseTakeFocus\0Managed\0")
        self.assertEqual(wine_module._get_x11_driver_options(self.prefix), {"UseTakeFocus", "Managed"})
