"""The actions that the admin plugin runs as another user."""
import json
import sys

from ovos_PHAL_plugin_system import wipe_user_files, write_user_language

ACTIONS = {"wipe": wipe_user_files, "language": write_user_language}

if __name__ == "__main__":
    sys.exit(0 if ACTIONS[sys.argv[1]](json.loads(sys.argv[2])) else 1)
