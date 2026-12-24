"""Root acts as a second user, with a real change of uid.

Runs only where PHAL_TEST_USER names that user and the tests run as root: the
root-identity workflow does this in a container.
"""
import os
import pwd
import unittest
from os.path import exists, join
from unittest.mock import MagicMock

from ovos_bus_client.message import Message

import ovos_PHAL_plugin_system as mod

USER = os.environ.get("PHAL_TEST_USER")


@unittest.skipUnless(USER, "needs root and a second user in PHAL_TEST_USER")
class TestRealIdentity(unittest.TestCase):
    def setUp(self):
        self.assertEqual(os.geteuid(), 0)
        self.user = pwd.getpwnam(USER)
        self.profile = join(self.user.pw_dir, ".bash_profile")
        self.login_file = join(self.user.pw_dir, ".profile")
        self.config = join(self.user.pw_dir, ".config", "mycroft",
                           "mycroft.conf")
        for path in (self.profile, self.config):
            if exists(path) or os.path.islink(path):
                os.remove(path)
        self.plugin = mod.SystemEventsPlugin.__new__(mod.SystemEventsPlugin)
        self.plugin.bus = MagicMock()
        self.plugin.gui = MagicMock()
        self.plugin.config = {"core_service_user": USER}
        self.plugin.factory_reset_plugs = []

    def set_language(self):
        self.plugin.handle_configure_language_request(
            Message("x", {"language_code": "pt_PT"}))
        return [c.args[0].msg_type for c in
                self.plugin.bus.emit.call_args_list]

    def test_new_files_belong_to_the_user_and_the_reset_removes_them(self):
        self.assertIn("system.configure.language.complete",
                      self.set_language())
        for path in (self.login_file, self.config):
            self.assertEqual(os.stat(path).st_uid, self.user.pw_uid, path)
        self.plugin.handle_factory_reset_request(Message("x", {
            "reset_hardware": False, "script": False, "reboot": False}))
        self.assertFalse(exists(self.config))

    def test_a_link_to_a_file_of_root_does_not_change_it(self):
        target = "/root/phal-identity-test"
        with open(target, "w") as f:
            f.write("keep")
        self.addCleanup(os.remove, target)
        os.symlink(target, self.profile)
        self.addCleanup(os.remove, self.profile)
        # as bash does, a file the user cannot read is passed over
        self.set_language()
        with open(target) as f:
            self.assertEqual(f.read(), "keep")


if __name__ == "__main__":
    unittest.main()
