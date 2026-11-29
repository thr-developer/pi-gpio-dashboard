#!/usr/bin/env python3
# Copyright (C) 2026 thr-developer
# SPDX-License-Identifier: GPL-3.0-only
"""Schaltet oder liest einen Ausgang: gpioout.py <GPIO> <on|off|status>

Nutzt pinctrl aus Raspberry Pi OS (Gruppe gpio genügt). Der Zustand bleibt nach dem Skript erhalten.
Die App ruft run() direkt auf ("inprocess" in sensors.json), das spart den Start von Python.
"""
import json
import os
import shutil
import subprocess
import sys

PINCTRL = os.environ.get("GPIO_APP_PINCTRL") or shutil.which("pinctrl") or "/usr/bin/pinctrl"


def pinctrl(*args):
    try:
        result = subprocess.run([PINCTRL, *map(str, args)], capture_output=True, text=True, timeout=5)
    except FileNotFoundError:
        raise RuntimeError("pinctrl fehlt (Paket raspi-utils-core)")
    if result.returncode != 0:
        raise RuntimeError(f"pinctrl: {(result.stderr or result.stdout).strip() or 'Fehler'}")
    return result.stdout.strip()


def level(gpio):
    value = pinctrl("lev", gpio)
    if value not in ("0", "1"):
        raise RuntimeError(f"pinctrl: unerwartete Antwort {value!r}")
    return value == "1"


def is_output(gpio):
    return pinctrl("get", gpio).split(":", 1)[-1].split()[:1] == ["op"]


def run(args, quick=False):
    """quick: nur schalten, ohne den Pin danach zu prüfen."""
    if len(args) < 2:
        raise ValueError("Aufruf: gpioout.py <GPIO> <on|off|status>")
    gpio = int(args[0])
    state = args[1].lower()
    if state not in ("on", "off", "status"):
        raise ValueError("state muss on, off oder status sein")

    # "status" liest nur und lässt den Pin-Modus unverändert.
    if state != "status":
        # Wert und Ausgang in einem Aufruf.
        pinctrl("set", gpio, "op", "dh" if state == "on" else "dl")
        if quick:
            return {"state": state}
    if not is_output(gpio):
        if state != "status":
            raise RuntimeError("Pin ließ sich nicht als Ausgang einstellen")
        # Solange der Pin Eingang ist, sagt der Pegel nichts über den Ausgang aus.
        return {"state": "unset"}
    return {"state": "on" if level(gpio) else "off"}


if __name__ == "__main__":
    try:
        print(json.dumps(run(sys.argv[1:])))
    except Exception as e:
        print(json.dumps({"error": str(e)}))
