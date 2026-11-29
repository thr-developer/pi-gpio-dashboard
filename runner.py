# Copyright (C) 2026 thr-developer
# SPDX-License-Identifier: GPL-3.0-only
"""Führt die Skripte der Gerätetypen aus und merkt sich die letzten Ergebnisse."""
import importlib.util
import json
import os
import re
import subprocess
import sys
import threading
import time

from app_warning import evaluate_warning
from gpio_pins import PIN_TO_GPIO, RESERVED_PINS, allowed_pins

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_TIMEOUT = 15
TEXT_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}$")

_locks_guard = threading.Lock()
_locks = {}
_modules = {}                       # Pfad -> (Änderungszeit, Modul)
_sensor_lock = threading.Lock()     # Messungen nacheinander, Ausgänge warten nicht darauf
_values_lock = threading.Lock()
_values = {}


class ApiError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.message = message
        self.status = status


def attributes(sensor):
    return sensor.get("attributes") or {}


def is_pin(name, attr):
    return bool(attr.get("gpio", name in ("pin", "pin2")))


def is_static(attr):
    """static=True: beim Einrichten festgelegt. static=False: Bedienelement."""
    return attr.get("static", True)


def board_values(attr):
    """Auswahlwerte, die es auf diesem Modell gibt ("boards": {Wert: [Modelle]} im Katalog)."""
    boards = attr.get("boards") or {}
    if not boards:
        return list(attr.get("values", []))
    from serial_ports import board_family
    family = board_family()
    return [v for v in attr.get("values", []) if v not in boards or family in boards[v]]


def is_active(attr, values):
    """False, wenn das Feld laut "when" bei den übrigen Werten nicht gilt, z. B. der TX-Pin bei PWM."""
    for other, wanted in (attr.get("when") or {}).items():
        if str(values.get(other)) not in [str(w) for w in wanted]:
            return False
    return True


def effective_values(sensor, values):
    """Werte mit den Vorgaben der Auswahlfelder, für "when" und "pinsBy"."""
    result = {}
    for name, attr in attributes(sensor).items():
        value = values.get(name)
        if value in (None, "") and attr.get("type") == "array":
            value = attr.get("default")
        if value not in (None, ""):
            result[name] = value
    return result


def check_value(name, attr, value, values=None):
    """Prüft einen Wert gegen die Beschreibung aus sensors.json. None heißt: nicht angegeben.

    values: die übrigen Werte des Geräts, für Pins, die vom Anschluss abhängen ("pinsBy").
    """
    label = attr.get("label", name)
    if value is None or value == "":
        value = attr.get("default")
    if value is None or value == "":
        if attr.get("optional"):
            return None
        raise ApiError(f"{label} fehlt")

    if attr.get("type") == "array":
        if value not in attr.get("values", []):
            raise ApiError(f"{label}: ungültige Auswahl")
        if value not in board_values(attr):
            raise ApiError(f"{label}: auf diesem Modell nicht möglich")
        return value
    if attr.get("type") in ("integer", "float"):
        try:
            value = int(value) if attr["type"] == "integer" else float(value)
        except (TypeError, ValueError):
            raise ApiError(f"{label} ist keine Zahl")
        if value != value or value in (float("inf"), float("-inf")):
            raise ApiError(f"{label} ist keine Zahl")
        if is_pin(name, attr):
            if value not in PIN_TO_GPIO or value in RESERVED_PINS:
                raise ApiError(f"Pin {value} ist kein nutzbarer GPIO-Pin")
            allowed = allowed_pins(attr, values)
            if allowed is not None and value not in allowed:
                raise ApiError(f"{label}: Pin {value} ist nicht zulässig")
        if "min" in attr and value < attr["min"] or "max" in attr and value > attr["max"]:
            raise ApiError(f"{label} liegt außerhalb des erlaubten Bereichs")
        return value
    if not isinstance(value, str) or not TEXT_PATTERN.match(value):
        raise ApiError(f"{label}: nur Buchstaben, Ziffern und _ . : - erlaubt")
    return value


def lock_for(key):
    with _locks_guard:
        return _locks.setdefault(key, threading.RLock())


def remember(key, data=None, warning=None, error=None):
    with _values_lock:
        if error is None:
            _values[key] = {"data": data, "warning": warning, "error": None,
                            "ts": int(time.time() * 1000)}
        else:
            _values[key] = dict(_values.get(key, {}), error=error)  # alter Messwert bleibt


def last_value(key):
    with _values_lock:
        return _values.get(key)


def forget(key):
    with _values_lock:
        _values.pop(key, None)
    with _diagnoses_lock:
        _diagnoses.pop(key, None)


