from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from lutris.config import LutrisConfig
from lutris.gui.config import reshade_box
from lutris.gui.config.reshade_box import ReshadeBox
from lutris.util.reshade import Info
from lutris.util.shaderdeck.models import Game, RenoDxMod
from lutris.util.test_config import setup_test_environment

setup_test_environment()


class TestReshadeBox(TestCase):
    def setUp(self):
        patcher = patch.object(Info, "install", None)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.config = LutrisConfig(runner_slug="wine", level="game")

    def make_box(self, **info):
        exe = Path("/games/test/Test.exe")
        game = Game(str(exe), "Test", "wine", exe.parent, exe, executables=[exe])
        info = Info(game, **{"mod": RenoDxMod("Test", "https://example.com/a.addon64"), "peak": 420, **info})
        info.__dict__["bits"] = 64
        self.box = ReshadeBox("game", self.config, "Test")
        with patch.object(reshade_box, "AsyncCall") as async_call:
            self.box.generate_widgets()
        async_call.call_args.args[1](info, None)
        self.box.advanced_visibility = True
        return self.box.get_widget_generator()

    def is_shown(self, key):
        return self.box.get_widget_generator().option_containers[key].get_visible()

    def test_options_show_when_enabled(self):
        generator = self.make_box()
        self.assertFalse(self.box.has_changes)
        self.assertFalse(self.is_shown("renodx"))
        generator.on_changed("enabled", True)
        self.assertTrue(self.is_shown("renodx"))
        self.assertTrue(self.is_shown("shaders:lilium-hdr"))
        self.assertFalse(self.is_shown("peak_nits"))
        generator.on_changed("renodx", True)
        self.assertTrue(self.is_shown("peak_nits"))
        self.assertTrue(self.box.has_changes)
        self.assertEqual(self.config.extended["reshade"], {"enabled": True, "renodx": True, "proxy": "dxgi.dll"})

    def test_anticheat_has_to_be_allowed_first(self):
        generator = self.make_box(anticheat="BattlEye")
        self.assertFalse(self.is_shown("enabled"))
        generator.on_changed("allow_anticheat", True)
        self.assertTrue(self.is_shown("enabled"))

    def test_mod_that_has_to_be_downloaded(self):
        generator = self.make_box(mod=RenoDxMod("Test", None, source_url="https://nexusmods.com/x"))
        warning = next(o["warning"] for o in self.box.options if o["option"] == "renodx")
        self.assertIn("nexusmods.com/x", warning("renodx", self.config))
        generator.on_changed("renodx_file", "/tmp/a.addon64")
        self.assertIsNone(warning("renodx", self.config))

    def test_search(self):
        generator = self.make_box()
        generator.on_changed("enabled", True)
        self.box.filter = "sweetfx"
        self.assertTrue(self.is_shown("shaders:sweetfx"))
        self.assertFalse(self.is_shown("renodx"))

    def test_native_game(self):
        self.box = ReshadeBox("game", self.config, "Test")
        self.box._on_inspected(None, None)
        self.assertIn("Windows", self.box.no_options_label.get_text())
