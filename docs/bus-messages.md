# Bus messages
<!-- agent-hint
covers: each bus message that the plugin receives or sends, with data keys and defaults
source: ovos_PHAL_plugin_system/__init__.py
generated: no
verify: python3 docs/check_examples.py
see: configuration.md, factory-reset.md
-->

This page lists the messages of the plugin.
Use it to send a request or to react to a result.

## Messages the plugin listens for

| Message | Data read, with default | What the plugin does |
|---|---|---|
| `system.ssh.status` | none | Replies with `system.ssh.status.response`. |
| `system.ssh.enable` | none | Enables and starts `ssh_service`. |
| `system.ssh.disable` | none | Stops and disables `ssh_service`. |
| `system.ssh.enabled` | `display`: `true` | Shows "SSH Enabled". |
| `system.ssh.disabled` | `display`: `true` | Shows "SSH Disabled". |
| `system.reboot` | none | Sends `system.reboot.start`, then reboots. |
| `system.reboot.start` | `display`: `true` | Shows "Rebooting". |
| `system.shutdown` | none | Sends `system.shutdown.start`, then powers off. |
| `system.shutdown.start` | `display`: `true` | Shows "Shutting Down". |
| `system.factory.reset` | see [Factory reset](factory-reset.md) | Runs a factory reset. |
| `system.factory.reset.register` | `skill_id` | Records a plugin that takes part in a factory reset. |
| `system.factory.reset.phal.complete` | `skill_id` | Records that a plugin completed its reset. The plugin listens only during a reset. |
| `system.configure.language` | `language_code`: `en_US`, `display`: `false` | Sets the system language. |
| `system.mycroft.service.restart` | `display`: `true` | Restarts `core_service`. |
| `system.mycroft.service.restart.start` | `display`: `true` | Shows "Restarting". |
| `system.clock.synced` | `display`: `true` | Shows "Clock Synchronized". |

`display`: `false` in the data stops the GUI animation.

## Messages the plugin emits

| Message | Data | When |
|---|---|---|
| `system.ssh.status.response` | `enabled` | After `system.ssh.status`. `enabled` is `true` when the service is active. |
| `system.ssh.enabled` | data of the request | After the enable commands run. |
| `system.ssh.disabled` | data of the request | After the disable commands run. |
| `system.reboot.start` | data of the request | Before the reboot. |
| `system.shutdown.start` | data of the request | Before the power off. |
| `system.configure.language.complete` | `lang` | After the language change. |
| `system.mycroft.service.restart.start` | data of the request | Before the restart. |
| `system.mycroft.service.restart.failed` | `service` | When the admin plugin cannot restart the service. |
| `system.factory.reset.ping` | none | When the plugin loads, and at the start of a reset. |
| `system.factory.reset.start` | none | At the start of a reset. |
| `system.factory.reset.phal` | data of the request | When a registered plugin must reset. |
| `ovos.shell.exec.factory.reset` | `script` | When ovos-shell must run the reset script. |
| `system.factory.reset.complete` | none | After the plugin runs the reset script itself. |
| `system.reboot` | none | At the end of a reset with `reboot`. |

The plugin sends `system.ssh.enabled` and `system.ssh.disabled` also when `systemctl` fails.
To know the state, send `system.ssh.status`.

A language change also sends `configuration.patch`.
See [System language](#system-language).

## System language

The `system.configure.language` handler does these steps:

1. It replaces the content of `$HOME/.bash_profile` with one line that sets `LANG`.
2. It changes `language_code` to lower case and `_` to `-`, for example `en_US` to `en-us`.
3. It writes that value as `lang` in the user configuration of the process.
4. It sends `configuration.patch` with `{"config": {"lang": "<value>"}}`. A service that listens for this message applies the change.
5. It sends `system.configure.language.complete`.

## GUI

The animations go to the GUI service as the `SYSTEM_Status` and `SYSTEM_Loading` pages.

---
[← Prev](configuration.md) · [Home](index.md) · [Next →](factory-reset.md)
