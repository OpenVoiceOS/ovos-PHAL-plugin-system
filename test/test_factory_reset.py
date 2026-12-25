"""Tests for the factory-reset config wipe path.

The code under test deletes files, so every path must be inside the scratch
directory that conftest creates.
"""
import os
import unittest
from os.path import expanduser, join

from .conftest import SCRATCH

import ovos_PHAL_plugin_system as mod


def _config_paths():
    old_user_config = join(expanduser('~'), '.' + mod.get_xdg_base(),
                           mod.get_config_filename())
    return (old_user_config, mod.USER_CONFIG, mod.ASSISTANT_CONFIG,
            mod.WEB_CONFIG_CACHE)


class FakeBus:
    """Minimal bus double - no real connection, no real IO."""

    def on(self, *args, **kwargs):
        pass

    def once(self, *args, **kwargs):
        pass

    def remove(self, *args, **kwargs):
        pass

    def emit(self, *args, **kwargs):
        pass


class TestFactoryResetConfigWipe(unittest.TestCase):
    def setUp(self):
        for p in _config_paths():
            if os.path.commonpath([SCRATCH, os.path.realpath(p)]) != SCRATCH:
                self.fail(f"refusing to run: the reset would delete {p}, "
                          f"which is outside {SCRATCH}")
        self.addCleanup(self._remove_config)

    def _remove_config(self):
        for p in _config_paths():
            if os.path.isfile(p):
                os.remove(p)

    def _make_plugin(self):
        plugin = mod.SystemEventsPlugin.__new__(mod.SystemEventsPlugin)
        plugin.bus = FakeBus()
        plugin.config = {}
        plugin.factory_reset_plugs = []
        return plugin

    def _touch(self, path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write("{}")

    def _reset_message(self):
        from ovos_bus_client.message import Message
        return Message("system.factory.reset", {
            "wipe_cache": False,
            "wipe_data": False,
            "wipe_logs": False,
            "wipe_configs": True,
            "reset_hardware": False,
            "script": False,
            "reboot": False,
        })

    def test_removes_all_config_paths_when_present(self):
        for p in _config_paths():
            self._touch(p)

        plugin = self._make_plugin()
        plugin.handle_factory_reset_request(self._reset_message())

        for p in _config_paths():
            self.assertFalse(os.path.isfile(p), f"expected {p} to be removed")

    def test_missing_config_paths_are_skipped_without_error(self):
        # nothing created on disk - none of the paths exist
        plugin = self._make_plugin()
        # should not raise
        plugin.handle_factory_reset_request(self._reset_message())

    def test_wipe_configs_false_leaves_files_untouched(self):
        for p in _config_paths():
            self._touch(p)

        from ovos_bus_client.message import Message
        message = Message("system.factory.reset", {
            "wipe_cache": False,
            "wipe_data": False,
            "wipe_logs": False,
            "wipe_configs": False,
            "reset_hardware": False,
            "script": False,
            "reboot": False,
        })

        plugin = self._make_plugin()
        plugin.handle_factory_reset_request(message)

        for p in _config_paths():
            self.assertTrue(os.path.isfile(p), f"expected {p} to survive")


if __name__ == "__main__":
    unittest.main()
