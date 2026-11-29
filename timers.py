# Copyright (C) 2026 thr-developer
# SPDX-License-Identifier: GPL-3.0-only
"""Schaltet Ausgänge und schaltet sie nach einer Dauer wieder aus. Der Timer läuft im Server und ist abbrechbar.

Laufende Timer stehen in .timer, damit ein Neustart nur der App keinen Ausgang eingeschaltet lässt.
"""
import json
import os
import threading
import time

import runner
from config_manager import STATE_DIR

STATE_FILE = os.path.join(STATE_DIR, ".timer")    # nicht in Git
RETRY = 5                   # Sekunden bis zum nächsten Versuch, wenn das Ausschalten scheitert

_guard = threading.RLock()
_running = {}               # Geräte-ID -> Timer


class _Timer:
    def __init__(self, key, sensor_id, sensor, values, deadline):
        self.key, self.sensor_id, self.sensor = key, sensor_id, sensor
        self.values = values                    # so wird ausgeschaltet
        self.deadline = deadline                # time.monotonic(): auf Linux gleich bis zum nächsten Hochfahren
        self.stopped = threading.Event()


def parts(sensor):
    """(Name, Beschreibung) von Schalter und Timer, je None wenn es ihn nicht gibt."""
    found = {}
    for name, attr in runner.attributes(sensor).items():
        if not runner.is_static(attr) and attr.get("widget") in ("switch", "timer"):
            found.setdefault(attr["widget"], (name, attr))
    return found.get("switch"), found.get("timer")


def check_ms(attr, value):
    """Dauer in Millisekunden. Leer oder 0 heißt dauerhaft (None)."""
    label = attr.get("label", "ms")
    if value is None or value == "":
        return None
    try:
        ms = int(value)
    except (TypeError, ValueError, OverflowError):
        raise runner.ApiError(f"{label} ist keine Zahl")
    if isinstance(value, bool) or isinstance(value, float) and value != ms:
        raise runner.ApiError(f"{label} ist keine Zahl")
    if ms == 0:
        return None
    if not attr.get("min", 1) <= ms <= attr.get("max", ms):
        raise runner.ApiError(f"{label} liegt außerhalb des erlaubten Bereichs")
    return ms


def execute(sensor_id, sensor, values, key):
    """Wie runner.execute, dazu Dauer und Abbruch für Typen mit Schalter und Timer."""
    switch, timer = parts(sensor)
    if not switch or not timer:
        return runner.execute(sensor_id, sensor, values, key)
    (name, attr), (ms_name, ms_attr) = switch, timer
    ms = check_ms(ms_attr, values.get(ms_name))
    values = {k: v for k, v in values.items() if k != ms_name}
    state = values.get(name)
    with runner.lock_for(key):
        start = time.monotonic()
        if state == attr["on"] and ms:
            # Geprüft wird beim Ausschalten, sonst würden kurze Zeiten länger.
            result = runner.execute(sensor_id, sensor, values, key, quick=True)
            _arm(_Timer(key, sensor_id, sensor, dict(values, **{name: attr["off"]}), start + ms / 1000))
        else:
            result = runner.execute(sensor_id, sensor, values, key)
            if state in (attr["on"], attr["off"]):
                _cancel(key)
        return result


def remaining_ms(key):
    """Restzeit in Millisekunden oder None, wenn kein Timer läuft."""
    with _guard:
        timer = _running.get(key)
    return None if timer is None else max(0, round((timer.deadline - time.monotonic()) * 1000))


def _arm(timer):
    with _guard:
        old = _running.get(timer.key)
        _running[timer.key] = timer
        if old:
            old.stopped.set()
        threading.Thread(target=_wait, args=(timer,), daemon=True).start()
        _save()


def _cancel(key):
    with _guard:
        timer = _running.pop(key, None)
        if timer:
            timer.stopped.set()
            _save()


def _wait(timer):
    if timer.stopped.wait(max(0, timer.deadline - time.monotonic())):
        return
    while not _finish(timer):
        if timer.stopped.wait(RETRY):
            return


def _finish(timer):
    """Schaltet aus. False: gescheitert, noch einmal versuchen."""
    with runner.lock_for(timer.key):
        with _guard:
            if _running.get(timer.key) is not timer:
                return True
        try:
            runner.execute(timer.sensor_id, timer.sensor, timer.values, timer.key)
        except Exception as e:
            print(f"[Timer] {timer.key}: {getattr(e, 'message', repr(e))}", flush=True)
            return False
        _cancel(timer.key)
        return True


def settle(current):
    """Nach Änderungen an der Konfiguration. current: Geräte-ID -> Einstellungen.

    Ist ein Gerät weg oder auf einem anderen Pin, wird sein bisheriger Ausgang sofort ausgeschaltet.
    """
    with _guard:
        timers = list(_running.values())
    for timer in timers:
        if not _matches(timer.sensor, timer.values, current.get(timer.key)):
            _finish(timer)      # scheitert es, versucht es der Timer am Ende noch einmal


def _pins(sensor, values):
    return {n: str(values[n]) for n, a in runner.attributes(sensor).items() if runner.is_pin(n, a) and n in values}


def _matches(sensor, values, settings):
    return settings is not None and _pins(sensor, values) == _pins(sensor, settings)


# ---------------------------------------------------------------- Neustart der App

def _boot_id():
    try:
        with open("/proc/sys/kernel/random/boot_id", encoding="ascii") as f:
            return f.read().strip()
    except OSError:
        return ""


def _save():
    data = {"boot": _boot_id(), "timers": [
        {"id": t.key, "sensorId": t.sensor_id, "values": t.values, "deadline": t.deadline} for t in _running.values()]}
    try:
        with open(STATE_FILE + ".tmp", "w", encoding="utf-8") as f:
            json.dump(data, f)
        os.replace(STATE_FILE + ".tmp", STATE_FILE)
    except OSError as e:
        print(f"[Timer] {e}", flush=True)


def restore(get_sensor, current):
    """Setzt Timer nach einem Neustart nur der App fort. Nach dem Hochfahren gelten die Startwerte."""
    try:
        with open(STATE_FILE, encoding="utf-8") as f:
            data = json.load(f)
        if not data["boot"] or data["boot"] != _boot_id():
            return
        for item in data["timers"]:
            sensor = get_sensor(item["sensorId"])
            if sensor and _matches(sensor, item["values"], current.get(item["id"])):
                _arm(_Timer(item["id"], item["sensorId"], sensor, item["values"], float(item["deadline"])))
    except FileNotFoundError:
        return
    except Exception as e:      # Die App soll in jedem Fall starten.
        print(f"[Timer] {e!r}", flush=True)
