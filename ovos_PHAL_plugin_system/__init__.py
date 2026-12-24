import json
import os
import pwd
import re
import shutil
import subprocess
import sys
from os.path import dirname, join, expanduser
from threading import Event

from json_database import JsonStorageXDG, JsonDatabaseXDG
from ovos_bus_client.apis.gui import GUIInterface
from ovos_bus_client.message import Message
from ovos_config.config import Configuration, update_mycroft_config
from ovos_config.locale import set_default_lang
from ovos_config.locations import ASSISTANT_CONFIG, USER_CONFIG, WEB_CONFIG_CACHE
from ovos_config.meta import get_xdg_base, get_config_filename
from ovos_plugin_manager.phal import AdminPlugin, PHALPlugin
from ovos_plugin_manager.templates.phal import PHALValidator, AdminValidator
from ovos_utils import classproperty
from ovos_utils.log import LOG
from ovos_utils.process_utils import RuntimeRequirements
from ovos_utils.system import is_process_running, check_service_active, \
    restart_service
from ovos_utils.xdg_utils import xdg_state_home, xdg_cache_home, xdg_data_home


# a line that only assigns LANG, not one that sets it for a single command
LANG_LINE = re.compile(r"\s*(export\s+)?LANG=\S*\s*(#.*)?$")
# pt, pt_PT, pt-PT, pt_PT.UTF-8, ca_ES@valencia
LANGUAGE_TAG = re.compile(
    r"[A-Za-z]{2,3}([_-][A-Za-z0-9]{2,8})*(\.[A-Za-z0-9-]+)?(@[A-Za-z]+)?")
CHILD_TIMEOUT = 300


def wipe_user_files(data: dict) -> bool:
    """Delete the cache, data, logs and configs of the user this process is.

    False when something stays that should be gone.
    """
    failed = []

    # what is not there is not a failure; what cannot be seen or removed is
    def rmtree(path):
        def onerror(_, name, exc_info):
            if not issubclass(exc_info[0], FileNotFoundError):
                failed.append(name)

        shutil.rmtree(path, onerror=onerror)

    def remove(path):
        try:
            os.remove(path)
        except FileNotFoundError:
            pass
        except OSError:
            failed.append(path)

    wipe_cache = data.get("wipe_cache", True)
    if wipe_cache:
        p = f"{xdg_cache_home()}/{get_xdg_base()}"
        rmtree(p)

    wipe_data = data.get("wipe_data", True)
    if wipe_data:
        p = f"{xdg_data_home()}/{get_xdg_base()}"
        rmtree(p)

        # misc json databases from offline/personal backend
        for j in ["ovos_device_info",
                  "ovos_oauth",
                  "ovos_oauth_apps",
                  "ovos_devices",
                  "ovos_metrics",
                  "ovos_preferences",
                  "ovos_skills_meta"]:
            p = JsonStorageXDG(j).path
            remove(p)
        for j in ["ovos_metrics",
                  "ovos_utterances",
                  "ovos_wakewords"]:
            p = JsonDatabaseXDG(j).db.path
            remove(p)

    wipe_logs = data.get("wipe_logs", True)
    if wipe_logs:
        p = f"{xdg_state_home()}/{get_xdg_base()}"
        rmtree(p)

    wipe_cfg = data.get("wipe_configs", True)
    if wipe_cfg:
        # pre-XDG config location, kept for devices upgraded from old
        # releases; ovos_config.locations.OLD_USER_CONFIG is deprecated
        # so we reproduce its definition locally instead of importing it
        old_user_config = join(expanduser('~'), '.' + get_xdg_base(),
                               get_config_filename())
        remove(old_user_config)
        remove(USER_CONFIG)
        # runtime changes OVOS itself made at runtime (ovos-config#194)
        remove(ASSISTANT_CONFIG)
        # stale remote config cache from the deprecated web_cache stack
        remove(WEB_CONFIG_CACHE)

    if failed:
        LOG.error(f"Could not delete: {', '.join(failed)}")
    return not failed


def write_user_language(language_code: str) -> bool:
    """Set the language of the user this process is.

    Only the LANG line of the login file changes. That file is the first of
    these that bash reads: a new one before .profile would hide it.
    """
    home = os.environ["HOME"]
    path = next((p for p in (join(home, ".bash_profile"),
                             join(home, ".bash_login")) if os.path.exists(p)),
                join(home, ".profile"))
    lines = []
    if os.path.isfile(path):
        with open(path, errors="surrogateescape") as profile:
            lines = profile.read().splitlines(keepends=True)
    new = f"export LANG={language_code}"
    found = False
    for i, line in enumerate(lines):
        if LANG_LINE.match(line.rstrip("\n")):
            lines[i] = new + ("\n" if line.endswith("\n") else "")
            found = True
    if not found:
        if lines and not lines[-1].endswith("\n"):
            lines[-1] += "\n"
        lines.append(new + "\n")
    with open(path, "w", errors="surrogateescape") as profile:
        profile.write("".join(lines))
    lang = language_code.split(".")[0].split("@")[0]
    update_mycroft_config({"lang": lang.lower().replace("_", "-")})
    return True


