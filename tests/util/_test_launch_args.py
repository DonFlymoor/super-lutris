import json
import os
import shlex
import subprocess
import sys
import tempfile
from unittest import TestCase
from unittest.mock import patch

from lutris import settings
from lutris.config import LutrisConfig, rename_config
from lutris.util import extended_config, launch_string
from lutris.util.flags.values import get_environment
from lutris.util.launch_args import find_steam_game, is_enabled, parse_suggestions, set_enabled
from lutris.util.steam import launch_settings, launch_wrapper, managed_launch
from tests.util._test_steam_launch_settings import CONFIG, LOCAL

PAGE = """Hogwarts Legacy
Launch options
-nohmd
Display
Turns off VR headset support, which some players need to start the game.
Safe
Source: PCGamingWiki
DXVK_ASYNC=1 %command%
Compiles shaders in the background.
-screen-width 1920
How to set a launch option on Steam
-windowed
"""


class ConfigCase(TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        os.makedirs(os.path.join(self.folder.name, "games"))
        for name, value in (
            ("CONFIG_DIR", self.folder.name),
            ("GAME_CONFIG_DIR", os.path.join(self.folder.name, "games")),
            ("RUNNERS_CONFIG_DIR", self.folder.name),
        ):
            patcher = patch.object(settings, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def make_config(self, runner="steam"):
        return LutrisConfig(runner_slug=runner, game_config_id="test-1")


class TestLaunchString(TestCase):
    def test_keeps_shell_syntax(self):
        text = 'A="x y" ~/.dlo/run \'$HOME/a b\' %command% -one "two three"'
        self.assertEqual(str(launch_string.parse(text)), text)

    def test_arguments_alone(self):
        self.assertEqual(launch_string.parse("-novid +exec a").args, ["-novid", "+exec", "a"])


class TestSuggestions(ConfigCase):
    def test_page_text(self):
        self.assertEqual(
            parse_suggestions(PAGE),
            [
                {
                    "command": "-nohmd",
                    "description": "Turns off VR headset support, which some players need to start the game.",
                },
                {"command": "DXVK_ASYNC=1 %command%", "description": "Compiles shaders in the background."},
                {"command": "-screen-width 1920", "description": ""},
            ],
        )

    def test_json(self):
        content = json.dumps([{"command": "-novid", "description": None, "effect": "Skips the video"}])
        self.assertEqual(parse_suggestions(content), [{"command": "-novid", "description": "Skips the video"}])

    def test_two_dashes(self):
        self.assertEqual(parse_suggestions("--launcher-skip")[0]["command"], "--launcher-skip")

    def test_nothing_useful(self):
        self.assertEqual(parse_suggestions("Hello there\n- a list item"), [])

    @patch("lutris.util.launch_args.search_games")
    def test_find_game_prefers_the_exact_name(self, search):
        def game(name, appid):
            return {"name": name, "provider_games": [{"service": "steam", "slug": appid}]}

        search.return_value = {"results": [game("Portal 2", "620"), game("Portal", "400")]}
        self.assertEqual(find_steam_game("portal"), ("400", "Portal"))
        search.return_value = {}
        self.assertIsNone(find_steam_game("nothing"))

    def test_ticking_uses_the_existing_options(self):
        names_patch = patch("lutris.util.gamescope_options.get_gamescope_names", return_value={"--rt"})
        names_patch.start()
        self.addCleanup(names_patch.stop)
        config = self.make_config("wine")
        command = 'A="1 2" gamemoderun gamescope -W 2560 -H=1440 -b --rt -- konsole -e %command% -novid -w 5'
        self.assertFalse(is_enabled(command, config))
        set_enabled(command, config, True)
        self.assertTrue(is_enabled(command, config))
        self.assertEqual(config.raw_system_config["env"], {"A": "1 2"})
        self.assertIs(config.raw_system_config["gamemode"], True)
        self.assertIs(config.raw_system_config["gamescope_rt"], True)
        self.assertEqual(config.raw_system_config["gamescope_output_res"], "2560x1440")
        self.assertEqual(config.raw_system_config["gamescope_window_mode"], "-b")
        self.assertEqual(config.raw_system_config["prefix_command"], "konsole -e")
        self.assertEqual(config.raw_game_config["args"], "-novid -w 5")
        set_enabled(command, config, False)
        self.assertFalse(is_enabled(command, config))
        self.assertNotIn("args", config.raw_game_config)
        self.assertNotIn("gamescope_output_res", config.raw_system_config)
        self.assertNotIn("env", config.raw_system_config)

    def test_variables_with_a_control(self):
        config = self.make_config("wine")
        set_enabled("DXVK_HDR=1 game-performance %command%", config, True)
        self.assertEqual(config.raw_system_config, {"env:DXVK_HDR": "1", "tool:game-performance": True})
        self.assertTrue(is_enabled("DXVK_HDR=1 game-performance %command%", config))
        set_enabled("DXVK_HDR=1 game-performance %command%", config, False)
        self.assertEqual(config.raw_system_config, {})

    def test_other_arguments_stay(self):
        config = self.make_config("wine")
        config.raw_game_config["args"] = '-a "b c"'
        config.update_cascaded_config()
        set_enabled("-novid", config, True)
        self.assertEqual(config.raw_game_config["args"], '-a "b c" -novid')
        set_enabled("-novid", config, False)
        self.assertEqual(config.raw_game_config["args"], '-a "b c"')


class TestOwnOptions(ConfigCase):
    def write(self, name, system):
        with open(os.path.join(self.folder.name, name), "w", encoding="utf-8") as config_file:
            json.dump({"system": system}, config_file)

    def test_levels_override_each_other(self):
        self.write("system.yml", {"env": {"DXVK_HDR": "1", "PROTON_LOG": "1"}})
        self.write("games/test-1.yml", {"env": {"DXVK_HDR": "0"}, "prefix_command": "gamemoderun"})
        config = self.make_config("wine")
        self.assertEqual(config.raw_system_config, {"env:DXVK_HDR": "0", "gamemode": True, "prefix_command": ""})
        self.assertEqual(get_environment(config.system_config), {"DXVK_HDR": "0", "PROTON_LOG": "1"})

    def test_global_options_keep_what_they_have_no_page_for(self):
        self.write("system.yml", {"env": {"DXVK_HDR": "1", "ENABLE_VKBASALT": "1"}})
        self.assertEqual(LutrisConfig().raw_system_config, {"env": {"DXVK_HDR": "1"}, "env:ENABLE_VKBASALT": "1"})

    def test_saving_moves_what_was_typed(self):
        config = self.make_config("wine")
        config.raw_system_config["env"] = {"A": "1", "DXVK_HDR": "1"}
        config.save()
        with open(config.game_config_path, encoding="utf-8") as game_file:
            self.assertIn("env:DXVK_HDR", game_file.read())
        self.assertEqual(config.raw_system_config, {"env": {"A": "1"}, "env:DXVK_HDR": "1"})


class TestExtendedConfig(ConfigCase):
    def test_has_its_own_file_and_follows_the_game(self):
        config = self.make_config()
        config.extended["launch_args"] = {"appid": "10"}
        config.raw_game_config["appid"] = "10"
        config.save()
        with open(config.game_config_path, encoding="utf-8") as game_file:
            self.assertNotIn("launch_args", game_file.read())
        self.assertEqual(self.make_config().extended, {"launch_args": {"appid": "10"}})
        rename_config("test-1", "new")
        self.assertEqual(extended_config.load("test-1"), {})
        config = LutrisConfig(runner_slug="steam", game_config_id="new-1")
        self.assertEqual(config.extended["launch_args"]["appid"], "10")
        config.remove()
        self.assertFalse(os.path.exists(extended_config.get_path("new-1")))


class SteamFilesCase(ConfigCase):
    def setUp(self):
        super().setUp()
        for name, content in (("get_localconfig_path", LOCAL), ("get_config_path", CONFIG)):
            path = os.path.join(self.folder.name, name)
            with open(path, "w", encoding="utf-8") as vdf_file:
                vdf_file.write(content)
            patcher = patch.object(launch_settings, name, return_value=path)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.config = self.make_config()
        self.config.raw_system_config["env"] = {"DXVK_HDR": "1"}
        self.config.raw_game_config["args"] = "-novid"
        self.config.update_cascaded_config()


class TestManagedLaunch(SteamFilesCase):
    """Where Steam can't use the launcher, as with Flatpak's Steam, the options themselves go into Steam"""

    def setUp(self):
        super().setUp()
        patcher = patch.object(launch_wrapper, "is_supported", return_value=False)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_nothing_happens_unless_asked(self):
        managed_launch.apply("10", self.config, False)
        self.assertEqual(launch_settings.get_launch_options("10"), 'A="x,y" %command%')

    def test_adds_changes_and_takes_back(self):
        self.config.extended["steam"] = {"manage": True, "compat_tool": "GE"}
        managed_launch.apply("10", self.config, False)
        self.assertEqual(launch_settings.get_launch_options("10"), 'A="x,y" DXVK_HDR=1 %command% -novid')
        self.assertEqual(launch_settings.get_compat_tool("10"), "GE")
        self.config.raw_system_config["env"] = {"OTHER": "a b"}
        self.config.update_cascaded_config()
        managed_launch.apply("10", self.config, False)
        self.assertEqual(launch_settings.get_launch_options("10"), "A=\"x,y\" OTHER='a b' %command% -novid")
        del self.config.extended["steam"]["manage"]
        managed_launch.apply("10", self.config, False)
        self.assertEqual(launch_settings.get_launch_options("10"), 'A="x,y" %command%')

    def test_waits_for_steam_to_close(self):
        self.config.extended["steam"] = {"manage": True}
        with self.assertRaises(launch_settings.SteamRunningError):
            managed_launch.apply("10", self.config, True)
        self.assertTrue(extended_config.load("test-1")["steam"]["pending"])
        self.config.extended = extended_config.load("test-1")
        managed_launch.apply("10", self.config, False)
        self.assertIn("DXVK_HDR=1", launch_settings.get_launch_options("10"))
        self.assertNotIn("pending", extended_config.load("test-1")["steam"])

    def test_reshade_turned_off_while_steam_runs(self):
        self.config.extended["reshade"] = {"enabled": True, "proxy": "dxgi.dll"}
        managed_launch.apply("10", self.config, False)
        self.assertIn("dxgi=n,b", launch_settings.get_launch_options("10"))
        self.config.extended["reshade"]["enabled"] = False
        with self.assertRaises(launch_settings.SteamRunningError):
            managed_launch.apply("10", self.config, True)
        self.config.extended = extended_config.load("test-1")
        self.assertFalse(managed_launch.adds_options(self.config))
        self.assertTrue(managed_launch.needs_apply(self.config))  # so the next start takes the override back
        managed_launch.apply("10", self.config, False)
        self.assertEqual(launch_settings.get_launch_options("10"), 'A="x,y" %command%')
        self.assertFalse(managed_launch.needs_apply(self.config))

    def test_a_wrapper_in_steam_is_not_doubled(self):
        own = launch_string.parse("mangohud gamescope -f -- %command%")
        added = launch_string.parse("gamescope -W 1 -- mangohud other %command%")
        text = str(launch_string.merge(own, launch_string.get_additions(own, added)))
        self.assertEqual(text, "other mangohud gamescope -f -- %command%")


FAKE_GAME = """import json, os, sys
names = ("A", "DXVK_HDR", "OTHER", "WINEDLLOVERRIDES", "LUTRIS_PREFIX")
print(json.dumps([sys.argv[1:], {name: os.environ.get(name) for name in names}]))
"""


class TestLauncher(SteamFilesCase):
    def setUp(self):
        super().setUp()
        patcher = patch.object(launch_wrapper, "get_steam_dir", return_value="/home/me/.local/share/Steam/")
        patcher.start()
        self.addCleanup(patcher.stop)
        self.config.extended["steam"] = {"manage": True}
        self.token = "%s 10 %%command%%" % shlex.quote(launch_wrapper.get_wrapper_path())

    def read_options(self):
        with open(launch_wrapper.get_options_path("10"), encoding="utf-8") as options_file:
            return options_file.read()

    def set_env(self, env):
        self.config.raw_system_config["env"] = env
        self.config.update_cascaded_config()

    def test_steam_gets_only_the_launcher(self):
        managed_launch.apply("10", self.config, False)
        self.assertEqual(launch_settings.get_launch_options("10"), 'A="x,y" ' + self.token)
        self.assertTrue(os.access(launch_wrapper.get_wrapper_path(), os.X_OK))
        options = self.read_options()
        self.assertIn("export DXVK_HDR=1\n", options)
        self.assertIn('set -- "$@" -novid\n', options)
        self.assertTrue(managed_launch.carries_args(self.config))

    def test_changes_while_steam_runs(self):
        managed_launch.apply("10", self.config, False)
        self.set_env({"OTHER": "a b"})
        managed_launch.apply("10", self.config, True)  # no SteamRunningError: Steam's options stay the same
        self.assertIn("export OTHER='a b'\n", self.read_options())
        self.assertNotIn("DXVK_HDR", self.read_options())
        self.assertNotIn("pending", extended_config.load("test-1")["steam"])

    def test_turned_off_while_steam_runs(self):
        managed_launch.apply("10", self.config, False)
        del self.config.extended["steam"]["manage"]
        with self.assertRaises(launch_settings.SteamRunningError):
            managed_launch.apply("10", self.config, True)
        self.assertFalse(os.path.exists(launch_wrapper.get_options_path("10")))  # so the launcher adds nothing
        self.config.extended = extended_config.load("test-1")
        self.assertTrue(managed_launch.needs_apply(self.config))
        managed_launch.apply("10", self.config, False)
        self.assertEqual(launch_settings.get_launch_options("10"), 'A="x,y" %command%')

    def test_first_hand_over_waits_for_steam(self):
        with self.assertRaises(launch_settings.SteamRunningError):
            managed_launch.apply("10", self.config, True)
        self.config.extended = extended_config.load("test-1")
        self.assertFalse(managed_launch.carries_args(self.config))  # so Lutris passes the arguments itself
        managed_launch.apply("10", self.config, False)
        self.assertEqual(launch_settings.get_launch_options("10"), 'A="x,y" ' + self.token)

    def test_replaces_what_was_handed_over_before(self):
        launch_settings.save("10", 'A="x,y" DXVK_HDR=1 %command% -novid', None, False)
        self.config.extended["steam"]["applied"] = "DXVK_HDR=1 %command% -novid"
        managed_launch.apply("10", self.config, False)
        self.assertEqual(launch_settings.get_launch_options("10"), 'A="x,y" ' + self.token)
        self.assertEqual(extended_config.load("test-1")["steam"]["applied"], self.token)

    def test_flatpak_steam_gets_the_options(self):
        with patch.object(
            launch_wrapper, "get_steam_dir", return_value="/home/me/.var/app/com.valvesoftware.Steam/data/Steam/"
        ):
            managed_launch.apply("10", self.config, False)
        self.assertEqual(launch_settings.get_launch_options("10"), 'A="x,y" DXVK_HDR=1 %command% -novid')

    def run_in_steam(self, options, game):
        """Run launch options as Steam does: %command% replaced by the game, through a shell"""
        command = options.replace("%command%", " ".join(shlex.quote(part) for part in game))
        env = {key: value for key, value in os.environ.items() if key not in ("WINEDLLOVERRIDES", "OTHER")}
        output = subprocess.run(["sh", "-c", command], env=env, capture_output=True, text=True, check=True)
        return json.loads(output.stdout)

    def test_starts_the_game_as_the_options_in_steam_would(self):
        fake_game = os.path.join(self.folder.name, "game.py")
        with open(fake_game, "w", encoding="utf-8") as game_file:
            game_file.write(FAKE_GAME)
        game = [sys.executable, "-I", fake_game, "my game.exe"]
        own = "A=\"x,y\" WINEDLLOVERRIDES='winmm=n,b' %command% -own 'two words'"
        self.set_env({"OTHER": 'it\'s $HOME "quoted"\nline', "DXVK_HDR": "1"})
        self.config.raw_system_config["prefix_command"] = "env LUTRIS_PREFIX='a b'"
        self.config.raw_game_config["args"] = "-novid '-x y'"
        self.config.update_cascaded_config()
        self.config.extended["reshade"] = {"enabled": True, "proxy": "dxgi.dll"}
        with patch.object(launch_wrapper, "is_supported", return_value=False):
            expected = self.run_in_steam(managed_launch.get_wanted_options(self.config, own, "10"), game)
        managed_launch.update_launcher("10", self.config, own)
        options = managed_launch.get_wanted_options(self.config, own, "10")
        self.assertIn(launch_wrapper.get_wrapper_path(), options)
        actual = self.run_in_steam(options, game)
        self.assertEqual(actual, expected)
        self.assertEqual(actual[0], ["my game.exe", "-own", "two words", "-novid", "-x y"])

    def test_without_its_options_the_launcher_changes_nothing(self):
        launch_wrapper.install_wrapper()
        output = subprocess.run(
            [launch_wrapper.get_wrapper_path(), "10", "echo", "a  b"], capture_output=True, text=True, check=True
        )
        self.assertEqual(output.stdout, "a  b\n")
