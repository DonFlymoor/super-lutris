from unittest import TestCase
from unittest.mock import patch

from lutris.config import LutrisConfig
from lutris.gui.config import flags_box
from lutris.gui.config.boxes import SystemConfigBox
from lutris.gui.config.flags_box import FlagsBox, get_flag_options
from lutris.util.flags.presentation import IN_USE, UNDOCUMENTED
from lutris.util.flags.probe import Profile
from lutris.util.test_config import setup_test_environment

setup_test_environment()

PROFILE = Profile(
    layers={"dxvk", "gamescope", "kwin", "proton", "vkd3d"},
    names={"DXVK_HDR", "dxvk.maxFrameRate", "DXVK_FRAME_RATE", "--rt", "--hdr-itm-enabled", "--hdr-itm-sdr-nits",
           "PROTON_LOG", "PROTON_LOG_DIR", "PROTON_USE_PIPEWIRE", "PROTON_ENABLE_WAYLAND", "one_time_submit"},
    by_version={"kwin"},
)


class TestFlagOptions(TestCase):
    def test_what_is_set_comes_first(self):
        options = get_flag_options(PROFILE, {"env": {"DXVK_NVAPI_VKREFLEX": "1", "PROTON_LOG": "1"}})
        self.assertEqual({option["section"] for option in options[:2]}, {IN_USE})
        self.assertNotEqual(options[2]["section"], IN_USE)
        warning = next(option["warning"] for option in options if option["option"] == "env:DXVK_NVAPI_VKREFLEX")
        self.assertIn("Not found", warning)

    def test_title_and_details(self):
        option = next(o for o in get_flag_options(PROFILE, {}) if o["option"] == "env:PROTON_LOG")
        self.assertEqual(option["label"], "Write a Proton log")
        self.assertIn("<b>PROTON_LOG</b>", option["help"])
        self.assertEqual(option["type"], "bool")

    def test_left_out(self):
        def names(runner):
            return {option["option"] for option in get_flag_options(PROFILE, {}, runner)}

        self.assertFalse([name for name in names("wine") if "KWIN_" in name])  # applies to the whole session
        self.assertNotIn("env:DXVK_FRAME_RATE", names("wine"))  # an old name
        self.assertNotIn("env:PROTON_ENABLE_WAYLAND", names("wine"))  # in the Runner options
        self.assertIn("env:PROTON_ENABLE_WAYLAND", names("steam"))


class TestFlagsBox(TestCase):
    def setUp(self):
        self.config = LutrisConfig(runner_slug="wine", level="game")
        self.config.raw_system_config["env"] = {"GAMEID": "umu-1", "DXVK_HDR": "1"}
        self.config.raw_system_config["gamescope_flags"] = "--rt"
        self.config.raw_system_config["gamescope"] = True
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
        self.assertEqual(self.box.raw_config, {"env:DXVK_HDR": True, "gamescope:--rt": True})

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
        self.box.get_widget_generator().on_changed("env:PROTON_LOG", True)
        wrapper = self.system_box.get_widget_generator().wrappers["env"]
        grid = wrapper.get_children()[-1]
        self.assertEqual(dict(grid.get_data())["PROTON_LOG"], "1")

    def is_shown(self, key):
        return self.box.get_widget_generator().option_containers[key].get_visible()

    def test_shows_only_what_works_now(self):
        self.box.advanced_visibility = True
        generator = self.box.get_widget_generator()
        self.assertFalse(self.is_shown("env:PROTON_LOG_DIR"))
        generator.on_changed("env:PROTON_LOG", True)
        self.assertTrue(self.is_shown("env:PROTON_LOG_DIR"))
        self.assertFalse(self.is_shown("gamescope:--hdr-itm-enabled"))
        self.config.raw_system_config["gamescope_hdr"] = True
        self.config.update_cascaded_config()
        generator.on_changed("gamescope:--hdr-itm-enabled", True)
        self.assertTrue(self.is_shown("gamescope:--hdr-itm-sdr-nits"))
        # What is set stays, with an explanation
        self.config.raw_system_config["gamescope"] = False
        self.config.update_cascaded_config()
        self.box.update_widgets()
        self.assertTrue(self.is_shown("gamescope:--rt"))
        self.assertIn("Gamescope", flags_box._get_warning("gamescope:--rt", self.config))

    def test_search(self):
        self.box.advanced_visibility = False
        for text in ("one_time", "undocumented submit"):
            self.box.filter = text
            self.assertTrue(self.is_shown("vkd3d:one_time_submit"))
            self.assertFalse(self.is_shown("env:PROTON_LOG"))
        self.box.filter = "logs proton_log"
        self.assertTrue(self.is_shown("env:PROTON_LOG"))

    def test_undocumented_is_last_and_folded(self):
        generator = self.box.get_widget_generator()
        self.assertEqual(generator.section_frames[-1].section, UNDOCUMENTED)
        self.assertTrue(generator.section_frames[-1].get_visible())
        self.assertFalse(generator.section_frames[-1].expander.get_expanded())
        self.box.filter = "one_time"
        self.assertTrue(generator.section_frames[-1].expander.get_expanded())
        self.box.filter = ""
        self.assertFalse(generator.section_frames[-1].expander.get_expanded())

    def test_switches(self):
        env = self.config.raw_system_config["env"]
        generator = self.box.get_widget_generator()
        generator.on_changed("env:PROTON_LOG", True)
        generator.on_changed("env:PROTON_USE_PIPEWIRE", False)  # on by default
        env = self.config.raw_system_config["env"]
        self.assertEqual((env["PROTON_LOG"], env["PROTON_USE_PIPEWIRE"]), ("1", "0"))
        generator.on_changed("env:PROTON_LOG", False)
        self.assertNotIn("PROTON_LOG", self.config.raw_system_config["env"])

    def test_off_overrules_the_runner(self):
        self.config.runner_level["system"] = {"env": {"PROTON_LOG": "1"}}
        self.config.update_cascaded_config()
        self.box.get_widget_generator().on_changed("env:PROTON_LOG", False)
        self.assertEqual(self.config.raw_system_config["env"]["PROTON_LOG"], "0")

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
