# Copyright (C) 2026 thr-developer
# SPDX-License-Identifier: GPL-3.0-only
"""Gemeinsame Vorbereitung der Tests: ohne Raspberry Pi, ohne Systemdateien.

- Alle Pfade der App zeigen in temporäre Ordner, bevor ein Modul der App geladen wird.
- subprocess.run ist ersetzt: pinctrl wird nachgebildet, sudo-Hilfsskripte werden nur aufgezeichnet.
- Ein Audit-Hook verbietet Zugriffe auf /boot, /proc, /sys, Gerätedateien und echte Programmaufrufe.
  Jeder Versuch lässt den Test scheitern.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_SESSION = tempfile.mkdtemp(prefix="pgd-tests-")
for _name in ("state", "boot", "device-tree", "sys", "dev", "iio"):
    os.makedirs(os.path.join(_SESSION, _name), exist_ok=True)

# Vor dem ersten Import der App: Die Module lesen diese Werte beim Laden.
os.environ.update({
    "GPIO_APP_STATE": os.path.join(_SESSION, "state"),
    "GPIO_APP_DB": os.path.join(_SESSION, "state", "messwerte.db"),
    "GPIO_APP_SETUP_CODE": os.path.join(_SESSION, "state", "setup-code"),
    "GPIO_APP_CONFIG": os.path.join(_SESSION, "boot", "config.txt"),
    "GPIO_APP_CMDLINE": os.path.join(_SESSION, "boot", "cmdline.txt"),
    "GPIO_APP_DT": os.path.join(_SESSION, "device-tree"),
    "GPIO_APP_SYSFS": os.path.join(_SESSION, "sys"),
    "GPIO_APP_DEV": os.path.join(_SESSION, "dev"),
    "GPIO_APP_IIO": os.path.join(_SESSION, "iio"),
    "GPIO_APP_OVERLAY_HELPER": "/usr/local/sbin/pi-gpio-dashboard-dht-overlay",
    "GPIO_APP_PORT_HELPER": "/usr/local/sbin/pi-gpio-dashboard-port",
    "GPIO_APP_REBOOT": "/usr/bin/systemctl reboot",
    "GPIO_APP_PINCTRL": "pinctrl",
})
os.environ.pop("GPIO_APP_NO_SUDO", None)
os.environ.pop("GPIO_APP_ALLOWED_HOSTS", None)


# ---------------------------------------------------------------- Schutz vor echten Systemzugriffen

FORBIDDEN_PREFIXES = ("/boot", "/proc/device-tree", "/proc/sys", "/proc/uptime", "/proc/cpuinfo", "/sys/",
                      "/dev/gpiochip", "/dev/tty", "/dev/serial", "/var/lib", "/etc/default", "/etc/sudoers",
                      "/usr/local/sbin")
_guard = {"active": False, "violations": []}


def _forbidden(path):
    if isinstance(path, bytes):
        path = path.decode(errors="replace")
    if not isinstance(path, str):
        return False
    path = os.path.abspath(path)
    return path == "/dev" or path.startswith(FORBIDDEN_PREFIXES)


def _audit(event, args):
    if not _guard["active"]:
        return
    if event in ("open", "os.listdir", "os.scandir") and args and _forbidden(args[0]):
        _guard["violations"].append(f"{event} {args[0]}")
        raise PermissionError(f"Test greift auf Systemdatei zu: {args[0]}")
    if event in ("subprocess.Popen", "os.system", "os.exec", "os.posix_spawn"):
        _guard["violations"].append(f"{event} {args[:2]}")
        raise RuntimeError(f"Test startet ein echtes Programm: {args[:2]}")


sys.addaudithook(_audit)


@pytest.fixture(autouse=True)
def no_system_access():
    """Jeder Test: kein Zugriff auf echte Systemdateien, kein echter Programmaufruf."""
    _guard["violations"].clear()
    _guard["active"] = True
    yield _guard
    _guard["active"] = False
    found = list(_guard["violations"])
    _guard["violations"].clear()
    assert not found, f"Zugriff auf das echte System: {found}"


# ---------------------------------------------------------------- Nachgebildetes System

class FakeSystem:
    """Ersetzt subprocess.run. pinctrl merkt sich Modus und Pegel je GPIO, alles andere gelingt.

    calls: alle Aufrufe als Listen von Texten. handlers: eigene Antworten, die erste, die nicht None liefert, gilt.
    scripts: Ausgabe (dict) je Skriptname, z. B. {"dht22.py": {"temperature": 21.5}}.
    """

    def __init__(self):
        self.calls = []
        self.handlers = []
        self.scripts = {}
        self.modes = {}         # GPIO -> "ip" oder "op"
        self.levels = {}        # GPIO -> 0 oder 1

    @staticmethod
    def result(cmd, stdout="", returncode=0, stderr=""):
        return subprocess.CompletedProcess(cmd, returncode, stdout, stderr)

    def run(self, cmd, *args, **kwargs):
        cmd = [str(c) for c in cmd]
        self.calls.append(cmd)
        for handler in self.handlers:
            answer = handler(cmd)
            if answer is not None:
                return answer
        plain = cmd[2:] if cmd[:2] == ["sudo", "-n"] else cmd
        if os.path.basename(plain[0]) == "pinctrl":
            return self._pinctrl(cmd, plain[1:])
        if len(plain) > 1 and plain[1].endswith(".py"):
            output = self.scripts.get(os.path.basename(plain[1]), {"error": "kein Testwert"})
            return self.result(cmd, json.dumps(output))
        return self.result(cmd)

    def _pinctrl(self, cmd, args):
        action, gpio = args[0], int(args[1])
        if action == "set":
            self.modes[gpio] = args[2]
            if len(args) > 3:
                self.levels[gpio] = 1 if args[3] == "dh" else 0
            return self.result(cmd)
        if action == "get":
            mode = self.modes.get(gpio, "ip")
            level = "hi" if self.levels.get(gpio) else "lo"
            return self.result(cmd, f"{gpio}: {mode} -- | {level} // GPIO{gpio}\n")
        if action == "lev":
            return self.result(cmd, f"{self.levels.get(gpio, 0)}\n")
        return self.result(cmd, returncode=1, stderr="unbekannt")

    def commands(self, program):
        """Aufrufe eines Programms (ohne sudo -n davor)."""
        found = []
        for cmd in self.calls:
            plain = cmd[2:] if cmd[:2] == ["sudo", "-n"] else cmd
            if os.path.basename(plain[0]) == program:
                found.append(plain)
        return found


import app as app_module        # noqa: E402  erst nach den Umgebungsvariablen
import auth                     # noqa: E402
import config_manager           # noqa: E402
import db                       # noqa: E402
import devices                  # noqa: E402
import gpio_pins                # noqa: E402
import mqtt_bridge              # noqa: E402
import overlays                 # noqa: E402
import poller                   # noqa: E402
import runner                   # noqa: E402
import sensors                  # noqa: E402
import serial_ports             # noqa: E402
import settings                 # noqa: E402
import startup                  # noqa: E402
import timers                   # noqa: E402


@pytest.fixture(autouse=True)
def system(monkeypatch):
    fake = FakeSystem()
    monkeypatch.setattr(subprocess, "run", fake.run)
    return fake


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    """Jeder Test bekommt eigene Dateien in tmp_path und einen leeren Zustand im Speicher."""
    state = tmp_path / "state"
    boot = tmp_path / "boot"
    tree = tmp_path / "device-tree"
    for folder in (state, boot, tree, tmp_path / "sys", tmp_path / "dev"):
        folder.mkdir()
    paths = {
        (config_manager, "CONFIG_FILE"): state / "configuration.json",
        (auth, "AUTH_FILE"): state / "auth.json",
        (auth, "SETUP_FILE"): state / "setup-code",
        (db, "DB_FILE"): state / "messwerte.db",
        (overlays, "CONFIG"): boot / "config.txt",
        (serial_ports, "CONFIG"): boot / "config.txt",
        (serial_ports, "CMDLINE"): boot / "cmdline.txt",
        (serial_ports, "DEVICE_TREE"): tree,
        (serial_ports, "SYS"): tmp_path / "sys",
        (serial_ports, "DEV"): tmp_path / "dev",
        (gpio_pins, "DEVICE_TREE"): tree,
        (timers, "STATE_FILE"): state / ".timer",
        (settings, "SETTINGS_FILE"): state / "settings.json",
        (mqtt_bridge, "PUBLISHED_FILE"): state / "mqtt-discovery.json",
        (startup, "MARKER"): state / ".startwerte",
    }
    for (module, name), path in paths.items():
        monkeypatch.setattr(module, name, str(path))

    # Hostnamen ohne DNS und ohne `hostname -I`
    monkeypatch.setattr(auth, "_hosts", {"time": time.time() + 10 ** 9,
                                         "names": {"localhost", "127.0.0.1", "::1", "pi", "pi.local"}})
    monkeypatch.delenv("GPIO_APP_ALLOWED_HOSTS", raising=False)
    # Diese Stellen lesen feste Pfade unter /proc
    monkeypatch.setattr(timers, "_boot_id", lambda: "test-boot")
    monkeypatch.setattr(devices, "board_name", lambda: "Raspberry Pi 4 Model B")
    monkeypatch.setattr(gpio_pins, "board_name", lambda: "Raspberry Pi 4 Model B")
    monkeypatch.setattr(poller, "_last_cleanup", None)

    auth._fails.clear()
    auth._cache.update(stamp=None, data={})
    with runner._values_lock:
        runner._values.clear()
    with runner._diagnoses_lock:
        runner._diagnoses.clear()
    yield tmp_path
    with timers._guard:
        running = list(timers._running)
    for key in running:
        timers._cancel(key)


@pytest.fixture
def tree(isolated):
    """Ordner, der /proc/device-tree nachbildet."""
    return isolated / "device-tree"


@pytest.fixture
def board(tree):
    """Modell des Pi festlegen: board("pi4"), board("pi5"), board("other")."""
    chips = {"pi4": "brcm,bcm2711", "pi5": "brcm,bcm2712", "other": "brcm,bcm2835"}

    def choose(family):
        (tree / "compatible").write_bytes(f"raspberrypi,model\0{chips[family]}\0".encode())
    return choose


@pytest.fixture
def client():
    return app_module.app.test_client()


@pytest.fixture
def add_device(client):
    """Gerät über die API anlegen, wie das Dashboard es tut."""
    def add(sensor_id, values=None, label=None, **kwargs):
        body = {"sensorId": sensor_id, "values": values or {}}
        if label:
            body["label"] = label
        return client.post("/api/devices", json=body, **kwargs)
    return add


@pytest.fixture
def database(isolated):
    db.init_db()
    return db


@pytest.fixture
def catalog(tmp_path):
    """Eigenes sensors.json für einen Test: catalog(lambda types: ...) ändert eine Kopie des echten."""
    path = tmp_path / "sensors.json"
    original = sensors.SENSORS_CONFIG_PATH

    def write(change=None):
        with open(original, encoding="utf-8") as f:
            data = json.load(f)
        if change:
            change(data["sensors"])
        path.write_text(json.dumps(data), encoding="utf-8")
        sensors.SENSORS_CONFIG_PATH = str(path)
        with sensors._lock:
            sensors._stamp = None
        return data["sensors"]
    yield write
    sensors.SENSORS_CONFIG_PATH = original
    with sensors._lock:
        sensors._stamp = None       # beim nächsten Zugriff wieder das echte sensors.json


def pytest_sessionfinish(session, exitstatus):
    shutil.rmtree(_SESSION, ignore_errors=True)

