# Copyright (C) 2026 thr-developer
# SPDX-License-Identifier: GPL-3.0-only
"""Katalog der Gerätetypen aus sensors.json.

Die Datei wird bei jeder Änderung neu gelesen, ein Neustart ist nicht nötig. Ist sie
gerade fehlerhaft, gilt der letzte gültige Stand weiter.
"""
import copy
import json
import os
import threading

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SENSORS_CONFIG_PATH = os.path.join(BASE_DIR, "sensors.json")

_lock = threading.Lock()
_stamp = None
_sensors = {}
_error = None


def _load():
    with open(SENSORS_CONFIG_PATH, encoding="utf-8") as f:
        data = json.load(f)
    sensors = data.get("sensors", data)
    if not isinstance(sensors, dict):
        raise ValueError("'sensors' muss ein Objekt sein")
    for sensor_id, sensor in sensors.items():
        if not isinstance(sensor, dict) or not sensor.get("script"):
            raise ValueError(f"{sensor_id}: 'script' fehlt")
    return sensors


def get_sensors():
    global _stamp, _sensors, _error
    with _lock:
        try:
            stat = os.stat(SENSORS_CONFIG_PATH)
            stamp = (stat.st_mtime_ns, stat.st_size)
            if stamp != _stamp:
                _stamp = stamp
                _sensors = _load()
                _error = None
        except (OSError, ValueError) as e:
            _error = f"sensors.json: {e}"
        return _sensors


def catalog_error():
    get_sensors()
    return _error


# Früherer Gerätetyp "Taster" (Beispiel aus der README, deutsch "taster", englisch "button"):
# Fehlt er in sensors.json, gilt er als GPIO In im Modus Taster mit Pull-up, aktiv bei LOW.
# Die Geräte behalten ihre sensorId, damit Verlauf und Home-Assistant-Kennungen bleiben.
LEGACY_INPUTS = {"taster": "pressed", "button": "pressed"}
LEGACY_DEFAULTS = {"mode": "taster", "pull": "up", "invert": "1"}


def _legacy_input(base, sensor_id):
    sensor = copy.deepcopy(base)
    sensor.update(sensorId=sensor_id, legacyField=LEGACY_INPUTS[sensor_id])
    for name, value in LEGACY_DEFAULTS.items():
        if name in sensor.get("attributes", {}):
            sensor["attributes"][name]["default"] = value
    return sensor


def get_sensor(sensor_id):
    sensors = get_sensors()
    if sensor_id in sensors:
        return sensors[sensor_id]
    if sensor_id in LEGACY_INPUTS and "gpioin" in sensors:
        return _legacy_input(sensors["gpioin"], sensor_id)
    return None
