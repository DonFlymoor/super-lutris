from types import SimpleNamespace
from unittest import TestCase

from lutris.util.flags.catalog import get_catalog
from lutris.util.gamescope_options import (
    SHARPNESS,
    SIMPLE,
    extract,
    get_custom_settings_warning,
    get_filter_warning,
)


def make_config(**system_config):
    return SimpleNamespace(system_config=system_config)


class TestExtract(TestCase):
    def test_settings_of_their_own(self):
        found, rest = extract("-w 1280 -h 720 -r 60 -f --hdr-enabled -F fsr --sharpness 5 --rt".split())
        self.assertEqual(
            found,
            {
                "gamescope_game_res": "1280x720",
                "gamescope_fps_limiter": "60",
                "gamescope_window_mode": "-f",
                "gamescope_hdr": True,
                "gamescope_fsr_sharpness": "5",
            },
        )
        self.assertEqual(rest, ["--rt"])

    def test_what_does_not_fit_stays(self):
        for text in ("-W 1280", "-F nis --sharpness 5", "-F fsr"):
            self.assertEqual(extract(text.split()), ({}, text.split()))


class TestConflicts(TestCase):
    def test_flags_page_has_nothing_with_a_setting_of_its_own(self):
        names = {flag.name for flag in get_catalog().values() if flag.target == "gamescope"}
        for own in (*SIMPLE, SHARPNESS):
            self.assertFalse(names & set(own))

    def test_custom_settings(self):
        def warn(flags, **others):
            return get_custom_settings_warning("gamescope_flags", make_config(gamescope_flags=flags, **others))

        self.assertIsNone(warn("--rt --adaptive-sync", gamescope_window_mode="-f"))
        self.assertIsNone(warn("-f", gamescope_window_mode="-f"))
        self.assertIn("Window Mode", warn("-b", gamescope_window_mode="-f"))
        self.assertIn("Output Resolution", warn("-W 1 -H 2", gamescope_output_res="3x4"))
        self.assertIn("FSR Level", warn("--filter nis", gamescope_fsr_sharpness="2"))

    def test_filter(self):
        self.assertIsNone(get_filter_warning("", make_config()))
        self.assertTrue(get_filter_warning("", make_config(gamescope_fsr_sharpness="2")))
