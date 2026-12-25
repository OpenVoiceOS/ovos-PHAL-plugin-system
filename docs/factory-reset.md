# Factory reset
<!-- agent-hint
covers: the factory reset steps, data keys, deleted files, reset script, plugin participation
source: ovos_PHAL_plugin_system/__init__.py
generated: no
verify: python3 docs/check_examples.py
see: bus-messages.md, configuration.md
-->

This page tells you what a `system.factory.reset` message does.
Read it before you send one.

> **Warning:** each data key is `true` when the message does not set it. A message with no data deletes everything in the list below and reboots the device.

## Example

This message deletes only the cache and the logs:

```python
from ovos_bus_client import MessageBusClient
from ovos_bus_client.message import Message

bus = MessageBusClient()
bus.run_in_thread()
bus.emit(Message("system.factory.reset", {
    "wipe_data": False,
    "wipe_configs": False,
    "reset_hardware": False,
    "script": False,
    "reboot": False,
}))
bus.close()
```

## Data keys

| Data key | Default | Effect |
|---|---|---|
| `wipe_cache` | `true` | Deletes the cache folder. |
| `wipe_data` | `true` | Deletes the data folder and the database files. |
| `wipe_logs` | `true` | Deletes the state folder. |
| `wipe_configs` | `true` | Deletes the configuration files. |
| `reset_hardware` | `true` | Asks the registered plugins to reset. |
| `script` | `true` | Runs `reset_script`. |
| `reboot` | `true` | Sends `system.reboot` at the end. |

## Files that go away

The folder name `mycroft` and the file name `mycroft.conf` are the defaults of ovos-config.
The paths belong to the user that runs the process.
When an `XDG_*` variable is not set, its XDG default applies: `~/.cache`, `~/.local/share`, `~/.local/state` or `~/.config`.

- `wipe_cache`: `$XDG_CACHE_HOME/mycroft`
- `wipe_data`: `$XDG_DATA_HOME/mycroft`, and the files of the databases below
- `wipe_logs`: `$XDG_STATE_HOME/mycroft`
- `wipe_configs`:
  - `$XDG_CONFIG_HOME/mycroft/mycroft.conf`
  - `$XDG_CONFIG_HOME/mycroft/runtime.conf`
  - `$XDG_CONFIG_HOME/mycroft/web_cache.json`, or the path in `MYCROFT_WEB_CACHE`
  - `~/.mycroft/mycroft.conf`

`wipe_data` deletes these `json_database` stores:

| Store type | Names |
|---|---|
| `JsonStorageXDG` | `ovos_device_info`, `ovos_oauth`, `ovos_oauth_apps`, `ovos_devices`, `ovos_metrics`, `ovos_preferences`, `ovos_skills_meta` |
| `JsonDatabaseXDG` | `ovos_metrics`, `ovos_utterances`, `ovos_wakewords` |

## Order of the steps

```mermaid
flowchart TD
    A[system.factory.reset] --> B[send reset.start and reset.ping]
    B --> C[delete the files]
    C --> D{reset_hardware and a registered plugin?}
    D -- yes --> E[send reset.phal and wait, 60 s at most]
    D -- no --> F{script and reset_script exists?}
    E --> F
    F -- ovos-shell --> G[send ovos.shell.exec.factory.reset]
    F -- local --> H[run the script, send reset.complete]
    F -- no --> I{reboot?}
    G --> I
    H --> I
    I -- yes --> J[send system.reboot]
```

## Reset script

The script step runs only when `reset_script` names a file that exists.
`use_external_factory_reset` selects who runs it:

- `true`: the plugin sends `ovos.shell.exec.factory.reset` with the script path. It does not wait for the script, so the reboot step follows at once.
- `false`: the plugin runs the script through the shell, then sends `system.factory.reset.complete`.
- not set: the plugin uses the first path when an `ovos-shell` process runs, and the second path when it does not.

Without a reset script, the plugin sends no `system.factory.reset.complete`.

## A plugin that takes part

1. Listen for `system.factory.reset.ping`.
2. Answer with `system.factory.reset.register` and your `skill_id` in the data.
3. Listen for `system.factory.reset.phal`, and reset your hardware.
4. Send `system.factory.reset.phal.complete` with the same `skill_id`.

A `system.factory.reset.register` message with no `skill_id` starts a factory reset when its data has `reset_hardware`, `wipe_cache`, `wipe_config`, `wipe_data` or `wipe_logs`.
This form is deprecated.
Send `system.factory.reset`.

---
[← Prev](bus-messages.md) · [Home](index.md)
