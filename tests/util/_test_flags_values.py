from unittest import TestCase

from lutris.util.flags.catalog import Flag
from lutris.util.flags.values import get_value, set_value

ENV = Flag("dxvk", "env", "DXVK_HDR")
DXVK = Flag("dxvk", "dxvk", "dxvk.maxFrameRate")
VKD3D = Flag("vkd3d", "vkd3d", "single_queue", type="flag")
WINED3D = Flag("wine", "wined3d", "renderer")
MANGOHUD = Flag("mangohud", "mangohud", "fps_limit")
VRR = Flag("gamescope", "gamescope", "--adaptive-sync", type="flag")
FILTER = Flag("gamescope", "gamescope", "--filter")


class TestValues(TestCase):
    def set(self, config, flag, value):
        set_value(flag, config, config, value)
        return config

    def test_plain_variable(self):
        config = self.set({"env": {"GAMEID": "umu-1"}}, ENV, "0")
        self.assertEqual(config, {"env": {"GAMEID": "umu-1", "DXVK_HDR": "0"}})
        self.assertEqual(get_value(ENV, config), "0")

    def test_removing_the_last_variable_removes_the_table(self):
        self.assertEqual(self.set({"env": {"DXVK_HDR": "1"}}, ENV, None), {})

    def test_packed_settings_keep_what_is_there(self):
        config = self.set({"env": {"DXVK_CONFIG": "dxgi.syncInterval = 0"}}, DXVK, "60")
        self.assertEqual(config["env"]["DXVK_CONFIG"], "dxgi.syncInterval = 0;dxvk.maxFrameRate = 60")
        self.assertEqual(get_value(DXVK, config), "60")
        self.assertEqual(self.set(config, DXVK, None)["env"]["DXVK_CONFIG"], "dxgi.syncInterval = 0")

    def test_packed_flags_have_no_value(self):
        config = self.set({"env": {"VKD3D_CONFIG": "nodxr"}}, VKD3D, "1")
        self.assertEqual(config["env"]["VKD3D_CONFIG"], "nodxr,single_queue")
        self.assertEqual(get_value(VKD3D, config), "1")

    def test_wined3d(self):
        self.assertEqual(self.set({}, WINED3D, "vulkan"), {"env": {"WINE_D3D_CONFIG": "renderer=vulkan"}})

    def test_mangohud_still_reads_the_users_file(self):
        config = self.set({}, MANGOHUD, "60")
        self.assertEqual(config["env"]["MANGOHUD_CONFIG"], "read_cfg,fps_limit=60")
        self.assertEqual(self.set(config, MANGOHUD, None), {})

    def test_gamescope_flags_keep_the_others(self):
        config = {"gamescope_flags": "--adaptive-sync --rt  "}
        self.assertEqual(get_value(VRR, config), "1")
        self.assertEqual(self.set(config, FILTER, "fsr")["gamescope_flags"], "--adaptive-sync --rt --filter fsr")
        self.assertEqual(self.set(config, VRR, None)["gamescope_flags"], "--rt --filter fsr")

    def test_gamescope_short_and_joined_forms(self):
        self.assertEqual(get_value(FILTER, {"gamescope_flags": "-F nis"}), "nis")
        self.assertEqual(get_value(FILTER, {"gamescope_flags": "--filter=nis"}), "nis")
        config = self.set({"gamescope_flags": "-F nis --rt"}, FILTER, "fsr")
        self.assertEqual(config["gamescope_flags"], "--rt --filter fsr")

    def test_changes_go_to_the_level_being_edited(self):
        raw = {}
        cascaded = {"env": {"VKD3D_CONFIG": "nodxr", "OTHER": "1"}}
        set_value(VKD3D, cascaded, raw, "1")
        self.assertEqual(raw, {"env": {"VKD3D_CONFIG": "nodxr,single_queue"}})
