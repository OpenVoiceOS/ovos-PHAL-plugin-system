# ovos-PHAL-plugin-system

This PHAL plugin gives OpenVoiceOS commands to control the host system. It handles NTP sync, SSH, reboot, shutdown, factory reset, and language configuration through bus events. The plugin does not yet define a dbus interface.

## Install

```bash
pip install ovos-PHAL-plugin-system
```

## Config

This plugin can run as an admin plugin. An admin plugin runs as root. To enable it, add this to `mycroft.conf`:

```javascript
{
"PHAL": {
    "admin": {
        "ovos-PHAL-plugin-system": {"enabled": true}
    }
}
}
```

If you omit this config, the plugin runs as the regular user. In that case, you need a polkit policy that allows `systemctl` without `sudo`. This policy is not yet implemented.

### Restarting the core service

The `system.mycroft.service.restart` event restarts the service in `core_service` (default `ovos.service`). Set these keys in the plugin config:

```javascript
{"PHAL": {"admin": {"ovos-PHAL-plugin-system": {
    "enabled": true,
    "core_service": "hivemind-satellite.service",
    "core_service_user": "ovos"
}}}}
```

As an admin plugin (root), the plugin restarts the user service of `core_service_user` with `systemctl --user --machine=<user>@.host restart <service>`. If you omit the key, the plugin uses `SUDO_USER`. If the user service restart fails, the plugin tries a system service of the same name. If both fail, the plugin emits `system.mycroft.service.restart.failed` and shows a "Restart failed" message in the GUI. As a regular user, the plugin restarts the user service of the current user.

### Acting for a user as root

As an admin plugin, the plugin runs with root's folders. When `core_service_user` names another user, a factory reset and a language change (`system.configure.language`) act on that user's config, data, cache and state folders, in the XDG default places below the home. XDG folders that the user moved are not touched. They run in a child process with the uid, gid and groups of that user. An unknown user name leaves all files in place and logs an error. A factory reset that cannot wipe all files stops there, with no hardware reset, script or reboot. A language change replaces only the `LANG` line of the login file that bash reads, the first of `~/.bash_profile`, `~/.bash_login` and `~/.profile`, and creates `~/.profile` when there is none. The language code is checked. Without the key, both act on the folders of the process.

## Usage

The plugin listens for these bus events and reacts to each one:

```python
self.bus.on("system.ntp.sync", self.handle_ntp_sync_request)
self.bus.on("system.ssh.status", self.handle_ssh_status)
self.bus.on("system.ssh.enable", self.handle_ssh_enable_request)
self.bus.on("system.ssh.disable", self.handle_ssh_disable_request)
self.bus.on("system.reboot", self.handle_reboot_request)
self.bus.on("system.shutdown", self.handle_shutdown_request)
self.bus.on("system.factory.reset", self.handle_factory_reset_request)
self.bus.on("system.factory.reset.register", self.handle_reset_register)
self.bus.on("system.configure.language", self.handle_configure_language_request)
self.bus.on("system.mycroft.service.restart", self.handle_mycroft_restart_request)
```

## Related projects

- [OpenVoiceOS/ovos-PHAL](https://github.com/OpenVoiceOS/ovos-PHAL): the hardware abstraction layer that loads this plugin
- [OpenVoiceOS/ovos-plugin-manager](https://github.com/OpenVoiceOS/ovos-plugin-manager): plugin loader and admin plugin support

## License

Apache-2.0
