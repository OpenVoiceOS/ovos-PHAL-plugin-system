"""Exercise the display callbacks without starting services or a GUI."""
from unittest.mock import MagicMock, patch

import pytest
from ovos_bus_client.message import Message

import ovos_PHAL_plugin_system as mod


@pytest.fixture
def plugin():
    instance = mod.SystemEventsPlugin.__new__(mod.SystemEventsPlugin)
    instance.gui = MagicMock()
    instance.bus = MagicMock()
    return instance


def test_language_is_read_for_each_event(plugin):
    with patch.object(mod, "Configuration", return_value={"lang": "zh_CN"}) as config:
        plugin.handle_ssh_enabled(Message("system.ssh.enabled"))
        plugin.gui.show_status_animation.assert_called_once_with("SSH 已启用", True)

        config.return_value["lang"] = "not-supported"
        plugin.handle_ssh_disabled(Message("system.ssh.disabled"))
        plugin.gui.show_status_animation.assert_called_with("SSH Disabled", False)


def test_loading_animation_respects_display_flag(plugin):
    with patch.object(mod, "Configuration", return_value={"lang": "zh-cn"}):
        plugin.handle_rebooting(Message("system.reboot.start", {"display": False}))
        plugin.gui.show_loading_animation.assert_not_called()
        plugin.handle_rebooting(Message("system.reboot.start"))
        plugin.gui.show_loading_animation.assert_called_once_with(
            "正在重启", override_animations=True, override_idle=True)


def test_language_change_uses_new_locale(plugin, tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    with patch.object(mod, "set_default_lang"), patch.object(mod, "update_mycroft_config"):
        plugin.handle_configure_language_request(
            Message("system.configure.language", {"language_code": "zh_CN", "display": True}))
    plugin.gui.show_status_animation.assert_called_once_with("语言已更改为 zh-cn", True)


def test_partial_locale_falls_back_per_message():
    messages = {"en": {"restart_failed": "Restart failed"},
                "fr": {"rebooting": "Redémarrage"},
                "fr-ca": {"ssh_disabled": "SSH désactivé"}}
    with patch.object(mod, "_gui_catalogs", return_value=messages):
        assert mod._gui_text("ssh_disabled", "fr_CA") == "SSH désactivé"
        assert mod._gui_text("rebooting", "fr_CA") == "Redémarrage"
        assert mod._gui_text("restart_failed", "fr_CA") == "Restart failed"
