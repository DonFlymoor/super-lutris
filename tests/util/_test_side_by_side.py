"""super-lutris installs next to Lutris: its own folders, command and application ID"""

import os
import sys
import tempfile
from unittest import TestCase
from unittest.mock import patch

from lutris import settings
from lutris.util import datapath, xdgshortcuts


class TestDataPath(TestCase):
    def test_private_copy_uses_its_own_data(self):
        with tempfile.TemporaryDirectory() as root:
            modules = os.path.join(root, "usr/lib/super-lutris")
            data = os.path.join(root, "usr/share/super-lutris")
            os.makedirs(modules)
            os.makedirs(data)
            with patch.object(sys, "path", [modules, *sys.path]):
                self.assertEqual(datapath.get(), data)

    def test_source_folder_uses_its_share_folder(self):
        source = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        with patch.object(sys, "path", [source, *sys.path]):
            self.assertEqual(datapath.get(), os.path.join(source, "share/lutris"))


class TestIdentity(TestCase):
    def test_not_lutris_application_id(self):
        self.assertNotEqual(settings.APP_ID, settings.LUTRIS_APP_ID)

    def test_shortcuts_start_super_lutris_when_installed(self):
        with patch.object(xdgshortcuts.shutil, "which", return_value="/usr/bin/super-lutris"):
            self.assertEqual(xdgshortcuts.get_native_executable(), "super-lutris")
        with patch.object(xdgshortcuts.shutil, "which", return_value=None):
            self.assertEqual(xdgshortcuts.get_native_executable(), "lutris")
