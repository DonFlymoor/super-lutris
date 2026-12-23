import os
import tempfile
from unittest import TestCase
from unittest.mock import patch

from lutris.util.steam import launch_settings as ls
from lutris.util.steam import vdf

LOCAL = """"UserLocalConfigStore"
{
	"Software"
	{
		"Valve"
		{
			"Steam"
			{
				"apps"
				{
					"10"
					{
						"LastPlayed"		"5"
						"LaunchOptions"		"A=\\"x,y\\" %command%"
					}
					"20"
					{
						"LastPlayed"		"6"
					}
				}
			}
		}
	}
	"other"		"it's {fine}?"
}
"""
CONFIG = """"InstallConfigStore"
{
	"Software"
	{
		"valve"
		{
			"Steam"
			{
				"Other"		"1"
			}
		}
	}
}
"""


class TestSteamLaunchSettings(TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.local = os.path.join(folder.name, "localconfig.vdf")
        self.config = os.path.join(folder.name, "config.vdf")
        for path, text in ((self.local, LOCAL), (self.config, CONFIG)):
            with open(path, "w", encoding="utf-8") as vdf_file:
                vdf_file.write(text)
        for name, path in (("get_localconfig_path", self.local), ("get_config_path", self.config)):
            patcher = patch.object(ls, name, return_value=path)
            patcher.start()
            self.addCleanup(patcher.stop)

    def read(self, path):
        with open(path, encoding="utf-8") as vdf_file:
            return vdf_file.read()

    def test_reads_escaped_quotes(self):
        self.assertEqual(ls.get_launch_options("10"), 'A="x,y" %command%')
        self.assertEqual(ls.get_launch_options("20"), "")

    def test_changes_one_line_only(self):
        ls.save("10", 'B="1 2" %command% -a\\b', None, False)
        self.assertEqual(ls.get_launch_options("10"), 'B="1 2" %command% -a\\b')
        before, after = LOCAL.splitlines(), self.read(self.local).splitlines()
        self.assertEqual(sum(a != b for a, b in zip(before, after, strict=True)), 1)
        self.assertEqual(self.read(self.local + ls.BACKUP_SUFFIX), LOCAL)

    def test_adds_and_removes_without_a_trace(self):
        ls.save("20", "X=1 %command%", None, False)
        ls.save("30", "Y=1 %command%", None, False)
        self.assertEqual(ls.get_launch_options("30"), "Y=1 %command%")
        self.assertEqual(vdf.loads(self.read(self.local))["UserLocalConfigStore"]["other"], "it's {fine}?")
        ls.save("20", "", None, False)
        self.assertEqual(ls.get_launch_options("20"), "")

    def test_compat_tool(self):
        ls.save("10", None, "GE-Proton11-19", False)
        self.assertEqual(ls.get_compat_tool("10"), "GE-Proton11-19")
        steam = vdf.loads(self.read(self.config))["InstallConfigStore"]["Software"]["valve"]["Steam"]
        self.assertEqual(
            steam["CompatToolMapping"]["10"], {"name": "GE-Proton11-19", "config": "", "priority": "250"}
        )
        ls.save("10", None, "", False)
        self.assertEqual(ls.get_compat_tool("10"), "")

    def test_refuses_while_steam_runs(self):
        with self.assertRaises(ls.SteamRunningError):
            ls.save("10", "", None, True)
        self.assertEqual(self.read(self.local), LOCAL)
        ls.save("10", 'A="x,y" %command%', None, True)  # nothing to change

    def test_refuses_a_damaged_file(self):
        with self.assertRaises(ls.SteamConfigError):
            ls.set_vdf_value(LOCAL[:-3], (*ls.APPS_PATH, "10", "LaunchOptions"), "x")
