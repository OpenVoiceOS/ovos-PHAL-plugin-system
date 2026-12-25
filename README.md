# ovos-PHAL-plugin-system
<!-- agent-hint
covers: what the plugin does, install, configuration keys, one bus example
source: ovos_PHAL_plugin_system/__init__.py, pyproject.toml
generated: no
verify: python3 docs/check_examples.py
see: docs/index.md
-->

This [OpenVoiceOS](https://github.com/OpenVoiceOS) PHAL plugin runs host operations when a message on the messagebus asks for them.
The operations are reboot, shutdown, SSH on or off, system language, core service restart and factory reset.

## Install

```bash
uv pip install --prerelease=allow ovos-PHAL-plugin-system
```

Use `--prerelease=allow`, because `core_service_user`, the `system.mycroft.service.restart.failed` message and the removal of `runtime.conf` on factory reset are in prerelease versions only.

Install the package in the environment of the service that loads it, then restart that service.
[ovos-PHAL](https://github.com/OpenVoiceOS/ovos-PHAL) has the two services: `ovos_PHAL` runs as a user, and `ovos_PHAL_admin` runs as root.
The SSH, reboot, shutdown and restart operations use `systemctl`.

## Configuration

`ovos_PHAL` loads the plugin without configuration.
To run it as root in `ovos_PHAL_admin`, put this block in `/etc/mycroft/mycroft.conf`:

```json
{
  "PHAL": {
    "admin": {
      "ovos-PHAL-plugin-system": {
        "enabled": true,
        "core_service": "ovos.service",
        "core_service_user": "ovos"
      }
    }
  }
}
```

In user mode, the same keys go under `PHAL.ovos-PHAL-plugin-system`.
Name the plugin in only one of the two sections.
[Configuration and run modes](docs/configuration.md) gives the reason.

| Key | Default | Effect |
|---|---|---|
| `core_service` | `ovos.service` | The systemd service that `system.mycroft.service.restart` restarts. |
| `core_service_user` | not set | The user who owns `core_service`, for the admin plugin. When not set, the plugin uses `SUDO_USER`. |
| `ssh_service` | `sshd.service` | The systemd service that the SSH messages control. |
| `reboot_script` | not set | A script that runs in place of `systemctl reboot -i`. |
| `shutdown_script` | not set | A script that runs in place of `systemctl poweroff -i`. |
| `reset_script` | not set | A script that runs during a factory reset. |
| `use_external_factory_reset` | not set | `true` sends the reset script to ovos-shell. When not set, the plugin does this if an `ovos-shell` process runs. |
| `sudo` | `true` | The plugin reads this key and does not use it. |

## Before you use it

> **Warning:** each client of the messagebus can send these messages. Keep the messagebus on localhost.

- A `system.factory.reset` message with no data deletes the configuration, data, cache and logs, and then reboots the device.
- A `system.configure.language` message replaces the content of `$HOME/.bash_profile`.

## Example

This script asks the plugin if the SSH service is active.
Run it on a device where the messagebus and PHAL run.

```python
from ovos_bus_client import MessageBusClient
from ovos_bus_client.message import Message

bus = MessageBusClient()
bus.run_in_thread()
reply = bus.wait_for_response(Message("system.ssh.status"))
if reply:
    print(reply.data["enabled"])  # True when the SSH service is active
bus.close()
```

## Documentation

| Page | What you get there |
|---|---|
| [Configuration and run modes](docs/configuration.md) | User mode, admin mode, permissions, core service restart, limits |
| [Bus messages](docs/bus-messages.md) | Each message that the plugin receives or sends, with its data |
| [Factory reset](docs/factory-reset.md) | The steps, the files that go away, and how a plugin takes part |
| [PHAL in the OVOS technical manual](https://openvoiceos.github.io/beta-technical-manual/phal/) | The PHAL services, their loading rules and their security model |

## License

[Apache-2.0](LICENSE)