def script_args(sensor, values):
    """Argumente in der Reihenfolge der Attribute in sensors.json, Pins als BCM-Nummer.
    Felder, die laut "when" nicht gelten, kommen als leere Zeichenkette."""
    args = []
    current = effective_values(sensor, values)
    for name, attr in attributes(sensor).items():
        if attr.get("argument") is False:    # nur Einstellung, nicht für das Skript
            continue
        if not is_active(attr, current):
            args.append("")
            continue
        value = check_value(name, attr, values.get(name), current)
        if value is None:
            args.append("")
        else:
            args.append(str(PIN_TO_GPIO[value] if is_pin(name, attr) else value))
    return args


def script_path(sensor):
    script = os.path.normpath(os.path.join(BASE_DIR, sensor["script"]))
    if not script.startswith(BASE_DIR + os.sep):
        raise ApiError("Skript liegt außerhalb des Projekts", 500)
    return script


_diagnoses_lock = threading.Lock()
_diagnoses = {}


def diagnose(sensor_id, sensor, values, key):
    """Selbsttest eines Sensors: alle Prüfschritte, auch wenn einer scheitert. Wird gemerkt."""
    if not sensor.get("diagnose"):
        raise ApiError("Für diesen Gerätetyp gibt es keinen Selbsttest", 404)
    cmd = [sys.executable or "python3", script_path(sensor), "--diagnose"] + script_args(sensor, values)
    with _sensor_lock:
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=sensor.get("timeout", DEFAULT_TIMEOUT))
            output = json.loads(result.stdout.strip() or "null")
        except subprocess.TimeoutExpired:
            output = {"error": "Selbsttest hat nicht rechtzeitig geantwortet"}
        except (OSError, ValueError) as e:
            print(f"[Selbsttest] {e!r}", flush=True)
            output = {"error": "Selbsttest nicht ausführbar, Einzelheiten im Protokoll des Dienstes"}
    if not isinstance(output, dict):
        output = {"error": "Selbsttest hat kein JSON-Objekt geliefert"}
    checks = [c for c in output.pop("checks", []) if isinstance(c, dict)]
    error = output.pop("error", None)
    answer = {"ok": error is None, "message": error or "Selbsttest bestanden", "checks": checks,
              "data": output if error is None else None, "ts": int(time.time() * 1000)}
    if error is None:
        remember(key, data=output, warning=evaluate_warning(sensor_id, output))
    else:
        remember(key, error=error)
    with _diagnoses_lock:
        _diagnoses[key] = answer
    return answer


def last_diagnosis(key):
    with _diagnoses_lock:
        return _diagnoses.get(key)


def execute(sensor_id, sensor, values, key, quick=False):
    """Prüft die Werte, startet das Skript und liefert (Ergebnis, Warnstufe)."""
    args = script_args(sensor, values)
    script = script_path(sensor)
    cmd = [sys.executable or "python3", script] + args

    lock = _sensor_lock if sensor.get("type") == "sensor" else lock_for(key)
    try:
        with lock:
            for attempt in range(int(sensor.get("retries", 0)) + 1):
                if attempt:
                    time.sleep(float(sensor.get("retry_delay", 1)))
                try:
                    if sensor.get("inprocess"):
                        output = _run_module(script, args, quick)
                    else:
                        output = _run_once(cmd, sensor.get("timeout", DEFAULT_TIMEOUT))
                    break
                except ApiError:
                    if attempt >= int(sensor.get("retries", 0)):
                        raise
    except ApiError as e:
        remember(key, error=e.message)
        raise
    warning = evaluate_warning(sensor_id, output)
    remember(key, data=output, warning=warning)
    return output, warning


def _run_module(script, args, quick):
    """Ruft run(args, quick) im Skript direkt auf. Wird nach einer Änderung neu geladen."""
    try:
        changed = os.stat(script).st_mtime_ns
        with _locks_guard:
            known, module = _modules.get(script, (None, None))
            if known != changed:
                spec = importlib.util.spec_from_file_location("sensor_script_" + os.path.basename(script)[:-3], script)
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                _modules[script] = (changed, module)
        output = module.run(args, quick)
    except Exception as e:
        raise ApiError(str(e) or repr(e), 502)
    if not isinstance(output, dict):
        raise ApiError("Skript hat kein JSON-Objekt geliefert", 500)
    return output


def _run_once(cmd, timeout):
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise ApiError("Skript hat nicht rechtzeitig geantwortet", 504)
    except OSError as e:
        print(f"[Skript] {cmd[1]}: {e!r}", flush=True)
        raise ApiError("Skript nicht ausführbar, Einzelheiten im Protokoll des Dienstes", 500)
    stdout = result.stdout.strip()
    try:
        output = json.loads(stdout) if stdout else None
    except ValueError:
        output = None
    if isinstance(output, dict) and "error" in output:
        raise ApiError(str(output["error"]), 502)
    if result.returncode != 0:
        lines = result.stderr.strip().splitlines()
        raise ApiError(lines[-1] if lines else "Skript fehlgeschlagen", 500)
    if not isinstance(output, dict):
        raise ApiError("Skript hat kein JSON-Objekt geliefert", 500)
    return output
