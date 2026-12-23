import os
import struct
import zipfile
from pathlib import Path
from unittest.mock import patch

from lutris import settings
from lutris.config import LutrisConfig
from lutris.util import launch_string, reshade
from lutris.util.shaderdeck.installer import InstallError
from lutris.util.shaderdeck.models import RenoDxMod
from lutris.util.shaderdeck.shaders import PACKS_BY_ID, STANDARD_PACK
from lutris.util.steam import managed_launch
from tests.util._test_launch_args import ConfigCase

MOD = RenoDxMod("Test Game", "https://example.com/renodx-test.addon64")


def make_exe(path, content=b""):
    header = bytearray(128)
    header[:2] = b"MZ"
    struct.pack_into("<I", header, 60, 64)
    header[64:70] = b"PE\0\0\x64\x86"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(bytes(header) + content)


class TestReshade(ConfigCase):
    def setUp(self):
        super().setUp()
        folder = Path(self.folder.name)
        self.game_dir = folder / "game"
        make_exe(self.game_dir / "Test.exe", b"d3d11.dll D3D11CreateDevice")
        self.release = "1"
        for name in ("DATA_DIR", "CACHE_DIR"):
            self.patch(settings, name, str(folder / name))
        services = reshade.Services()
        self.patch(reshade, "get_services", lambda: services)
        self.services = services
        self.versions = ["6.9.1"]
        self.patch(services.rules, "fetch", lambda: services.rules.current)
        self.patch(services.manifests, "fetch", services.manifests.fetch)
        self.patch(services.catalog, "fetch", lambda: [MOD])
        self.patch(services.addons, "catalog", lambda: [])
        self.patch(services.installer, "latest_reshade_version", lambda: self.versions[-1])
        self.patch(services.installer, "download_reshade", self.make_setup)
        self.patch(services.installer, "_download", self.download)
        self.patch(services.shaders, "latest_commit", lambda _pack: "a" * 40)
        self.patch(services.shaders, "download", self.make_pack)
        self.patch(reshade, "remote_artifact_version", lambda _url: self.release)
        self.patch(reshade, "get_compatibility", lambda _exe: self.compatibility)
        self.patch(reshade, "get_peak_nits", lambda: 420)
        make_exe(folder / "extras/v2/x64/d3dcompiler_47.dll")
        self.patch(reshade.D3DExtrasManager, "base_dir", str(folder / "extras"))
        self.compatibility = {}
        self.config = self.make_config("wine")
        self.config.raw_game_config["exe"] = str(self.game_dir / "Test.exe")
        self.config.update_cascaded_config()
        self.wanted = self.config.extended.setdefault("reshade", {})

    def patch(self, target, name, value):
        patcher = patch.object(target, name, value)
        patcher.start()
        self.addCleanup(patcher.stop)

    def make_setup(self, version):
        path = Path(self.folder.name) / ("setup-%s.exe" % version)
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("ReShade64.dll", "MZ ReShade " + version)
        return path

    def make_pack(self, pack, _commit):
        path = Path(self.folder.name) / (pack.id + ".zip")
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("repo/Shaders/%s.fx" % pack.id, "effect")
        return path

    def download(self, _url, destination, _label=""):
        destination.write_bytes(b"MZ renodx toneMapPeakNits " + self.release.encode())
        return destination

    def sync(self, **wanted):
        self.wanted.update(wanted)
        reshade.sync(self.config, "Test Game")

    def files(self):
        return {str(path.relative_to(self.game_dir)) for path in self.game_dir.rglob("*") if path.is_file()}

    def test_installs_and_removes_everything(self):
        packs = {"shaders:meteor": True, "shaders:lilium-hdr": True}
        self.sync(enabled=True, renodx=True, **packs)
        files = self.files()
        self.assertLessEqual({"dxgi.dll", "d3dcompiler_47.dll", "ReShade.ini", "renodx-test.addon64"}, files)
        for pack in ("meteor", "immerse", "lilium-hdr", STANDARD_PACK):  # with what they need
            self.assertIn("reshade-shaders/Shaders/%s/%s.fx" % (pack, pack), files)
        self.assertIn("toneMapPeakNits=420", (self.game_dir / "ReShade.ini").read_text())
        self.assertEqual(LutrisConfig("wine", "test-1").extended["reshade"]["installed"], self.wanted["installed"])
        self.sync(renodx=False, **{"shaders:meteor": False})
        self.assertNotIn("renodx-test.addon64", self.files())
        self.assertFalse([name for name in self.files() if "meteor" in name or "immerse" in name])
        self.sync(enabled=False)
        self.assertEqual(self.files() - {"ReShade.ini"}, {"Test.exe"})
        self.assertFalse((self.game_dir / "reshade-shaders").exists())
        self.assertNotIn("installed", self.wanted)

    def test_all_packs_can_go_at_once(self):
        self.sync(enabled=True, **{"shaders:" + pack: True for pack in PACKS_BY_ID if pack != STANDARD_PACK})
        self.sync(**{"shaders:" + pack: False for pack in PACKS_BY_ID})
        self.assertFalse([name for name in self.files() if name.endswith(".fx")])

    def test_update(self):
        self.sync(enabled=True, renodx=True)
        self.assertEqual(reshade.update(self.config, "Test Game"), [])
        self.versions.append("6.10.0")
        self.release = "2"
        self.assertEqual(reshade.update(self.config, "Test Game"), ["ReShade 6.10.0", "RenoDX"])
        self.assertIn(b"6.10.0", (self.game_dir / "dxgi.dll").read_bytes())
        self.assertIn("d3dcompiler_47.dll", self.files())

    def test_daily_update(self):
        self.sync(enabled=True)
        self.config.save()
        self.versions.append("6.10.0")
        stored = {}
        self.patch(settings, "read_setting", lambda key: stored.get(key))
        self.patch(settings, "write_setting", stored.__setitem__)
        self.patch(reshade, "get_games", lambda **_: [{"runner": "wine", "configpath": "test-1", "name": "Test Game"}])
        reshade.update_all()
        self.assertIn(b"6.10.0", (self.game_dir / "dxgi.dll").read_bytes())
        self.versions.append("6.11.0")
        reshade.update_all()  # not again on the same day
        self.assertIn(b"6.10.0", (self.game_dir / "dxgi.dll").read_bytes())

    def test_a_games_own_compiler_stays(self):
        (self.game_dir / "d3dcompiler_47.dll").write_bytes(b"MZ the game's")
        self.sync(enabled=True)
        self.sync(enabled=False)
        self.assertEqual((self.game_dir / "d3dcompiler_47.dll").read_bytes(), b"MZ the game's")

    def test_other_mods_are_not_replaced(self):
        (self.game_dir / "dxgi.dll").write_bytes(b"MZ another mod")
        with self.assertRaisesRegex(InstallError, "dxgi.dll"):
            self.sync(enabled=True)
        self.assertEqual((self.game_dir / "dxgi.dll").read_bytes(), b"MZ another mod")
        self.sync(api="d3d11.dll")
        self.assertEqual(reshade.get_dll_overrides(self.config), {"d3d11": "n,b", "d3dcompiler_47": "n,b"})

    def test_takes_over_from_the_setup_program(self):
        (self.game_dir / "dxgi.dll").write_bytes(b"MZ ReShade 6.0")
        (self.game_dir / "ReShade.ini").write_text("[INPUT]\nKeyOverlay=113,0,0,0\n")
        self.sync(enabled=True)
        self.assertIn(b"6.9.1", (self.game_dir / "dxgi.dll").read_bytes())
        self.assertIn("KeyOverlay=113", (self.game_dir / "ReShade.ini").read_text())

    def test_anticheat(self):
        (self.game_dir / "EasyAntiCheat").mkdir()
        with self.assertRaisesRegex(InstallError, "Easy Anti-Cheat"):
            self.sync(enabled=True)
        self.assertEqual(self.files(), {"Test.exe"})
        self.sync(allow_anticheat=True)
        self.assertIn("dxgi.dll", self.files())

    def test_banned_by_reshades_list(self):
        self.compatibility = {"Banned": "1"}
        with self.assertRaises(InstallError):
            self.sync(enabled=True)

    def test_preset_is_set_once(self):
        preset = Path(self.folder.name) / "My preset.ini"
        preset.write_text("Techniques=")
        self.sync(enabled=True, preset=str(preset))
        ini = self.game_dir / "ReShade.ini"
        self.assertIn("My preset.ini", ini.read_text())
        ini.write_text(ini.read_text().replace("My preset", "Other"))  # chosen in ReShade's menu
        self.sync()
        self.assertIn("Other.ini", ini.read_text())

    def test_unreal_program_and_change_of_program(self):
        shipping = self.game_dir / "Test/Binaries/Win64/Test-Win64-Shipping.exe"
        self.sync(enabled=True)
        self.assertIn("dxgi.dll", self.files())
        make_exe(shipping)
        self.sync()
        self.assertIn("Test/Binaries/Win64/dxgi.dll", self.files())
        self.assertNotIn("dxgi.dll", self.files())

    def test_batch_file_is_not_the_program(self):
        self.config.game_config["exe"] = str(self.game_dir / "start.bat")
        (self.game_dir / "start.bat").write_text("")
        self.assertEqual(reshade.get_game(self.config, "Test Game").executable.name, "Test.exe")


