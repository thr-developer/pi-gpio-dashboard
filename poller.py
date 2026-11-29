# Copyright (C) 2026 thr-developer
# SPDX-License-Identifier: GPL-3.0-only
"""Misst alle eingerichteten Sensoren regelmäßig und speichert die Werte in SQLite."""
import threading
import time

from config_manager import load_config
from db import condense_history, delete_history_older_than, register_sensor, save_history_entry, tidy
from devices import history_ids, run_task, task_id, tasks_of
from runner import ApiError
from sensors import get_sensor

INTERVAL = 60               # Sekunden
CLEANUP_INTERVAL = 3600
RETENTION_DAYS = 730
CONDENSE_AFTER_DAYS = 30     # ältere Werte nur noch als Mittelwert
CONDENSE_MINUTES = 10
CONDENSE_MAX_SECONDS = 20    # je Durchlauf, damit die Messung nicht lange wartet

_last_cleanup = None


def poll_once():
    for task in tasks_of(load_config()):
        sensor = get_sensor(task.get("sensorId"))
        # Nur Sensoren: Ausgänge dürfen nie automatisch geschaltet werden.
        if not sensor or sensor.get("type") != "sensor":
            continue
        try:
            data, _ = run_task(task)
            sensor_hash, pin1, pin2 = history_ids(task)
            register_sensor(sensor_hash, task["sensorId"], pin1, pin2)
            save_history_entry(sensor_hash, int(time.time() * 1000), data)
        except ApiError as e:
            print(f"[Scheduler] {task_id(task)}: {e.message}", flush=True)
        except Exception as e:
            print(f"[Scheduler] {task_id(task)}: {e}", flush=True)


def cleanup():
    global _last_cleanup
    now = time.time()
    if _last_cleanup is not None and now - _last_cleanup < CLEANUP_INTERVAL:
        return
    _last_cleanup = now
    try:
        deleted = delete_history_older_than(int((now - RETENTION_DAYS * 86400) * 1000))
        print(f"[Scheduler] {deleted} Einträge älter als {RETENTION_DAYS} Tage gelöscht", flush=True)
        before, after = condense_history(int((now - CONDENSE_AFTER_DAYS * 86400) * 1000),
                                         CONDENSE_MINUTES * 60000, CONDENSE_MAX_SECONDS)
        if before:
            print(f"[Scheduler] {before} alte Werte zu {after} verdichtet", flush=True)
        tidy()
    except Exception as e:
        print(f"[Scheduler] Fehler beim Aufräumen: {e}", flush=True)


def _loop():
    while True:
        try:
            poll_once()
            cleanup()
        except Exception as e:
            print(f"[Scheduler] {e}", flush=True)
        time.sleep(INTERVAL)


def start():
    threading.Thread(target=_loop, daemon=True).start()
    print(f"[Scheduler] gestartet (alle {INTERVAL} s)", flush=True)
