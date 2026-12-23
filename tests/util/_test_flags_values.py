from unittest import TestCase

from lutris.util.flags.catalog import Flag
from lutris.util.flags.values import get_environment, get_value, set_value, split_env

ENV = Flag("dxvk", "env", "DXVK_HDR")
DXVK = Flag("dxvk", "dxvk", "dxvk.maxFrameRate")
VKD3D = Flag("vkd3d", "vkd3d", "single_queue", type="flag")
WINED3D = Flag("wine", "wined3d", "renderer")
MANGOHUD = Flag("mangohud", "mangohud", "fps_limit")
VRR = Flag("gamescope", "gamescope", "--adaptive-sync", type="flag")
FILTER = Flag("gamescope", "gamescope", "--filter")


class TestValues(TestCase):
    def set(self, config, flag, value):
        set_value(flag, config, value)
        return config

    def test_each_flag_is_a_system_option(self):
        config = self.set({}, VRR, "1")
        self.set(self.set(config, ENV, "0"), VKD3D, "1")
        self.assertEqual(config, {"gamescope_adaptive_sync": True, "env:DXVK_HDR": "0", "vkd3d:single_queue": True})
        self.assertEqual([get_value(flag, config) for flag in (VRR, ENV, VKD3D, FILTER)], ["1", "0", "1", None])
        self.assertEqual(self.set(config, ENV, None), {"gamescope_adaptive_sync": True, "vkd3d:single_queue": True})

    def test_environment(self):
        config = {"env": {"GAMEID": "umu-1", "DXVK_CONFIG": "a.b = 1", "": "x"}}
        self.set(self.set(config, ENV, "0"), DXVK, "60")
        self.set(self.set(self.set(config, VKD3D, "1"), WINED3D, "vulkan"), MANGOHUD, "60")
        self.assertEqual(
            get_environment(config),
            {
                "GAMEID": "umu-1",
                "DXVK_HDR": "0",
                "DXVK_CONFIG": "a.b = 1;dxvk.maxFrameRate = 60",
                "VKD3D_CONFIG": "single_queue",
                "WINE_D3D_CONFIG": "renderer=vulkan",
                "MANGOHUD_CONFIG": "read_cfg,fps_limit=60",
            },
        )
        self.assertEqual(get_environment({"vkd3d:single_queue": False}), {})

    def test_split_env(self):
        env = {
            "GAMEID": "umu-1",
            "DXVK_HDR": 1,
            "PROTON_LOG": "",
            "PROTON_ENABLE_WAYLAND": "1",
            "DXVK_CONFIG": "a.b = 1;dxvk.maxFrameRate = 60",
            "MANGOHUD_CONFIG": "read_cfg,fps_limit=60",
        }
        options, others = split_env(env, "wine")
        self.assertEqual(options, {"env:DXVK_HDR": "1", "dxvk:dxvk.maxFrameRate": "60", "mangohud:fps_limit": "60"})
        self.assertEqual(
            others, {"GAMEID": "umu-1", "PROTON_LOG": "", "PROTON_ENABLE_WAYLAND": "1", "DXVK_CONFIG": "a.b = 1"}
        )
        self.assertIn("env:PROTON_ENABLE_WAYLAND", split_env(env, "steam")[0])  # it has no such runner option
        self.assertEqual(list(split_env(env, "wine", tools_only=True)[0]), ["mangohud:fps_limit"])

    def test_the_game_gets_the_same_variables(self):
        env = {"A": "1", "DXVK_HDR": "0", "VKD3D_CONFIG": "nodxr,single_queue", "DXVK_CONFIG": "dxvk.maxFrameRate = 60",
               "MANGOHUD_CONFIG": "fps_limit=60"}  # fmt: skip
        options, others = split_env(env, "wine")
        self.assertEqual(get_environment({**options, "env": others}), env)
