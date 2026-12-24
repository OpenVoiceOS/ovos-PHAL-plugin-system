"""Root acts for another user on that user's folders, with that user's identity.

No test needs root. The plugin is told that it runs as root, the child process it
would start is captured, and the captured command is then run for real without the
identity arguments, with the scratch home it was given.
"""
import json
import os
import pwd
import subprocess
import tempfile
import unittest
from os.path import exists, join
from unittest.mock import MagicMock, patch

from ovos_bus_client.message import Message

from .conftest import SCRATCH

import ovos_PHAL_plugin_system as mod

MOD = "ovos_PHAL_plugin_system"
REAL_RUN = subprocess.run
CONFIGS = (".config/mycroft/mycroft.conf", ".config/mycroft/runtime.conf",
           ".config/mycroft/web_cache.json", ".mycroft/mycroft.conf")


def touch(path, text="{}"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)
    return path


class TargetUserCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=SCRATCH)
        self.addCleanup(tmp.cleanup)
        self.home = join(tmp.name, "alice")
        self.outside = touch(join(tmp.name, "outside", "keep.txt"), "keep")
        os.makedirs(self.home)
        self.user = pwd.struct_passwd(
            ("alice", "x", 4242, 4343, "", self.home, "/bin/sh"))
        self.plugin = mod.SystemEventsPlugin.__new__(mod.SystemEventsPlugin)
        self.plugin.bus = MagicMock()
        self.plugin.gui = MagicMock()
        self.plugin.config = {"core_service_user": "alice"}
        self.plugin.factory_reset_plugs = []
        self.children = []

    def run_child(self, args, **kwargs):
        self.children.append((args, kwargs))
        kwargs = {k: v for k, v in kwargs.items()
                  if k not in ("user", "group", "extra_groups")}
        return REAL_RUN(args, **kwargs)

    def as_root(self, handler, data):
        with patch(f"{MOD}.os.geteuid", return_value=0), \
                patch("pwd.getpwnam", return_value=self.user), \
                patch(f"{MOD}.os.getgrouplist", return_value=[4343, 29]), \
                patch(f"{MOD}.subprocess.run", side_effect=self.run_child):
            handler(Message("x", data))

    def emitted(self):
        return [c.args[0] for c in self.plugin.bus.emit.call_args_list]

    def reset(self):
        self.as_root(self.plugin.handle_factory_reset_request,
                     {"reset_hardware": False, "script": False,
                      "reboot": False})


class TestFactoryResetForUser(TargetUserCase):
    def test_child_has_the_identity_and_home_of_the_user(self):
        self.reset()
        self.assertEqual(len(self.children), 1)
        kwargs = self.children[0][1]
        self.assertEqual((kwargs["user"], kwargs["group"],
                          kwargs["extra_groups"]), (4242, 4343, [4343, 29]))
        self.assertEqual(kwargs["env"]["HOME"], self.home)
        self.assertEqual([k for k in kwargs["env"] if k.startswith("XDG_")], [])

    def test_wipes_the_folders_of_the_user_and_not_those_of_root(self):
        wiped = [touch(join(self.home, p)) for p in CONFIGS + (
            ".cache/mycroft/a", ".local/share/mycroft/b",
            ".local/state/mycroft/c",
            ".cache/json_database/ovos_oauth.json")]
        roots = [touch(mod.USER_CONFIG),
                 touch(join(os.environ["XDG_CACHE_HOME"], "mycroft", "a"))]
        self.addCleanup(lambda: [os.remove(p) for p in roots if exists(p)])
        self.reset()
        self.assertEqual([p for p in wiped if exists(p)], [])
        self.assertEqual([p for p in roots if not exists(p)], [])

    def test_links_to_files_outside_leave_those_files(self):
        folder = os.path.dirname(self.outside)
        os.makedirs(join(self.home, ".cache"))
        os.symlink(folder, join(self.home, ".cache", "mycroft"))
        os.makedirs(join(self.home, ".config", "mycroft"))
        os.symlink(self.outside, join(self.home, CONFIGS[0]))
        self.reset()
        self.assertEqual(len(self.children), 1)
        with open(self.outside) as f:
            self.assertEqual(f.read(), "keep")

    def test_unknown_user_wipes_nothing(self):
        root_file = touch(mod.USER_CONFIG)
        self.addCleanup(lambda: exists(root_file) and os.remove(root_file))
        with patch(f"{MOD}.os.geteuid", return_value=0), \
                patch("pwd.getpwnam", side_effect=KeyError), \
                patch(f"{MOD}.subprocess.run") as run:
            self.plugin.handle_factory_reset_request(Message("x", {
                "reset_hardware": False, "script": False, "reboot": False}))
        run.assert_not_called()
        self.assertTrue(exists(root_file))


