#!/usr/bin/env python3
# Copyright (C) 2026 thr-developer
# SPDX-License-Identifier: GPL-3.0-only
"""Liest einen DS18B20 einmal. Optionales Argument: Adresse, z. B. 28-0123456789ab."""
import glob
import json
import os
import sys
import time

BASE_DIR = "/sys/bus/w1/devices"


def read():
    address = sys.argv[1] if len(sys.argv) > 1 else ""
    folders = sorted(glob.glob(os.path.join(BASE_DIR, "28-*")))
    if address:
        folders = [f for f in folders if os.path.basename(f) == address]
    if not folders:
        raise RuntimeError("Kein DS18B20 gefunden. Verkabelung und 1-Wire-Konfiguration prüfen.")

    for _ in range(5):
        with open(os.path.join(folders[0], "w1_slave")) as f:
            lines = f.read().splitlines()
        if len(lines) >= 2 and lines[0].strip().endswith("YES") and "t=" in lines[1]:
            return float(lines[1].split("t=")[1]) / 1000.0
        time.sleep(0.2)
    raise RuntimeError("Messung fehlgeschlagen")


try:
    print(json.dumps({"temperature": round(read(), 2)}))
except Exception as e:
    print(json.dumps({"error": str(e)}))
