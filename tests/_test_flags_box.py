from unittest import TestCase
from unittest.mock import patch

from lutris.config import LutrisConfig
from lutris.gui.config import flags_box
from lutris.gui.config.boxes import SystemConfigBox
from lutris.gui.config.flags_box import FlagsBox, get_flag_options
from lutris.util.flags.probe import Profile
from lutris.util.test_config import setup_test_environment

setup_test_environment()

PROFILE = Profile(
    layers={"dxvk", "gamescope", "kwin"},
    names={"DXVK_HDR", "dxvk.maxFrameRate", "--rt"},
    by_version={"kwin"},
)


class TestFlagOptions(TestCase):
    def test_flags_set_in_vain_come_first_and_name_the_replacement(self):
        option = get_flag_options(PROFILE, {"env": {"DXVK_FRAME_RATE": "60"}})[0]
        self.assertEqual(option["option"], "env:DXVK_FRAME_RATE")
        self.assertFalse(option["advanced"])
        self.assertIn("dxvk.maxFrameRate", option["warning"])

    def test_session_wide_flags_are_only_shown(self):
        types = {option["type"] for option in get_flag_options(PROFILE, {}) if "KWIN_" in option["label"]}
        self.assertEqual(types, {"label"})


class TestFlagsBox(TestCase):
    def setUp(self):
        self.config = LutrisConfig(runner_slug="wine", level="game")
        self.config.raw_system_config["env"] = {"GAMEID": "umu-1", "DXVK_HDR": "1"}
        self.config.raw_system_config["gamescope_flags"] = "--rt"
        self.config.update_cascaded_config()
        self.system_box = SystemConfigBox("game", self.config)
        self.system_box.generate_widgets()
        self.box = FlagsBox("game", self.config, self.system_box.reload_option)
        self.load()

    def load(self, profile=PROFILE):
        with patch.object(flags_box, "AsyncCall") as async_call:
            self.box.generate_widgets()
        if async_call.called:
            async_call.call_args.args[1](profile, None)

    def test_shows_what_is_already_configured(self):
        self.assertEqual(self.box.raw_config, {"env:DXVK_HDR": "1", "gamescope:--rt": True})

    def test_change_is_saved_where_lutris_keeps_it(self):
        generator = self.box.get_widget_generator()
        generator.on_changed("dxvk:dxvk.maxFrameRate", "60")
        self.assertEqual(
            self.config.raw_system_config["env"],
            {"GAMEID": "umu-1", "DXVK_HDR": "1", "DXVK_CONFIG": "dxvk.maxFrameRate = 60"},
        )
        generator.on_changed("gamescope:--rt", False)
        self.assertNotIn("gamescope_flags", self.config.raw_system_config)

    def test_system_options_show_the_change(self):
        # Otherwise editing the table there would bring the old variables back
        self.box.get_widget_generator().on_changed("env:DXVK_HDR", "0")
        wrapper = self.system_box.get_widget_generator().wrappers["env"]
        grid = wrapper.get_children()[-1]
        self.assertEqual(dict(grid.get_data())["DXVK_HDR"], "0")

    def test_reset(self):
        generator = self.box.get_widget_generator()
        generator.reset_buttons["env:DXVK_HDR"].clicked()
        self.assertEqual(self.config.raw_system_config["env"], {"GAMEID": "umu-1"})
        self.assertFalse(generator.reset_buttons["env:DXVK_HDR"].get_visible())

    def test_looks_again_after_the_version_changes(self):
        with patch.object(flags_box, "AsyncCall") as async_call:
            self.box.update_widgets()
            async_call.assert_not_called()
            self.config.runner_config["version"] = "another"
            self.box.update_widgets()
            async_call.assert_called_once()

    def test_probe_failure_is_shown(self):
        with patch.object(flags_box, "AsyncCall") as async_call:
            self.box.generate_widgets()
        async_call.call_args.args[1](None, OSError("gone"))
        self.assertIn("gone", self.box.no_options_label.get_text())

    def test_long_names_are_not_hyphenated(self):
        label = self.box.get_widget_generator().wrappers["dxvk:dxvk.maxFrameRate"].get_children()[0]
        self.assertIn("insert-hyphens", label.get_attributes().to_string())
