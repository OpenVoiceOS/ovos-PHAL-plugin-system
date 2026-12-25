# AGENTS.md

PHAL plugin for OpenVoiceOS that runs host operations on bus messages: reboot, shutdown, SSH, language, core service restart and factory reset.

## Map

| Path | Holds |
|---|---|
| `ovos_PHAL_plugin_system/__init__.py` | All the code: user plugin, admin plugin and their validators |
| `ovos_PHAL_plugin_system/version.py` | Version block, written by the release workflows |
| `test/` | Tests of the factory reset config wipe and of the core service restart |
| `pyproject.toml` | Dependencies and the `opm.phal` and `opm.phal.admin` entry points |
| `docs/` | User documentation and `check_examples.py` |
| `.github/workflows/` | CI, mostly reusable workflows from OpenVoiceOS/gh-automations |

## Set up and test

```bash
uv venv
uv pip install --python .venv/bin/python --prerelease=allow -e . pytest
.venv/bin/pytest test -v          # .github/workflows/build-tests.yml
uvx ruff@0.15.22 check .          # .github/workflows/lint.yml, reports only
python3 docs/check_examples.py    # docs tables against the source
```

`build-tests.yml` also builds the package with `uv build` and installs the wheel. The tests import the source tree, because `test/__init__.py` makes pytest put the repository root first on the import path.

## Rules

- The code deletes files and runs `systemctl`. A test must not touch the real home: `test/conftest.py` sets a scratch `HOME` and `XDG_*` before `ovos_config` is imported.
- `test/test_factory_reset.py` fails when a config path is outside that scratch folder. Do not remove this guard.
- `test/test_service_restart.py` mocks `subprocess.run` and `restart_service`. Keep each `systemctl` call mocked in a test.
- Do not edit `version.py`.
- Base branch for pull requests: `dev`.
- A change to a config key, a bus message or a reset data key needs the same change in `README.md` or `docs/`. `python3 docs/check_examples.py` finds the difference.