class TestFailedReset(TargetUserCase):
    """A reset that left files ends before the hardware reset and the reboot."""

    def request(self, **patches):
        self.plugin.factory_reset_plugs = ["plug"]
        data = {"script": False, "reboot": True}
        with patch(f"{MOD}.os.geteuid", return_value=0), \
                patch("pwd.getpwnam", **patches.get("user", {
                    "return_value": self.user})), \
                patch(f"{MOD}.os.getgrouplist", return_value=[4343]), \
                patch(f"{MOD}.Event") as event, \
                patch(f"{MOD}.subprocess.run", **patches.get("run", {})):
            self.plugin.handle_factory_reset_request(Message("x", data))
        event.assert_not_called()
        sent = [m.msg_type for m in self.emitted()]
        self.assertNotIn("system.reboot", sent)
        self.assertNotIn("system.factory.reset.phal", sent)

    def test_unknown_user(self):
        self.request(user={"side_effect": KeyError})

    def test_failed_child(self):
        self.request(run={"return_value": MagicMock(returncode=1)})

    def test_child_that_does_not_end(self):
        self.request(run={"side_effect": subprocess.TimeoutExpired("x", 1)})

    @unittest.skipIf(os.geteuid() == 0, "root can delete any file")
    def test_a_file_the_child_cannot_delete_is_a_failure(self):
        folder = join(self.home, ".cache", "mycroft", "locked")
        touch(join(folder, "a"))
        os.chmod(folder, 0o500)
        self.addCleanup(os.chmod, folder, 0o700)
        self.plugin.factory_reset_plugs = []
        self.as_root(self.plugin.handle_factory_reset_request,
                     {"script": False, "reboot": True})
        self.assertNotIn("system.reboot",
                         [m.msg_type for m in self.emitted()])


    @unittest.skipIf(os.geteuid() == 0, "root can delete any file")
    def test_a_file_that_cannot_be_deleted_without_the_user_key(self):
        folder = join(os.environ["XDG_CACHE_HOME"], "mycroft", "locked")
        touch(join(folder, "a"))
        os.chmod(folder, 0o500)
        self.addCleanup(os.remove, join(folder, "a"))
        self.addCleanup(os.chmod, folder, 0o700)
        self.plugin.config = {}
        with patch(f"{MOD}.Event") as event:
            self.plugin.factory_reset_plugs = ["plug"]
            self.plugin.handle_factory_reset_request(Message("x", {
                "wipe_data": False, "wipe_logs": False,
                "wipe_configs": False, "script": False, "reboot": True}))
        event.assert_not_called()
        self.assertNotIn("system.reboot",
                         [m.msg_type for m in self.emitted()])

    @unittest.skipIf(os.geteuid() == 0, "root can read any folder")
    def test_a_folder_that_cannot_be_entered_is_a_failure(self):
        parent = join(self.home, ".cache")
        touch(join(parent, "mycroft", "a"))
        os.chmod(parent, 0o000)
        self.addCleanup(os.chmod, parent, 0o700)
        self.as_root(self.plugin.handle_factory_reset_request,
                     {"reset_hardware": False, "script": False,
                      "reboot": True})
        self.assertNotIn("system.reboot",
                         [m.msg_type for m in self.emitted()])


