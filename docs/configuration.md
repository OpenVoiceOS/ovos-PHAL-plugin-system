# Configuration and run modes
<!-- agent-hint
covers: entry points, user mode, admin mode, permissions, core service restart, scripts, limits
source: ovos_PHAL_plugin_system/__init__.py, pyproject.toml
generated: no
verify: python3 docs/check_examples.py
see: ../README.md, bus-messages.md
-->

This page tells you how to run the plugin as a user or as root.
The [README](../README.md#configuration) lists each configuration key.

## Entry points

| Run mode | Entry point group | Class | Service |
|---|---|---|---|
| User | `opm.phal` | `SystemEventsPlugin` | `ovos_PHAL` |
| Admin | `opm.phal.admin` | `SystemEventsAdminPlugin` | `ovos_PHAL_admin` |

The name of the two entry points is `ovos-PHAL-plugin-system`.
[ovos-plugin-manager](https://github.com/OpenVoiceOS/ovos-plugin-manager) finds the plugin by these entry points.

## User mode

The `ovos_PHAL` service loads the plugin without configuration.
The settings go under `PHAL.ovos-PHAL-plugin-system`:

```json
{
  "PHAL": {
    "ovos-PHAL-plugin-system": {
      "ssh_service": "ssh.service"
    }
  }
}
```

`"enabled": false` in this block turns the plugin off.

## Admin mode

The `ovos_PHAL_admin` service loads the plugin only with `"enabled": true` under `PHAL.admin.ovos-PHAL-plugin-system`.
The settings go in the same block.

The two services follow these rules:

- When `PHAL.admin` has an entry for the plugin, `ovos_PHAL` does not load it. This is also true when the entry has `"enabled": false`.
- When `PHAL` has an entry for the plugin, `ovos_PHAL_admin` does not load it.

If the two sections name the plugin, no service loads it.

The two services must read the `PHAL.admin` block.
`ovos_PHAL_admin` runs as root, so it reads the user configuration of root, not of the OpenVoiceOS user.
Put the block in the system configuration, `/etc/mycroft/mycroft.conf`.

In admin mode, the factory reset and the language message work on the home folder of the root process.
They do not work on the home folder of the OpenVoiceOS user, unless the environment of the service sets `HOME` and the `XDG_*` variables.

## Permissions

For SSH, reboot and shutdown, the plugin calls `systemctl` without `sudo`.
In user mode, the system must permit these commands for that user, for example with a polkit rule.
The package has no polkit rule.

## Core service restart

The `system.mycroft.service.restart` message restarts the service in `core_service`.
On a HiveMind satellite, set `core_service` to the satellite service, for example `hivemind-satellite.service`.

In admin mode, the plugin does these steps:

1. It takes the user from `core_service_user`, or from the `SUDO_USER` environment variable.
2. It runs `systemctl --user --machine=<user>@.host restart <core_service>`.
3. If there is no user, or the command fails, it runs `systemctl restart <core_service>`.
4. If that command also fails, it sends `system.mycroft.service.restart.failed` and shows "Restart failed" on the GUI.

In user mode, the plugin runs `systemctl restart <core_service> --user`.
It does not read the exit status, so it does not report a failed restart.

## Scripts

`reboot_script` and `shutdown_script` name a file, and `~` in the path is expanded.
When the file exists, the plugin runs it through the shell.
When it does not exist, the plugin runs `systemctl`.
[Factory reset](factory-reset.md#reset-script) tells you how `reset_script` runs.

## GUI language

The plugin looks up each message using the current OVOS `lang` setting.
For example, `zh_CN` loads `locale/zh-cn.json`. If a message is missing,
the plugin tries the base language and then English. The confirmation of
a language change uses the newly selected language.

To add a translation, copy `ovos_PHAL_plugin_system/locale/en.json` to a new
file in the same folder. Use a lowercase language tag for the filename, such
as `de.json` or `pt-br.json`. Translate the values and keep the `{language}`
placeholder in `language_changed`.

## Limits

- The plugin runs shell commands and does not use D-Bus, which matters in a container ([issue 33](https://github.com/OpenVoiceOS/ovos-PHAL-plugin-system/issues/33)).

---
[Home](index.md) · [Next →](bus-messages.md)
