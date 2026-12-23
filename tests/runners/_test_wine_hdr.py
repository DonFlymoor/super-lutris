"""Tests for 'Enable HDR' in the Wine runner options."""

from unittest import TestCase
from unittest.mock import patch

from lutris.config import LutrisConfig
from lutris.runner_interpreter import get_launch_parameters
from lutris.runners import wine as wine_module
from lutris.util.test_config import setup_test_environment

setup_test_environment()

HDR_NAMES = ("PROTON_ENABLE_HDR", "PROTON_FORCE_HDR", "DXVK_HDR")


class TestHdr(TestCase):
    def get_runner(self, system_config=None, **runner_config):
        runner = wine_module.wine(LutrisConfig(runner_slug="wine"), prefix="/nonexistent", wine_arch="win64")
        defaults = {"version": "ge-proton", "proton_hdr": True, "dxvk": False, "d3d_extras": False}
        runner.config.runner_config.update({**defaults, **runner_config})
        runner.config.system_config.update({"gamescope": False, "env": {}, **(system_config or {})})
        executable_patch = patch.object(wine_module.wine, "get_executable", return_value="/usr/bin/umu-run")
        executable_patch.start()
        self.addCleanup(executable_patch.stop)
        return runner

    def test_native_hdr_turns_on_wayland_and_every_spelling(self):
        env = self.get_runner().get_env()
        self.assertEqual(env["PROTON_ENABLE_WAYLAND"], "1")
        self.assertEqual([env[name] for name in HDR_NAMES], ["1", "1", "1"])

    def test_users_variables_win(self):
        env = self.get_runner({"env": {"DXVK_HDR": "0"}}).get_env()
        self.assertEqual(env["DXVK_HDR"], "0")

    def test_x11_means_no_native_hdr(self):
        env = self.get_runner(Graphics="x11").get_env()
        self.assertNotIn("PROTON_ENABLE_WAYLAND", env)
        self.assertNotIn("DXVK_HDR", env)

    def test_gamescope_hdr_does_not_mix_with_wayland(self):
        runner = self.get_runner({"gamescope": True})
        with patch("lutris.runner_interpreter.system.can_find_executable", return_value=True):
            command, env = get_launch_parameters(runner, {"command": ["game"]})
        self.assertIn("--hdr-enabled", command)
        self.assertEqual(env["DXVK_HDR"], "1")
        self.assertNotIn("PROTON_ENABLE_WAYLAND", env)

    def test_hidden_without_a_wayland_switch(self):
        config = self.get_runner(version="Valve").config
        with (
            patch.object(wine_module, "is_umu_managed_version", return_value=True),
            patch.object(wine_module, "is_winewayland_available", return_value=True),
            patch.object(wine_module, "_has_wayland_switch", return_value=False),
        ):
            self.assertFalse(wine_module._is_proton_hdr_available("proton_hdr", config))
