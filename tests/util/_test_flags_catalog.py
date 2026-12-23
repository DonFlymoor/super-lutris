from unittest import TestCase

from lutris.util.flags.catalog import Span, get_catalog, parse_version
from lutris.util.flags.presentation import ORDER, TITLES, get_group, get_title, humanize


class TestVersions(TestCase):
    def test_parse_version(self):
        self.assertEqual(parse_version("v3.2.1"), (3, 2, 1))
        self.assertEqual(parse_version("GE-Proton11-19"), (11, 19))
        self.assertEqual(parse_version("cachyos-11.0-20261015-slr"), (11, 0, 20261015))
        self.assertEqual(parse_version("v3.1.1-97-ga78a467"), (3, 1, 1))

    def test_span_is_inclusive(self):
        span = Span("wine-10.13", "wine-11.0")
        self.assertFalse(span.contains((10, 0)))
        self.assertTrue(span.contains((10, 13)))
        self.assertTrue(span.contains((11, 0)))
        self.assertFalse(span.contains((11, 10)))

    def test_unknown_version_counts_as_the_newest(self):
        self.assertTrue(Span("v3.0", None).contains(None))
        self.assertFalse(Span(None, "v2.7.1").contains(None))


class TestCatalog(TestCase):
    def test_versions_come_from_the_data(self):
        catalog = get_catalog()
        self.assertEqual(catalog["env:DXVK_FRAME_RATE"].span, Span(None, "v2.7.1"))
        self.assertEqual(catalog["wined3d:decoder_backend"].span.first, "wine-11.23")

    def test_dlss_overrides_have_their_values(self):
        flag = get_catalog()["env:DXVK_NVAPI_DRS_NGX_DLSS_SR_OVERRIDE"]
        self.assertEqual([value for _label, value in flag.choices], ["OFF", "ON", "DEFAULT"])
        self.assertEqual(flag.probe_as, "NGX_DLSS_SR_OVERRIDE")

    def test_curated_text_and_replacements(self):
        flag = get_catalog()["env:DXVK_FRAME_RATE"]
        self.assertEqual(flag.replaced_by, "dxvk.maxFrameRate")
        self.assertTrue(flag.help)

    def test_what_lutris_already_has_an_option_for_is_left_out(self):
        for key in ("gamescope:--hdr-enabled", "gamescope:--fullscreen", "env:DXVK_CONFIG"):
            self.assertNotIn(key, get_catalog())

    def test_titles_and_groups(self):
        for flag in get_catalog().values():
            if flag.type != "info":
                self.assertTrue(get_title(flag, flag.help))
                self.assertIn(get_group(flag, flag.help), ORDER)
        self.assertEqual(humanize("d3d11.maxTessFactor"), "Max tess factor")
        unknown = set(TITLES) - {flag.name for flag in get_catalog().values()}
        self.assertEqual(unknown, set())
