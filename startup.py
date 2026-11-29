# Copyright (C) 2026 thr-developer
# SPDX-License-Identifier: GPL-3.0-only
"""Setzt die Ausgänge einmal nach dem Hochfahren des Pi auf ihren Startwert.

Welcher Typ einen Startwert hat, steht in sensors.json ("startup"). Ein Neustart nur der App
(Update, Absturz) lässt die Ausgänge, wie sie sind.
"""
import os
import time

from config_manager import STATE_DIR, load_config
from devices import run_task, task_id, task_values, tasks_of
from runner import ApiError, attributes, check_value
from sensors import get_sensor

MARKER = os.path.join(STATE_DIR, ".startwerte")    # Kennung des letzten Hochfahrens, nicht in Git
MAX_UPTIME = 900            # Sekunden: später gilt ein Start der App nicht mehr als Hochfahren
ATTEMPTS = 5                # Wiederholung bei Fehlern
PAUSE = 2


def _read(path):
    try:
        with open(path, encoding="ascii") as f:
            return f.read().strip()
    except (OSError, UnicodeDecodeError):
        return ""


def _set_start_value(task, sensor):
    rule = sensor["startup"]
    attr = attributes(sensor)[rule["attribute"]]
    value = check_value(rule["attribute"], attr, task_values(task).get(rule["attribute"]))
    run_task(task, {rule["control"]: rule["values"][value]})
    return value


def set_start_values():
    """Alle Ausgänge einzeln setzen. Ein Fehler hält die anderen nicht auf."""
    open_tasks = [(t, s) for t in tasks_of(load_config())
                  for s in [get_sensor(t.get("sensorId"))] if s and s.get("startup")]
    for attempt in range(ATTEMPTS):
        if attempt:
            time.sleep(PAUSE)
        failed = []
        for task, sensor in open_tasks:
            try:
                value = _set_start_value(task, sensor)
                print(f"[Startwert] {task_id(task)}: {value}", flush=True)
            except Exception as e:
                message = e.message if isinstance(e, ApiError) else repr(e)
                print(f"[Startwert] {task_id(task)}: {message}", flush=True)
                failed.append((task, sensor))
        open_tasks = failed
        if not open_tasks:
            return


def read_states():
    """Nach einem Neustart nur der App: Zustand der Ausgänge lesen, nichts schalten."""
    for task in tasks_of(load_config()):
        sensor = get_sensor(task.get("sensorId")) or {}
        rule = sensor.get("startup") or {}
        if not rule.get("read"):
            continue
        try:
            run_task(task, {rule["control"]: rule["read"]})
        except Exception as e:
            print(f"[Startwert] {task_id(task)}: {e.message if isinstance(e, ApiError) else repr(e)}", flush=True)


def run_once_per_boot():
    try:
        boot_id = _read("/proc/sys/kernel/random/boot_id")
        uptime = float(_read("/proc/uptime").split()[0])
        if boot_id == _read(MARKER) or uptime > MAX_UPTIME:
            read_states()
            return
        set_start_values()
        with open(MARKER, "w", encoding="ascii") as f:
            f.write(boot_id)
    except Exception as e:      # Die App soll in jedem Fall starten.
        print(f"[Startwert] {e!r}", flush=True)
