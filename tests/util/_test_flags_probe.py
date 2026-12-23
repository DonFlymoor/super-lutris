import os
import tempfile
from unittest import TestCase
from unittest.mock import patch

from lutris.util.flags import probe
from lutris.util.flags.catalog import get_catalog
from lutris.util.flags.probe import Profile, get_profile


class TestReadNames(TestCase):
    def setUp(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        self.dir = temp_dir.name
        cache_patch = patch.object(probe.settings, "CACHE_DIR", os.path.join(self.dir, "cache"))
        cache_patch.start()
        self.addCleanup(cache_patch.stop)

    def write(self, name, content):
        path = os.path.join(self.dir, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as file:
            file.write(content)
        return path

    def test_finds_both_encodings_and_whole_names_only(self):
        path = self.write("a.dll", b"\0DXVK_HDR\0XDXVK_NO_HDR\0\0" + "VKD3D_FRAME_RATE".encode("utf-16-le") + b"\0\0")
        self.assertEqual(probe.read_names([path]), {"DXVK_HDR", "VKD3D_FRAME_RATE"})

    def test_result_is_cached_until_the_file_changes(self):
        path = self.write("a.dll", b"\0DXVK_HDR\0")
        probe.read_names([path])
        with patch.object(probe, "_read_names") as read:
            self.assertEqual(probe.read_names([path]), {"DXVK_HDR"})
            read.assert_not_called()
        self.write("a.dll", b"\0DXVK_HDR\0DXVK_NO_HDR\0")
        self.assertEqual(probe.read_names([path]), {"DXVK_HDR", "DXVK_NO_HDR"})

    def test_family_comes_from_the_version_file(self):
        for content, family in (
            ("1788047359 GE-Proton11-19", "ge"),
            ("1788047359 cachyos-11.0-20261015-slr", "cachyos"),
            ("1788047359 dwproton-11.0-18", "dwproton"),
            ("1788047359 experimental-11.0-20261221", "valve"),
            ("1788047359 something-else", ""),
        ):
            self.write("Latest/version", content.encode())
            self.assertEqual(probe.identify_proton(os.path.join(self.dir, "Latest")), family)

    def test_selected_dxvk_variant_is_the_one_looked_at(self):
        plain = self.write("lib/wine/dxvk/x86_64-windows/d3d11.dll", b"")
        low_latency = self.write("lib/wine/dxvk-low-latency/x86_64-windows/d3d11.dll", b"")
        self.assertEqual(probe.get_bundled_files(self.dir, {}), [plain])
        self.assertEqual(probe.get_bundled_files(self.dir, {"PROTON_DXVK_LOWLATENCY": "1"}), [low_latency])


class TestSupport(TestCase):
    def supports(self, profile, key):
        return profile.supports(get_catalog()[key])

    def test_files_decide_when_there_are_any(self):
        profile = Profile(layers={"dxvk"}, names={"DXVK_HDR"})
        self.assertTrue(self.supports(profile, "env:DXVK_HDR"))
        self.assertFalse(self.supports(profile, "dxvk:dxvk.maxFrameRate"))
        self.assertFalse(self.supports(profile, "env:PROTON_FORCE_HDR"))

    def test_documented_nvidia_variables_are_supported(self):
        self.assertTrue(self.supports(Profile(layers={"nvidia"}), "env:NVPRESENT_ENABLE_SMOOTH_MOTION"))

    def get_ge_profile(self, version):
        with (
            patch.object(probe.proton, "is_proton_version", return_value=False),
            patch.object(probe, "read_names", return_value=set()),
        ):
            return get_profile("wine", {"version": version}, {})

    def test_missing_ge_proton_goes_by_version(self):
        old, new = self.get_ge_profile("GE-Proton10-34"), self.get_ge_profile("GE-Proton11-19")
        self.assertFalse(self.supports(old, "env:PROTON_FORCE_HDR"))
        self.assertTrue(self.supports(new, "env:PROTON_FORCE_HDR"))
        # In GE's README, but read by Wine and not by the 'proton' script
        self.assertTrue(self.supports(new, "env:DXVK_NO_HDR"))
        self.assertTrue(self.supports(new, "env:DXVK_HDR"))

    def test_wine_10_and_11_differ(self):
        old, new = Profile(layers={"wine"}, by_version={"wine"}), Profile(layers={"wine"}, by_version={"wine"})
        old.versions["wine"], new.versions["wine"] = (10, 0), (11, 23)
        self.assertFalse(self.supports(old, "wined3d:decoder_backend"))
        self.assertTrue(self.supports(new, "wined3d:decoder_backend"))

    def test_steam_without_a_tool_has_no_proton_flags(self):
        profile = get_profile("steam", {}, {})
        self.assertNotIn("proton", profile.layers)
        self.assertIn("toolkit", profile.layers)

    def test_steam_with_a_tool_has_its_flags(self):
        with tempfile.TemporaryDirectory() as folder:
            os.makedirs(os.path.join(folder, "files"))
            for name, content in (("version", "1 GE-Proton11-19"), ("proton", "PROTON_FORCE_HDR")):
                with open(os.path.join(folder, name), "w", encoding="utf-8") as proton_file:
                    proton_file.write(content)
            profile = get_profile("steam", {"compat_tool_dir": folder}, {})
        self.assertEqual(profile.family, "ge")
        self.assertIn("PROTON_FORCE_HDR", profile.names)
