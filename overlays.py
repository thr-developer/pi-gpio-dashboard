# Copyright (C) 2026 thr-developer
# SPDX-License-Identifier: GPL-3.0-only
"""Pins, die ein Overlay in config.txt brauchen ("overlay" im Katalog), und der Neustart dafür."""
import os
import re
import subprocess

from gpio_pins import PIN_TO_GPIO, overlay_pins
from runner import ApiError, attributes, effective_values

CONFIG = os.environ.get("GPIO_APP_CONFIG", "/boot/firmware/config.txt")
HELPER = os.environ.get("GPIO_APP_OVERLAY_HELPER", "/usr/local/sbin/gpio-app-dht-overlay")
SUDO = [] if os.environ.get("GPIO_APP_NO_SUDO") else ["sudo", "-n"]
REBOOT = os.environ.get("GPIO_APP_REBOOT", "/usr/bin/systemctl reboot").split()


def _run(command, problem):
    try:
        result = subprocess.run(SUDO + command, capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        raise ApiError(problem, 500)
    if result.returncode != 0:
        print(f"[Overlay] {(result.stderr or result.stdout).strip()}", flush=True)
        raise ApiError(problem, 500)


def overlay_pins_of(sensor, values):
    """[(Overlay, Pin)] der Werte, deren Feld ein Overlay braucht."""
    known = attributes(sensor or {})
    return [(known[n]["overlay"], int(v)) for n, v in values.items() if known.get(n, {}).get("overlay")]


def configured_gpios(name):
    """GPIOs, für die config.txt das Overlay einträgt (auch von Hand)."""
    try:
        with open(CONFIG, encoding="utf-8", errors="replace") as f:
            return {int(n) for n in re.findall(rf"(?m)^dtoverlay={re.escape(name)},gpiopin=(\d+)\s*$", f.read())}
    except OSError:
        return set()


def ensure(name, pin):
    if PIN_TO_GPIO[pin] not in configured_gpios(name):
        _run([HELPER, "add", str(PIN_TO_GPIO[pin])], "Der Pin ließ sich nicht in config.txt eintragen")


def release(name, pin):
    if PIN_TO_GPIO[pin] in configured_gpios(name):
        _run([HELPER, "remove", str(PIN_TO_GPIO[pin])], "Der Pin ließ sich nicht aus config.txt entfernen")


def needs_reboot(name, pin):
    return PIN_TO_GPIO[pin] in configured_gpios(name) and pin not in overlay_pins(name)


def reboot():
    _run(REBOOT, "Der Neustart ließ sich nicht auslösen")


# ---------------------------------------------------------------- UART-Einträge (MH-Z19C)
# Was eine UART auf welchem Modell braucht, steht im Katalog ("uarts"). Eingetragen wird über
# dasselbe Hilfsskript, es ändert nur eigene Blöcke.

def serial_entry(sensor, values):
    """(Eintrag in config.txt, UART-Beschreibung) für ein Gerät an einer UART, sonst None."""
    import serial_ports
    if not (sensor or {}).get("uarts"):
        return None
    current = effective_values(sensor, values)
    spec = serial_ports.uart_spec(sensor, current.get("connection"))
    if not spec or not spec.get("config"):
        return None
    if not serial_ports.CONFIG_ENTRY.match(spec["config"]):
        raise ApiError("Unbekannter Eintrag für config.txt im Katalog", 500)
    return spec["config"], spec


def ensure_serial(sensor, values):
    import serial_ports
    found = serial_entry(sensor, values)
    if found and not serial_ports.config_has(found[0]):
        _run([HELPER, "config-add", found[0]], "Die UART ließ sich nicht in config.txt eintragen")


def release_serial(entry):
    """Entfernt nur den eigenen Block, ein von Hand oder von install.sh gesetzter Eintrag bleibt."""
    _run([HELPER, "config-remove", entry], "Die UART ließ sich nicht aus config.txt entfernen")


def serial_needs_reboot(sensor, values):
    import serial_ports
    found = serial_entry(sensor, values)
    return bool(found) and serial_ports.config_has(found[0]) and serial_ports.find_tty(found[1]) is None