class SystemEventsValidator(PHALValidator):
    @staticmethod
    def validate(config=None):
        """ this method is called before loading the plugin.
        If it returns False the plugin is not loaded.
        This allows a plugin to run platform checks"""
        # check if admin plugin is not enabled
        cfg = Configuration().get("PHAL", {}).get("admin", {})
        if cfg.get("ovos-PHAL-plugin-system", {}).get("enabled"):
            # run this plugin in admin mode (as root)
            return False

        LOG.info("ovos-PHAL-plugin-system running as user")
        return True


class SystemEventsPlugin(PHALPlugin):
    validator = SystemEventsValidator

    def __init__(self, bus=None, config=None):
        super().__init__(bus=bus, name="ovos-PHAL-plugin-system", config=config)
        self.gui = GUIInterface(bus=self.bus, skill_id=self.name,
                                config=self.config_core.get('gui'))
        self.bus.on("system.ssh.status", self.handle_ssh_status)
        self.bus.on("system.ssh.enable", self.handle_ssh_enable_request)
        self.bus.on("system.ssh.disable", self.handle_ssh_disable_request)
        self.bus.on("system.ssh.enabled", self.handle_ssh_enabled)
        self.bus.on("system.ssh.disabled", self.handle_ssh_disabled)
        self.bus.on("system.clock.synced", self.handle_clock_sync)
        self.bus.on("system.reboot", self.handle_reboot_request)
        self.bus.on("system.reboot.start", self.handle_rebooting)
        self.bus.on("system.shutdown", self.handle_shutdown_request)
        self.bus.on("system.shutdown.start", self.handle_shutting_down)
        self.bus.on("system.factory.reset", self.handle_factory_reset_request)
        self.bus.on("system.factory.reset.register", self.handle_reset_register)
        self.bus.on("system.configure.language", self.handle_configure_language_request)
        self.bus.on("system.mycroft.service.restart", self.handle_mycroft_restart_request)
        self.bus.on("system.mycroft.service.restart.start", self.handle_mycroft_restarting)

        self.core_service_name = config.get("core_service") or "ovos.service"
        # In Debian, ssh stays active, but sshd is removed when ssh is disabled
        self.ssh_service = config.get("ssh_service") or "sshd.service"
        self.use_root = config.get("sudo", True)

        self.factory_reset_plugs = []

        # trigger register events from phal plugins
        self.bus.emit(Message("system.factory.reset.ping"))

    @classproperty
    def runtime_requirements(self):
        return RuntimeRequirements(internet_before_load=False,
                                   network_before_load=False,
                                   requires_internet=False,
                                   requires_network=False,
                                   no_internet_fallback=True,
                                   no_network_fallback=True)

    @property
    def use_external_factory_reset(self):
        # see if PHAL service / mycroft.conf requested external handling
        external_requested = self.config.get("use_external_factory_reset")
        # auto detect ovos-shell if no explicit preference
        if external_requested is None and is_process_running("ovos-shell"):
            return True
        return external_requested or False

    def _target_user(self):
        """The user to act for when this process is root.

        None: act as this process. False: the configured user does not exist.
        """
        name = self.config.get("core_service_user")
        if not name or os.geteuid() != 0:
            return None
        try:
            user = pwd.getpwnam(name)
        except KeyError:
            LOG.error(f"core_service_user '{name}' does not exist")
            return False
        return user if user.pw_uid else None

    @staticmethod
    def _run_as(user, action: str, data) -> bool:
        """Run an action of this package in a child that is that user.

        The child has the identity of the user, so a link in the user's folders
        reaches nothing the user cannot, and new files belong to the user.
        """
        env = {"HOME": user.pw_dir, "USER": user.pw_name,
               "LOGNAME": user.pw_name, "PATH": "/usr/local/bin:/usr/bin:/bin"}
        env.update({k: os.environ[k] for k in
                    ("OVOS_CONFIG_BASE_FOLDER", "OVOS_CONFIG_FILENAME")
                    if k in os.environ})
        try:
            done = subprocess.run(
                [sys.executable, "-I", "-m", "ovos_PHAL_plugin_system",
                 action, json.dumps(data)],
                user=user.pw_uid, group=user.pw_gid,
                extra_groups=os.getgrouplist(user.pw_name, user.pw_gid),
                env=env, cwd="/", timeout=CHILD_TIMEOUT).returncode == 0
        except (OSError, subprocess.SubprocessError) as e:
            LOG.error(e)
            done = False
        if not done:
            LOG.error(f"'{action}' as {user.pw_name} failed")
        return done

    def handle_reset_register(self, message: Message):
        if not message.data.get("skill_id"):
            LOG.warning(f"Got registration request without a `skill_id`: "
                        f"{message.data}")
            if any((x in message.data for x in ('reset_hardware', 'wipe_cache',
                                                'wipe_config', 'wipe_data',
                                                'wipe_logs'))):
                LOG.warning(f"Deprecated reset request from GUI")
                self.handle_factory_reset_request(message)
            return
        sid = message.data["skill_id"]
        if sid not in self.factory_reset_plugs:
            self.factory_reset_plugs.append(sid)

    def handle_factory_reset_request(self, message: Message):
        LOG.debug(f'Factory reset request: {message.data}')
        self.bus.emit(message.forward("system.factory.reset.start"))
        self.bus.emit(message.forward("system.factory.reset.ping"))

        user = self._target_user()
        if user is None:
            wiped = wipe_user_files(message.data)
        else:
            wiped = bool(user) and self._run_as(user, "wipe", message.data)
        if not wiped:
            LOG.error("Factory reset stopped: the user's files are not wiped")
            return

        LOG.debug("Data reset completed")

        reset_phal = message.data.get("reset_hardware", True)
        if reset_phal and len(self.factory_reset_plugs):
            LOG.debug(f"Wait for reset plugins: {self.factory_reset_plugs}")
            reset_plugs = []
            event = Event()

            def on_done(message):
                nonlocal reset_plugs, event
                sid = message.data["skill_id"]
                if sid not in reset_plugs:
                    reset_plugs.append(sid)
                if all([s in reset_plugs for s in self.factory_reset_plugs]):
                    event.set()

            self.bus.on("system.factory.reset.phal.complete", on_done)
            self.bus.emit(message.forward("system.factory.reset.phal",
                                          message.data))
            event.wait(timeout=60)
            self.bus.remove("system.factory.reset.phal.complete", on_done)

        script = message.data.get("script", True)
        if script:
            script = os.path.expanduser(self.config.get("reset_script", ""))
            LOG.debug(f"Running reset script: {script}")
            if os.path.isfile(script):
                if self.use_external_factory_reset:
                    self.bus.emit(Message("ovos.shell.exec.factory.reset",
                                          {"script": script}))
                    # OVOS shell will handle all external operations here to
                    # exec script including sending complete event to whoever
                    # is listening
                else:
                    subprocess.call(script, shell=True)
                    self.bus.emit(
                        message.forward("system.factory.reset.complete"))

        reboot = message.data.get("reboot", True)
        if reboot:
            self.bus.emit(message.forward("system.reboot"))

    def handle_clock_sync(self, message: Message):
        if message.data.get("display", True):
            self.gui.show_status_animation("Clock Synchronized", True)

    def handle_ssh_enable_request(self, message: Message):
        subprocess.call(f"systemctl enable {self.ssh_service}", shell=True)
        subprocess.call(f"systemctl start {self.ssh_service}", shell=True)
        self.bus.emit(message.forward("system.ssh.enabled", message.data))

    def handle_ssh_enabled(self, message: Message):
        if message.data.get("display", True):
            self.gui.show_status_animation("SSH Enabled", True)

    def handle_ssh_disable_request(self, message: Message):
        subprocess.call(f"systemctl stop {self.ssh_service}", shell=True)
        subprocess.call(f"systemctl disable {self.ssh_service}", shell=True)
        self.bus.emit(message.forward("system.ssh.disabled", message.data))

    def handle_ssh_disabled(self, message: Message):
        # ovos-shell does not want to display
        if message.data.get("display", True):
            self.gui.show_status_animation("SSH Disabled", False)

    def handle_rebooting(self, message: Message):
        """
        reboot has started
        """
        if message.data.get("display", True):
            self.gui.show_loading_animation("Rebooting",
                                            override_animations=True,
                                            override_idle=True)

    def handle_reboot_request(self, message: Message):
        """
        Shut down and restart the system
        """
        self.bus.emit(message.forward("system.reboot.start", message.data))
        script = os.path.expanduser(self.config.get("reboot_script") or "")
        LOG.info(f"Reboot requested. script={script}")
        if script and os.path.isfile(script):
            subprocess.call(script, shell=True)
        else:
            subprocess.call("systemctl reboot -i", shell=True)

    def handle_shutting_down(self, message: Message):
        """
        shutdown has started
        """
        if message.data.get("display", True):
            self.gui.show_loading_animation("Shutting Down",
                                            override_animations=True,
                                            override_idle=True)

    def handle_shutdown_request(self, message: Message):
        """
        Turn the system completely off (with no option to inhibit it)
        """
        self.bus.emit(message.forward("system.shutdown.start", message.data))
        script = os.path.expanduser(self.config.get("shutdown_script") or "")
        LOG.info(f"Shutdown requested. script={script}")
        if script and os.path.isfile(script):
            subprocess.call(script, shell=True)
        else:
            subprocess.call("systemctl poweroff -i", shell=True)

    def handle_configure_language_request(self, message: Message):
        language_code = message.data.get('language_code', "en_US")
        if not isinstance(language_code, str) or \
                not LANGUAGE_TAG.fullmatch(language_code):
            LOG.warning("Ignoring a language code that is not a language tag")
            return
        user = self._target_user()
        if user is False:
            return
        if user and not self._run_as(user, "language", language_code):
            return
        if not user:
            write_user_language(language_code)

        language_code = language_code.split(".")[0].split("@")[0]
        language_code = language_code.lower().replace("_", "-")
        set_default_lang(language_code)
        # tell the Configuration objects on the bus
        self.bus.emit(Message("configuration.patch",
                              {"config": {"lang": language_code}}))

        # NOTE: this one defaults to False
        # it is usually part of other groups of actions that may
        # provide their own UI
        if message.data.get("display", False):
            self.gui.show_status_animation(f"Language changed to {language_code}", True)

        self.bus.emit(Message('system.configure.language.complete',
                              {"lang": language_code}))

    def handle_mycroft_restarting(self, message: Message):
        if message.data.get("display", True):
            self.gui.show_loading_animation("Restarting",
                                            override_animations=True,
                                            override_idle=True)

    def _restart_user_service_as_root(self, service: str) -> bool:
        """Restart a user service from a root process.

        Root has no user session bus, so the command targets the user
        manager of `core_service_user` (or SUDO_USER) through machinectl-style
        addressing. Falls back to a system service of the same name.
        """
        user = self.config.get("core_service_user") or \
            os.environ.get("SUDO_USER")
        if user:
            cmd = ["systemctl", "--user", f"--machine={user}@.host",
                   "restart", service]
            if subprocess.run(cmd).returncode == 0:
                return True
            LOG.error(f"Could not restart user service {service} of {user}")
        else:
            LOG.error("Running as root without `core_service_user` in the "
                      "plugin config: cannot find the user that owns "
                      f"{service}")
        return subprocess.run(["systemctl", "restart", service]).returncode == 0

    def handle_mycroft_restart_request(self, message: Message):
        service = self.core_service_name
        self.bus.emit(message.forward("system.mycroft.service.restart.start", message.data))
        restarted = False
        if os.geteuid() == 0:
            restarted = self._restart_user_service_as_root(service)
        else:
            # TODO - clean up this mess
            try:
                restart_service(service, sudo=False, user=True)
                restarted = True
            except Exception:
                try:
                    restart_service(service, sudo=True, user=False)
                    restarted = True
                except Exception:
                    pass
        if not restarted:
            LOG.error(f"Failed to restart {service}")
            if message.data.get("display", True):
                self.gui.show_status_animation("Restart failed", False)
            self.bus.emit(message.forward("system.mycroft.service.restart.failed",
                                          {"service": service}))
        return restarted

    def handle_ssh_status(self, message: Message):
        """
        Check SSH service status and emit a response
        """
        enabled = check_service_active(self.ssh_service)
        self.bus.emit(message.response(data={'enabled': enabled}))

    def shutdown(self):
        self.bus.remove("system.ssh.enable", self.handle_ssh_enable_request)
        self.bus.remove("system.ssh.disable", self.handle_ssh_disable_request)
        self.bus.remove("system.ssh.enabled", self.handle_ssh_enabled)
        self.bus.remove("system.ssh.disabled", self.handle_ssh_disabled)
        self.bus.remove("system.reboot", self.handle_reboot_request)
        self.bus.remove("system.reboot.start", self.handle_rebooting)
        self.bus.remove("system.shutdown", self.handle_shutdown_request)
        self.bus.remove("system.shutdown.start", self.handle_shutting_down)
        self.bus.remove("system.factory.reset", self.handle_factory_reset_request)
        self.bus.remove("system.factory.reset.register", self.handle_reset_register)
        self.bus.remove("system.configure.language", self.handle_configure_language_request)
        self.bus.remove("system.mycroft.service.restart", self.handle_mycroft_restart_request)
        self.bus.remove("system.mycroft.service.restart.start", self.handle_mycroft_restarting)
        self.bus.remove("system.clock.synced", self.handle_clock_sync)
        super().shutdown()


class SystemEventsAdminValidator(AdminValidator, SystemEventsValidator):
    @staticmethod
    def validate(config=None):
        LOG.info("ovos-PHAL-plugin-system running as root")
        return True


class SystemEventsAdminPlugin(AdminPlugin, SystemEventsPlugin):
    validator = SystemEventsAdminValidator
