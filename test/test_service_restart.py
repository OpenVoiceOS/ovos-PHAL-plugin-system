"""Tests for restarting the core service from the plugin."""
import unittest
from unittest.mock import MagicMock, patch

from ovos_bus_client.message import Message

import ovos_PHAL_plugin_system as mod

MOD = "ovos_PHAL_plugin_system"


def make_plugin(config=None):
    plugin = mod.SystemEventsPlugin.__new__(mod.SystemEventsPlugin)
    plugin.bus = MagicMock()
    plugin.gui = MagicMock()
    plugin.config = config or {}
    plugin.core_service_name = "hivemind-satellite.service"
    return plugin


def run_result(code):
    return MagicMock(returncode=code)


def emitted(plugin):
    return [c.args[0].msg_type for c in plugin.bus.emit.call_args_list]


class TestRestartAsRoot(unittest.TestCase):
    @patch(f"{MOD}.os.geteuid", return_value=0)
    @patch(f"{MOD}.subprocess.run", return_value=run_result(0))
    def test_user_service_of_configured_user(self, run, _):
        plugin = make_plugin({"core_service_user": "ovos"})
        self.assertTrue(plugin.handle_mycroft_restart_request(Message("x")))
        run.assert_called_once_with(
            ["systemctl", "--user", "--machine=ovos@.host", "restart",
             "hivemind-satellite.service"])
        self.assertNotIn("system.mycroft.service.restart.failed", emitted(plugin))

    @patch.dict(f"{MOD}.os.environ", {"SUDO_USER": "pi"})
    @patch(f"{MOD}.os.geteuid", return_value=0)
    @patch(f"{MOD}.subprocess.run", return_value=run_result(0))
    def test_sudo_user_fallback(self, run, _):
        make_plugin().handle_mycroft_restart_request(Message("x"))
        self.assertEqual(run.call_args.args[0][2], "--machine=pi@.host")

    @patch(f"{MOD}.os.geteuid", return_value=0)
    @patch(f"{MOD}.subprocess.run",
           side_effect=[run_result(1), run_result(0)])
    def test_falls_back_to_system_service(self, run, _):
        plugin = make_plugin({"core_service_user": "ovos"})
        self.assertTrue(plugin.handle_mycroft_restart_request(Message("x")))
        self.assertEqual(run.call_args.args[0],
                         ["systemctl", "restart", "hivemind-satellite.service"])

    @patch.dict(f"{MOD}.os.environ", {}, clear=False)
    @patch(f"{MOD}.os.geteuid", return_value=0)
    @patch(f"{MOD}.subprocess.run", return_value=run_result(1))
    def test_failure_emits_failed_and_shows_error(self, run, _):
        mod.os.environ.pop("SUDO_USER", None)
        plugin = make_plugin({"core_service_user": "ovos"})
        self.assertFalse(plugin.handle_mycroft_restart_request(Message("x")))
        self.assertIn("system.mycroft.service.restart.failed", emitted(plugin))
        plugin.gui.show_status_animation.assert_called_once_with(
            "Restart failed", False)


class TestRestartAsUser(unittest.TestCase):
    @patch(f"{MOD}.os.geteuid", return_value=1000)
    @patch(f"{MOD}.restart_service")
    def test_user_service_unchanged(self, restart, _):
        plugin = make_plugin({"core_service_user": "ovos"})
        self.assertTrue(plugin.handle_mycroft_restart_request(Message("x")))
        restart.assert_called_once_with("hivemind-satellite.service",
                                        sudo=False, user=True)

    @patch(f"{MOD}.os.geteuid", return_value=1000)
    @patch(f"{MOD}.restart_service", side_effect=OSError)
    def test_failure_emits_failed(self, restart, _):
        plugin = make_plugin()
        self.assertFalse(plugin.handle_mycroft_restart_request(Message("x")))
        self.assertEqual(restart.call_count, 2)
        self.assertIn("system.mycroft.service.restart.failed", emitted(plugin))


if __name__ == "__main__":
    unittest.main()
