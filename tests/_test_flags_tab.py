from unittest import TestCase

from lutris.config import LutrisConfig
from lutris.game import Game
from lutris.gui.config.edit_game import EditGameConfigDialog
from lutris.gui.config.game_common import GameDialogCommon
from lutris.util.test_config import setup_test_environment

setup_test_environment()


class TestFlagsTab(TestCase):
    def setUp(self):
        game = Game()
        game.name = "Test"
        game.runner_name = "linux"
        game.is_installed = True
        game.config = LutrisConfig(runner_slug="linux", game_config_id="test-1")
        self.dialog = EditGameConfigDialog(None, game)
        self.addCleanup(self.dialog.destroy)

    def test_flags_is_the_last_tab(self):
        notebook = self.dialog.notebook
        self.assertEqual(notebook.get_tab_label_text(notebook.get_nth_page(-1)), "Flags")

    def test_search_and_advanced_reach_it(self):
        GameDialogCommon._set_filter(self.dialog, "hdr")
        GameDialogCommon._set_advanced_options_visible(self.dialog, True)
        self.assertEqual(self.dialog.flags_box.filter, "hdr")
        self.assertTrue(self.dialog.flags_box.advanced_visibility)
