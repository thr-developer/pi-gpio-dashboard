# Copyright (C) 2026 thr-developer
# SPDX-License-Identifier: GPL-3.0-only
import json
import os
import threading

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATE_DIR = os.environ.get("GPIO_APP_STATE", BASE_DIR)     # Geräteliste und Merkdateien
CONFIG_FILE = os.path.join(STATE_DIR, "configuration.json")

# Für Lesen-Ändern-Schreiben: config_lock halten, solange die Änderung läuft.
config_lock = threading.RLock()


def save_config(data):
    # Erst vollständig schreiben, dann ersetzen: kein halbes JSON bei Stromausfall.
    tmp = CONFIG_FILE + ".tmp"
    with config_lock:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, CONFIG_FILE)


def load_config(strict=False):
    """strict=True meldet eine beschädigte Datei als Fehler statt als leere Konfiguration."""
    if not os.path.exists(CONFIG_FILE):
        return {"tasks": []}
    try:
        with open(CONFIG_FILE, encoding="utf-8") as f:
            return json.load(f)
    except (ValueError, OSError):
        if strict:
            raise
        return {"tasks": []}