class TestLanguageForUser(TargetUserCase):
    def test_changes_the_language_of_the_user(self):
        root_existed = exists(mod.USER_CONFIG)
        self.as_root(self.plugin.handle_configure_language_request,
                     {"language_code": "pt_PT"})
        with open(join(self.home, CONFIGS[0])) as f:
            self.assertEqual(json.load(f)["lang"], "pt-pt")
        with open(join(self.home, ".profile")) as f:
            self.assertEqual(f.read(), "export LANG=pt_PT\n")
        self.assertFalse(exists(join(self.home, ".bash_profile")))
        self.assertEqual(exists(mod.USER_CONFIG), root_existed)
        sent = {m.msg_type: m.data for m in self.emitted()}
        self.assertEqual(sent["configuration.patch"],
                         {"config": {"lang": "pt-pt"}})
        self.assertEqual(sent["system.configure.language.complete"],
                         {"lang": "pt-pt"})

    def test_other_lines_of_the_profile_stay(self):
        profile = touch(join(self.home, ".bash_profile"),
                        "PATH=$PATH:~/bin\nexport LANG=en_US\n. ~/.bashrc")
        self.as_root(self.plugin.handle_configure_language_request,
                     {"language_code": "pt_PT.UTF-8"})
        with open(profile) as f:
            self.assertEqual(
                f.read(),
                "PATH=$PATH:~/bin\nexport LANG=pt_PT.UTF-8\n. ~/.bashrc")
        with open(join(self.home, CONFIGS[0])) as f:
            self.assertEqual(json.load(f)["lang"], "pt-pt")

    def test_a_profile_without_a_language_line_gets_one(self):
        profile = touch(join(self.home, ".bash_profile"), "alias ll='ls -l'")
        self.as_root(self.plugin.handle_configure_language_request,
                     {"language_code": "gl_ES"})
        with open(profile) as f:
            self.assertEqual(f.read(),
                             "alias ll='ls -l'\nexport LANG=gl_ES\n")

    def test_a_user_with_only_a_profile_keeps_it_in_use(self):
        profile = touch(join(self.home, ".profile"), ". ~/.bashrc\n")
        self.as_root(self.plugin.handle_configure_language_request,
                     {"language_code": "pt_PT"})
        with open(profile) as f:
            self.assertEqual(f.read(), ". ~/.bashrc\nexport LANG=pt_PT\n")
        self.assertFalse(exists(join(self.home, ".bash_profile")))

    def test_bash_login_is_read_before_profile(self):
        login = touch(join(self.home, ".bash_login"), "")
        profile = touch(join(self.home, ".profile"), "")
        self.as_root(self.plugin.handle_configure_language_request,
                     {"language_code": "pt_PT"})
        with open(login) as f:
            self.assertEqual(f.read(), "export LANG=pt_PT\n")
        with open(profile) as f:
            self.assertEqual(f.read(), "")
        self.assertFalse(exists(join(self.home, ".bash_profile")))

    def test_what_is_not_a_language_tag_is_refused(self):
        self.as_root(self.plugin.handle_configure_language_request,
                     {"language_code": "not a language"})
        self.assertEqual(self.children, [])
        self.assertEqual(self.emitted(), [])
        self.assertFalse(exists(join(self.home, ".bash_profile")))
        self.assertFalse(exists(join(self.home, ".profile")))

    def test_a_failed_child_is_not_reported_complete(self):
        with patch(f"{MOD}.os.geteuid", return_value=0), \
                patch("pwd.getpwnam", return_value=self.user), \
                patch(f"{MOD}.os.getgrouplist", return_value=[4343]), \
                patch(f"{MOD}.subprocess.run",
                      return_value=MagicMock(returncode=1)):
            self.plugin.handle_configure_language_request(
                Message("x", {"language_code": "pt_PT"}))
        self.assertEqual([m.msg_type for m in self.emitted()], [])


class TestAsTheUser(TargetUserCase):
    @patch(f"{MOD}.subprocess.run")
    @patch(f"{MOD}.os.geteuid", return_value=4242)
    def test_no_child_process(self, _, run):
        self.plugin.handle_factory_reset_request(Message("x", {
            "wipe_cache": False, "wipe_data": False, "wipe_logs": False,
            "wipe_configs": False, "reset_hardware": False, "script": False,
            "reboot": False}))
        run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
