from unittest import TestCase
from unittest.mock import patch

from gi.repository import Gtk

from lutris.config import LutrisConfig
from lutris.gui.config import game_tools_box
from lutris.gui.config.boxes import SystemConfigBox
from lutris.gui.config.flags_box import _get_warning
from lutris.gui.config.game_tools_box import GameToolsBox
from lutris.runner_interpreter import get_gamescope_args
from lutris.util import game_tools
from lutris.util.test_config import setup_test_environment

setup_test_environment()

NAMES = {"--rt", "--hdr-itm-enabled", "--hdr-itm-sdr-nits", "--adaptive-sync"}


class TestGameToolsBox(TestCase):
    def setUp(self):
        for patcher in (
            patch.object(game_tools_box, "get_gamescope_names", return_value=NAMES),
            patch.object(game_tools_box, "TOOLS", [self.install(tool) for tool in game_tools.TOOLS]),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.config = LutrisConfig(runner_slug="wine", level="game")
        self.raw = self.config.raw_system_config
        self.raw.update({"env": {"A": "1"}, "gamescope": True, "gamescope_rt": True})
        self.config.update_cascaded_config()
        self.changed = []
        self.box = GameToolsBox("game", self.config, self.changed.append)
        self.box.generate_widgets()
        self.box.advanced_visibility = True

    @staticmethod
    def install(tool):
        return game_tools.Tool(tool.name, tool.section, lambda: True, tool.command, tool.label, tool.help)

    @property
    def generator(self):
        return self.box.get_widget_generator()

    def is_shown(self, key):
        return self.generator.option_containers[key].get_visible()

    def test_a_section_for_each_tool_with_its_switch_first(self):
        sections = {}
        for option in self.box.options:
            sections.setdefault(option["section"], []).append(option)
        self.assertEqual(list(sections), [tool.section for tool in game_tools.TOOLS])
        for options in sections.values():
            self.assertEqual(options[0]["type"], "bool")
            self.assertTrue(options[0]["label"].startswith("Enable"))

    def test_moved_from_the_system_options(self):
        keys = {option["option"] for option in SystemConfigBox("game", self.config).options}
        self.assertFalse(keys & {"gamescope", "gamescope_flags", "mangohud", "gamemode"})
        self.assertIn("prefix_command", keys)

    def test_not_installed(self):
        tools = [game_tools.Tool("gamescope", "Gamescope", lambda: False)]
        with patch.object(game_tools_box, "TOOLS", tools):
            self.assertEqual(game_tools_box.get_tool_options(self.config), [])

    def test_options_show_when_the_tool_is_on(self):
        self.assertTrue(self.is_shown("gamescope_window_mode"))
        self.assertTrue(self.is_shown("gamescope:--rt"))
        self.assertFalse(self.is_shown("gamescope:--hdr-itm-enabled"))
        self.generator.on_changed("gamescope_hdr", True)
        self.assertTrue(self.is_shown("gamescope:--hdr-itm-enabled"))
        self.generator.on_changed("gamescope", False)
        self.assertFalse(self.is_shown("gamescope_window_mode"))
        self.assertFalse(self.is_shown("gamescope:--rt"))
        self.assertTrue(self.is_shown("gamescope"))
        self.assertIs(self.raw["gamescope"], False)

    @property
    def entry(self):
        return self.generator.wrappers["gamescope_flags"].get_children()[-1]

    def test_switches_have_a_setting_of_their_own(self):
        self.generator.on_changed("gamescope:--adaptive-sync", True)
        self.assertIs(self.raw["gamescope_adaptive_sync"], True)
        self.assertNotIn("gamescope_flags", self.raw)
        self.generator.on_changed("gamescope:--adaptive-sync", False)
        self.assertNotIn("gamescope_adaptive_sync", self.raw)

    def test_switch_of_the_runner_can_be_turned_off(self):
        self.config.runner_level["system"] = {"gamescope_adaptive_sync": True}
        self.config.update_cascaded_config()
        self.box.update_widgets()
        self.generator.on_changed("gamescope:--adaptive-sync", False)
        self.assertIs(self.config.system_config["gamescope_adaptive_sync"], False)

    def test_custom_settings_are_tidied_when_the_page_is_shown(self):
        text = "--unknown 5 --adaptive-sync -r 60"
        for end in range(1, len(text) + 1):
            self.entry.set_text(text[:end])
        while Gtk.events_pending():  # changes are saved at idle time
            Gtk.main_iteration()
        self.assertEqual(self.raw["gamescope_flags"], text)
        self.box.update_widgets()
        self.assertEqual(self.entry.get_text(), "--unknown 5")
        self.assertEqual(self.raw["gamescope_flags"], "--unknown 5")
        self.assertIs(self.raw["gamescope_adaptive_sync"], True)
        self.assertEqual(self.raw["gamescope_fps_limiter"], "60")

    def test_existing_settings_move_to_their_own_option(self):
        self.raw.update({"gamescope_flags": "-W 2560 -H 1440 -b --rt --unknown", "gamescope_window_mode": "-f"})
        self.config.update_cascaded_config()
        self.box.update_widgets()
        self.assertEqual(self.raw["gamescope_output_res"], "2560x1440")
        self.assertEqual(self.raw["gamescope_window_mode"], "-b")  # gamescope used the last one
        self.assertEqual(self.raw["gamescope_flags"], "--unknown")

    def test_command_line(self):
        names = NAMES | {"--filter"}
        config = {
            "gamescope_rt": True,
            "gamescope_filter": "nis",
            "gamescope_adaptive_sync": False,
            "gamescope_steam": True,  # not in this gamescope
            "gamescope_flags": "--unknown 5",
        }
        with patch("lutris.runner_interpreter.get_gamescope_names", return_value=names):
            command = get_gamescope_args(["game"], config)
        self.assertEqual(sorted(command[1:4]), ["--filter", "--rt", "nis"])
        self.assertEqual(command[4:], ["--unknown", "5", "--", "game"])

    def test_wrappers_go_in_the_command_prefix(self):
        self.raw["prefix_command"] = "konsole -e"
        self.config.update_cascaded_config()
        self.box.update_widgets()
        self.generator.on_changed("tool:game-performance", True)
        self.assertEqual(self.raw["prefix_command"], "konsole -e game-performance")
        self.assertEqual(self.changed, ["prefix_command"])
        self.generator.on_changed("tool:game-performance", False)
        self.assertEqual(self.raw["prefix_command"], "konsole -e")

    def test_wrapper_of_the_runner_can_be_turned_off(self):
        self.config.runner_level["system"] = {"prefix_command": "game-performance"}
        self.config.update_cascaded_config()
        self.box.update_widgets()
        self.assertTrue(self.box.config["tool:game-performance"])
        self.generator.on_changed("tool:game-performance", False)
        self.assertEqual(self.config.system_config["prefix_command"], "")

    def test_vkbasalt_and_mangohud(self):
        self.assertFalse(self.is_shown("env:VKBASALT_CONFIG_FILE"))
        self.generator.on_changed("env:ENABLE_VKBASALT", True)
        self.assertEqual(self.raw["env"], {"A": "1", "ENABLE_VKBASALT": "1"})
        self.assertTrue(self.is_shown("env:VKBASALT_CONFIG_FILE"))
        self.generator.on_changed("mangohud", True)
        self.assertTrue(self.is_shown("mangohud:preset"))
        self.assertFalse(self.is_shown("mangohud:fps_limit"))  # not in gamescope
        self.generator.on_changed("mangohud:preset", "1")
        self.assertEqual(self.raw["env"]["MANGOHUD_CONFIG"], "read_cfg,preset=1")

    def test_reset(self):
        self.generator.reset_buttons["gamescope"].clicked()
        self.assertNotIn("gamescope", self.raw)
        self.assertFalse(self.generator.reset_buttons["gamescope"].get_visible())

    def test_gamemode_twice(self):
        self.raw.update({"gamemode": True, "prefix_command": "gamemoderun"})
        self.config.update_cascaded_config()
        option = next(option for option in self.box.options if option["option"] == "gamemode")
        self.assertIn("Command prefix", option["warning"]("gamemode", self.config))

    def test_search(self):
        self.box.filter = "adaptive"
        self.assertTrue(self.is_shown("gamescope:--adaptive-sync"))
        self.assertFalse(self.is_shown("gamescope"))

    def test_set_flag_without_effect_is_explained(self):
        self.raw["gamescope_hdr_itm_enabled"] = True
        self.config.update_cascaded_config()
        self.box.update_widgets()
        self.assertTrue(self.is_shown("gamescope:--hdr-itm-enabled"))
        self.assertIn("HDR", _get_warning("gamescope:--hdr-itm-enabled", self.config))

    def test_global_options(self):
        config = LutrisConfig()
        box = GameToolsBox("system", config)
        box.generate_widgets()
        box.get_widget_generator().on_changed("gamescope", True)
        self.assertIs(config.raw_system_config["gamescope"], True)
