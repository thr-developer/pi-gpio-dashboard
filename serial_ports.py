# Copyright (C) 2026 thr-developer
# SPDX-License-Identifier: GPL-3.0-only
"""Modell des Pi, serielle Schnittstellen (UART, USB) und ihre Einträge in config.txt.

Welche UART es auf welchem Modell gibt, steht im Katalog (sensors.json, "uarts"). Hier wird nur
nachgesehen, was der Pi gerade hat: Eintrag in config.txt, Gerätedatei, serielle Konsole.
"""
import glob
import os
import re

DEVICE_TREE = os.environ.get("GPIO_APP_DT", "/proc/device-tree")
CONFIG = os.environ.get("GPIO_APP_CONFIG", "/boot/firmware/config.txt")
CMDLINE = os.environ.get("GPIO_APP_CMDLINE", os.path.join(os.path.dirname(CONFIG), "cmdline.txt"))
SYS = os.environ.get("GPIO_APP_SYSFS", "/sys")
DEV = os.environ.get("GPIO_APP_DEV", "/dev")

# Einträge, die die App in config.txt setzen darf (wie in der sudo-Regel).
CONFIG_ENTRY = re.compile(r"^(enable_uart=1|dtparam=uart0=on|dtoverlay=uart[2-5]|dtoverlay=uart[1-4]-pi5)$")
USB_NAME = re.compile(r"^(tty(USB|ACM)[0-9]{1,2}|usb-[A-Za-z0-9_.:-]{1,120})$")


def board_family():
    """"pi5" (BCM2712), "pi4" (BCM2711) oder "other" (Zero, Zero 2, Pi 3 und älter)."""
    try:
        with open(os.path.join(DEVICE_TREE, "compatible"), "rb") as f:
            compatible = f.read().decode("ascii", "replace").split("\0")
    except OSError:
        return "other"
    if "brcm,bcm2712" in compatible:
        return "pi5"
    if "brcm,bcm2711" in compatible:
        return "pi4"
    return "other"


def uart_spec(sensor, connection, family=None):
    """{"config": ..., "device": ...} der UART auf diesem Modell, None wenn es sie nicht gibt."""
    table = ((sensor or {}).get("uarts") or {}).get(connection)
    if not isinstance(table, dict):
        return None
    family = family or board_family()
    spec = table.get(family, table.get("other"))
    return spec if isinstance(spec, dict) and spec.get("device") else None


def _config_lines():
    try:
        with open(CONFIG, encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()
    except OSError:
        return []
    return [line.split("#", 1)[0].strip() for line in lines]


def config_has(entry):
    """Steht der Eintrag (auch von Hand, auch mit weiteren Parametern) in config.txt?"""
    key, _, value = entry.partition("=")
    for line in _config_lines():
        if line == entry:
            return True
        if key == "dtoverlay" and line.startswith(entry + ","):
            return True
        if key == "dtparam" and line.startswith("dtparam="):
            # dtparam=uart0, dtparam=uart0=on, auch in einer Liste mit Komma
            name = value.split("=")[0]
            if any(part in (name, name + "=on") for part in line[8:].split(",")):
                return True
    return False


def find_tty(spec):
    """Pfad der Gerätedatei einer UART oder None, solange sie nicht aktiv ist."""
    device = spec.get("device", "")
    if device == "serial0":
        path = os.path.join(DEV, "serial0")
        return os.path.realpath(path) if os.path.exists(path) else None
    # Gerätedatei über die Adresse des UART-Bausteins suchen, die Nummer ttyAMAx hängt von der Reihenfolge ab.
    for link in sorted(glob.glob(os.path.join(SYS, "class", "tty", "tty*", "device"))):
        try:
            target = os.path.basename(os.readlink(link))
        except OSError:
            continue
        if target.endswith(device):
            path = os.path.join(DEV, os.path.basename(os.path.dirname(link)))
            if os.path.exists(path):
                return path
    return None


def console_on(tty):
    """True, wenn cmdline.txt die serielle Konsole auf diese Schnittstelle legt."""
    try:
        with open(CMDLINE, encoding="utf-8", errors="replace") as f:
            words = f.read().split()
    except OSError:
        return False
    name = os.path.basename(os.path.realpath(tty))
    for word in words:
        if not word.startswith("console="):
            continue
        target = word[8:].split(",")[0]
        if target == name:
            return True
        if target in ("serial0", "serial1"):
            alias = os.path.join(DEV, target)
            if os.path.exists(alias) and os.path.basename(os.path.realpath(alias)) == name:
                return True
    return False


def usb_path(name):
    """Pfad eines USB-Seriell-Adapters: ttyUSB0, ttyACM0 oder ein Name aus /dev/serial/by-id."""
    if not USB_NAME.match(name or ""):
        return None
    if name.startswith("usb-"):
        return os.path.join(DEV, "serial", "by-id", name)
    return os.path.join(DEV, name)


def usb_devices():
    """Angeschlossene USB-Seriell-Adapter, dauerhafte Namen (by-id) zuerst."""
    found = []
    by_id = sorted(glob.glob(os.path.join(DEV, "serial", "by-id", "usb-*")))
    targets = {os.path.realpath(p) for p in by_id}
    found += [os.path.basename(p) for p in by_id if USB_NAME.match(os.path.basename(p))]
    for path in sorted(glob.glob(os.path.join(DEV, "ttyUSB*")) + glob.glob(os.path.join(DEV, "ttyACM*"))):
        if os.path.realpath(path) not in targets and USB_NAME.match(os.path.basename(path)):
            found.append(os.path.basename(path))
    return found