class TestSteamOverrides(ConfigCase):
    OWN = 'WINEDLLOVERRIDES="winmm=n,b;version=n,b" A=1 mangohud %command% -x'

    def test_overrides_are_added_and_taken_back(self):
        config = self.make_config()
        config.raw_system_config["env"] = {"B": "2"}
        config.update_cascaded_config()
        config.extended["reshade"] = {"enabled": True, "proxy": "dxgi.dll"}
        wanted = managed_launch.get_wanted_options(config, self.OWN)
        self.assertIn("winmm=n,b;version=n,b;dxgi=n,b;d3dcompiler_47=n,b", wanted)
        self.assertNotIn("B=2", wanted)  # the user didn't ask for the other options
        self.assertTrue(wanted.endswith("mangohud %command% -x"))
        config.extended["steam"] = {"applied": str(managed_launch.get_additions(config, self.OWN))}
        self.assertEqual(managed_launch.get_wanted_options(config, wanted), wanted)
        config.extended["reshade"]["enabled"] = False
        own = launch_string.parse(managed_launch.get_wanted_options(config, wanted))
        env = {launch_string.unquote(token) for token in own.env}
        self.assertEqual(env, {"WINEDLLOVERRIDES=winmm=n,b;version=n,b", "A=1"})

    def test_removed_when_it_was_only_for_reshade(self):
        config = self.make_config()
        config.extended["steam"] = {"applied": "WINEDLLOVERRIDES=dxgi=n,b %command%"}
        self.assertEqual(managed_launch.get_wanted_options(config, "WINEDLLOVERRIDES=dxgi=n,b %command%"), "")


class TestAntiCheats(ConfigCase):
    def test_not_looked_for_deep_down(self):
        folder = os.path.join(self.folder.name, "a/b/c/d/e/BattlEye")
        os.makedirs(folder)
        self.assertEqual(reshade.find_anticheat(Path(self.folder.name), {}), "")
