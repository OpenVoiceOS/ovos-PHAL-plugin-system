"""Give the tests a scratch home before anything imports ovos_config.

ovos_config.locations fixes its paths when it is imported, so a test that
changes the environment later still sees the config of the real user.
"""
import os
import tempfile

_scratch_dir = tempfile.TemporaryDirectory(prefix="phal-system-test-")
SCRATCH = os.path.realpath(_scratch_dir.name)

for _var, _sub in (("HOME", "home"),
                   ("XDG_CONFIG_HOME", "config"),
                   ("XDG_DATA_HOME", "data"),
                   ("XDG_STATE_HOME", "state"),
                   ("XDG_CACHE_HOME", "cache")):
    _path = os.path.join(SCRATCH, _sub)
    os.makedirs(_path)
    os.environ[_var] = _path

# This variable replaces the web cache path that ovos_config derives from XDG.
os.environ.pop("MYCROFT_WEB_CACHE", None)
