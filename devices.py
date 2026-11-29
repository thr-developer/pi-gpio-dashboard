# Copyright (C) 2026 thr-developer
# SPDX-License-Identifier: GPL-3.0-only
"""Geräte-API für das Dashboard. Was ein Gerät kann, steht ausschließlich in sensors.json."""
import json
import os
import time
import uuid
from urllib.parse import quote, urlencode

from flask import Blueprint, jsonify, request

import overlays
import runner
import serial_ports
import timers
from config_manager import config_lock, load_config, save_config
from db import load_history_by_hash, make_sensor_hash
from gpio_pins import PIN_TO_GPIO, USABLE_PINS, allowed_pins, board_name, header_layout, pins_by
from runner import ApiError
from sensors import catalog_error, get_sensor, get_sensors

api = Blueprint("devices", __name__, url_prefix="/api")

MAX_HISTORY_HOURS = 24 * 730
MAX_HISTORY_POINTS = 300


def ui_version():
    """Ändert sich mit jeder neuen Fassung der Oberfläche, offene Seiten laden dann neu."""
    newest = 0
    for name in ("templates/dashboard.html", "static/dashboard.css", "static/dashboard.js", "static/ui.js", "static/i18n.js", "static/i18n/en.json",
                 "static/settings.js", "templates/login.html", "templates/settings.html"):
        newest = max(newest, os.stat(os.path.join(runner.BASE_DIR, name)).st_mtime_ns)
    return str(newest)


@api.errorhandler(ApiError)
def _handle_api_error(err):
    return jsonify({"error": err.message}), err.status


# ---------------------------------------------------------------- Konfiguration

def tasks_of(config):
    tasks = config.get("tasks") if isinstance(config, dict) else None
    return [t for t in tasks if isinstance(t, dict)] if isinstance(tasks, list) else []


def task_values(task):
    """Beim Einrichten festgelegte Werte, z. B. {"pin": 7}."""
    values = {}
    for name, attr in (task.get("attributes") or {}).items():
        value = attr.get("value") if isinstance(attr, dict) else None
        if value not in (None, ""):
            values[name] = value
    return values


def task_id(task):
    if task.get("id"):
        return str(task["id"])
    return "-".join([str(task.get("sensorId"))] + [str(v) for v in task_values(task).values()])


def task_pins(task):
    sensor = get_sensor(task.get("sensorId")) or {}
    known = runner.attributes(sensor)
    pins = set()
    for name, value in task_values(task).items():
        if runner.is_pin(name, known.get(name, {})):
            try:
                pins.add(int(value))
            except (TypeError, ValueError):
                continue
    return pins


def pin_problem(task):
    """Text, wenn ein eingetragener Pin für den Typ nicht zulässig ist."""
    sensor = get_sensor(task.get("sensorId")) or {}
    known = runner.attributes(sensor)
    current = runner.effective_values(sensor, task_values(task))
    for name, value in task_values(task).items():
        attr = known.get(name, {})
        allowed = allowed_pins(attr, current) if runner.is_pin(name, attr) else None
        if allowed is not None and str(value) not in {str(p) for p in allowed}:
            return f"Pin {value} nicht zulässig"
    return None


def find_task(device_id):
    for task in tasks_of(load_config()):
        if task_id(task) == device_id:
            return task
    raise ApiError("Gerät nicht gefunden", 404)


def key_for(sensor_id, values):
    """Schlüssel des eingerichteten Geräts mit diesen Werten, sonst ein abgeleiteter."""
    wanted = {k: str(v) for k, v in values.items() if v is not None}
    known = runner.attributes(get_sensor(sensor_id) or {})
    for task in tasks_of(load_config()):
        if task.get("sensorId") == sensor_id and \
                {k: str(v) for k, v in task_values(task).items()
                 if known.get(k, {}).get("argument") is not False} == wanted:
            return task_id(task)
    return "-".join([sensor_id] + list(wanted.values()))


def history_ids(task):
    """(Hash, pin1, pin2) für die Datenbank. Für Geräte mit pin/pin2 unverändert zu früher.
    Felder mit "history": false (z. B. der Anschluss) zählen nicht, der Verlauf bleibt dann erhalten."""
    known = runner.attributes(get_sensor(task.get("sensorId")) or {})
    values = {k: v for k, v in task_values(task).items() if known.get(k, {}).get("history") is not False}
    if values and set(values) <= {"pin", "pin2"} and "pin" in values:
        pin2 = values.get("pin2")
        return make_sensor_hash(task["sensorId"], values["pin"], pin2), values["pin"], pin2
    raw = json.dumps({k: str(v) for k, v in values.items()}, sort_keys=True)
    return make_sensor_hash(task["sensorId"], raw), 0, None


def check_pins_free(pins, config, ignore_id=None):
    for task in tasks_of(config):
        if task_id(task) != ignore_id:
            clash = task_pins(task) & pins
            if clash:
                raise ApiError(f"Pin {min(clash)} ist schon belegt", 409)


def check_output_pins(sensor_id, pins):
    """Verhindert, dass ein Ausgang den Pin eines anderen Gerätetyps schaltet."""
    for task in tasks_of(load_config()):
        if task.get("sensorId") != sensor_id:
            clash = task_pins(task) & pins
            if clash:
                raise ApiError(f"Pin {min(clash)} gehört zu einem anderen Gerät", 409)


def run_task(task, controls=None):
    sensor = get_sensor(task.get("sensorId"))
    if not sensor:
        raise ApiError("Gerätetyp steht nicht in sensors.json", 404)
    values = task_values(task)
    for name, attr in runner.attributes(sensor).items():
        if not runner.is_static(attr):
            values.pop(name, None)
            for known in [*attr.get("aliases", []), name]:    # frühere Namen gelten weiter
                if controls and known in controls:
                    values[name] = controls[known]
    if sensor.get("type") != "sensor":
        check_output_pins(task["sensorId"], task_pins(task))
    return timers.execute(task["sensorId"], sensor, values, task_id(task))


def current_settings(config=None):
    """Geräte-ID -> eingestellte Werte, für laufende Timer."""
    return {task_id(t): task_values(t) for t in tasks_of(load_config() if config is None else config)}


def _editable_config():
    # Eine beschädigte Datei nie durch eine leere Konfiguration ersetzen.
    try:
        config = load_config(strict=True)
    except (ValueError, OSError):
        raise ApiError("configuration.json ist nicht lesbar", 500)
    if not isinstance(config, dict) or not isinstance(config.get("tasks", []), list):
        raise ApiError("configuration.json hat ein unerwartetes Format", 500)
    return config


def _require_json():
    # JSON-Pflicht: fremde Webseiten können so nicht per einfachem Formular schalten.
    if not request.is_json:
        raise ApiError("JSON erwartet", 415)
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        raise ApiError("Ungültiges JSON")
    return body


def _checked_values(sensor, raw):
    if not isinstance(raw, dict):
        raise ApiError("values muss ein Objekt sein")
    values, pins = {}, []
    for name, attr in runner.attributes(sensor).items():
        if not runner.is_static(attr):
            continue
        # Felder gelten in der Reihenfolge des Katalogs, "when" bezieht sich auf frühere.
        current = runner.effective_values(sensor, values)
        if not runner.is_active(attr, current):
            continue
        value = runner.check_value(name, attr, raw.get(name), current)
        if value is not None:
            values[name] = value
            if runner.is_pin(name, attr):
                pins.append(value)
    if len(set(pins)) != len(pins):
        raise ApiError("Die Pins müssen verschieden sein")
    for name, attr in runner.attributes(sensor).items():
        if attr.get("suggest") == "outputs" and values.get(name) is not None and values[name] not in output_choices():
            raise ApiError("Ausgang zum Schalten nicht gefunden")
    return values, set(pins)


def output_choices():
    """Eingerichtete Ausgänge mit Schalter: Geräte-ID -> Name. Für "suggest": "outputs" (z. B. GPIO In)."""
    choices = {}
    for task in tasks_of(load_config()):
        sensor = get_sensor(task.get("sensorId"))
        if sensor and sensor.get("type") != "sensor" and timers.parts(sensor)[0]:
            choices[task_id(task)] = task.get("label") or sensor.get("name") or task.get("sensorId")
    return choices


def _build_task(sensor_id, sensor, values, label, device_id):
    known = runner.attributes(sensor)
    task = {
        "id": device_id,
        "sensorId": sensor_id,
        "sensorName": sensor.get("name"),
        "attributes": {n: {"type": known[n].get("type"), "value": str(v)}
                       for n, v in values.items()},
    }
    if sensor.get("endpoint"):
        task["endpoint"] = sensor["endpoint"]
    if sensor.get("type") == "sensor" and sensor.get("return"):
        task["return"] = sensor["return"]
    if label:
        task["label"] = label
    return task


# ---------------------------------------------------------------- Routen

def _input(name, attr):
    item = dict(attr, name=name, gpio=runner.is_pin(name, attr))
    if attr.get("pins") or attr.get("pinsBy"):
        item["pins"] = allowed_pins(attr)
    rule = pins_by(attr)
    if rule:
        other, table = rule
        item["pinsBy"] = {other: {value: allowed_pins(attr, {other: value}) for value in table}}
    if attr.get("type") == "array" and attr.get("boards"):
        item["values"] = runner.board_values(attr)      # nur, was es auf diesem Modell gibt
        item.pop("boards")
    if attr.get("suggest") == "serial-usb":
        item["suggestions"] = serial_ports.usb_devices()
    if attr.get("suggest") == "outputs":     # Auswahl der eingerichteten Ausgänge, leer = keiner
        choices = output_choices()
        item.update(type="array", values=[""] + list(choices), labels=dict({"": "Keiner"}, **choices))
    return item


def _inputs(sensor, static):
    """Attribute als Liste, damit die Reihenfolge aus sensors.json erhalten bleibt."""
    return [_input(name, attr) for name, attr in runner.attributes(sensor).items()
            if runner.is_static(attr) == static]


def _needs_reboot(sensor, task):
    values = task_values(task)
    try:
        return any(overlays.needs_reboot(n, p) for n, p in overlays.overlay_pins_of(sensor, values)) \
            or overlays.serial_needs_reboot(sensor, values)
    except ApiError:
        return False


def _returns(sensor):
    return [dict(info, name=name) for name, info in (sensor.get("return") or {}).items()]


@api.route("/types")
def list_types():
    types = [{"sensorId": sensor_id, "name": sensor.get("name", sensor_id),
              "short": sensor.get("short", sensor.get("name", sensor_id)), "summary": sensor.get("summary", ""),
              "icon": sensor.get("icon"), "max": sensor.get("max"),
              "type": sensor.get("type"), "inputs": _inputs(sensor, True)}
             for sensor_id, sensor in get_sensors().items()]
    return jsonify({"types": types, "pins": [{"pin": p, "gpio": PIN_TO_GPIO[p]} for p in USABLE_PINS],
                    "header": header_layout(), "board": board_name(),
                    "error": catalog_error()})


@api.route("/devices")
def list_devices():
    devices = []
    for task in tasks_of(load_config()):
        sensor = get_sensor(task.get("sensorId"))
        device_id = task_id(task)
        values = task_values(task)
        name = task.get("label") or (sensor or {}).get("name") or task.get("sensorId")
        item = {"id": device_id, "sensorId": task.get("sensorId"), "name": name,
                "label": task.get("label", ""), "values": values,
                "pins": sorted(task_pins(task)), "known": bool(sensor), "type": None, "settings": [], "controls": [],
                "returns": [], "last": runner.last_value(device_id),
                "stored": task.get("controls") or {}, "remainingMs": timers.remaining_ms(device_id),
                "pinProblem": pin_problem(task), "needsReboot": _needs_reboot(sensor, task),
                "diagnose": bool((sensor or {}).get("diagnose")), "diagnosis": runner.last_diagnosis(device_id),
                "apis": device_api_list(task, brief=True)}
        if sensor:
            item.update(type=sensor.get("type"), returns=_returns(sensor),
                        controls=_inputs(sensor, False), settings=_inputs(sensor, True))
        devices.append(item)
    return jsonify({"devices": devices, "version": ui_version()})


def _mqtt_soon():
    try:
        import gpio_inputs
        gpio_inputs.sync_soon()     # Eingänge neu abgleichen
    except Exception as e:
        print(f"[Eingang] {e!r}", flush=True)
    try:
        import mqtt_bridge
        mqtt_bridge.sync_soon()
    except Exception as e:      # MQTT darf das Dashboard nie aufhalten
        print(f"[MQTT] {e!r}", flush=True)


def _release_overlays(old_task, config):
    """Trägt Pins aus, die nach der Änderung kein Gerät mehr braucht. Ein Fehler hält nicht auf."""
    used = {x for t in tasks_of(config)
            for x in overlays.overlay_pins_of(get_sensor(t.get("sensorId")), task_values(t))}
    for name, pin in overlays.overlay_pins_of(get_sensor(old_task.get("sensorId")), task_values(old_task)):
        if (name, pin) not in used:
            try:
                overlays.release(name, pin)
            except ApiError as e:
                print(f"[Overlay] {e.message}", flush=True)
    try:
        old = overlays.serial_entry(get_sensor(old_task.get("sensorId")), task_values(old_task))
        still = {found[0] for t in tasks_of(config)
                 for found in [overlays.serial_entry(get_sensor(t.get("sensorId")), task_values(t))] if found}
        if old and old[0] not in still:
            overlays.release_serial(old[0])
    except ApiError as e:
        print(f"[Overlay] {e.message}", flush=True)


@api.route("/system/reboot", methods=["POST"])
def reboot_pi():
    """Startet den Pi neu. Nur POST mit JSON und ausdrücklicher Bestätigung."""
    if _require_json().get("confirm") is not True:
        raise ApiError("Bestätigung fehlt")
    overlays.reboot()
    return jsonify({"status": "rebooting"}), 202


@api.route("/devices", methods=["POST"])
def add_device():
    body = _require_json()
    sensor_id = body.get("sensorId")
    sensor = get_sensor(sensor_id) if isinstance(sensor_id, str) else None
    if not sensor:
        raise ApiError("Unbekannter Gerätetyp")
    values, pins = _checked_values(sensor, body.get("values") or {})
    label = str(body.get("label") or "").strip()[:60]
    with config_lock:
        config = _editable_config()
        limit = sensor.get("max")
        if limit and sum(t.get("sensorId") == sensor_id for t in tasks_of(config)) >= limit:
            raise ApiError(f"{sensor.get('name', sensor_id)}: höchstens {limit} je Raspberry Pi", 409)
        check_pins_free(pins, config)
        wanted = {k: str(v) for k, v in values.items()}
        for task in tasks_of(config):
            if not pins and task.get("sensorId") == sensor_id and \
                    {k: str(v) for k, v in task_values(task).items()} == wanted:
                raise ApiError("Dieses Gerät ist schon eingerichtet", 409)
        for name, pin in overlays.overlay_pins_of(sensor, values):
            overlays.ensure(name, pin)
        overlays.ensure_serial(sensor, values)
        task = _build_task(sensor_id, sensor, values, label, uuid.uuid4().hex[:8])
        config.setdefault("tasks", []).append(task)
        save_config(config)
        _mqtt_soon()
    return jsonify({"id": task["id"]}), 201


@api.route("/devices/<device_id>", methods=["PUT"])
def edit_device(device_id):
    body = _require_json()
    with config_lock:
        config = _editable_config()
        for index, task in enumerate(config.get("tasks", [])):
            if isinstance(task, dict) and task_id(task) == device_id:
                break
        else:
            raise ApiError("Gerät nicht gefunden", 404)
        sensor = get_sensor(task.get("sensorId"))
        if not sensor:
            raise ApiError("Gerätetyp steht nicht in sensors.json", 404)
        values, pins = _checked_values(sensor, body.get("values") or {})
        check_pins_free(pins, config, ignore_id=device_id)
        label = str(body.get("label") or "").strip()[:60]
        for name, pin in overlays.overlay_pins_of(sensor, values):
            overlays.ensure(name, pin)
        overlays.ensure_serial(sensor, values)
        config["tasks"][index] = _build_task(task["sensorId"], sensor, values, label, device_id)
        if task.get("controls"):
            config["tasks"][index]["controls"] = task["controls"]
        save_config(config)
        _mqtt_soon()
        _release_overlays(task, config)
    timers.settle(current_settings())
    runner.forget(device_id)
    return jsonify({"id": device_id})


@api.route("/devices/<device_id>", methods=["DELETE"])
def remove_device(device_id):
    with config_lock:
        config = _editable_config()
        tasks = config.get("tasks", [])
        rest = [t for t in tasks if not (isinstance(t, dict) and task_id(t) == device_id)]
        gone = [t for t in tasks if isinstance(t, dict) and task_id(t) == device_id]
        if len(rest) == len(tasks):
            raise ApiError("Gerät nicht gefunden", 404)
        config["tasks"] = rest
        save_config(config)
        _mqtt_soon()
        for task in gone:
            _release_overlays(task, config)
    timers.settle(current_settings())
    runner.forget(device_id)
    return jsonify({"status": "removed"})


@api.route("/devices/<device_id>/duration", methods=["PUT"])
def store_duration(device_id):
    """Merkt sich die Dauer eines Ausgangs für das Dashboard. Schaltet nichts."""
    body = _require_json()
    with config_lock:
        config = _editable_config()
        task = next((t for t in tasks_of(config) if task_id(t) == device_id), None)
        if task is None:
            raise ApiError("Gerät nicht gefunden", 404)
        _, timer = timers.parts(get_sensor(task.get("sensorId")) or {})
        if not timer:
            raise ApiError("Dieses Gerät hat keinen Timer")
        name, attr = timer
        ms = timers.check_ms(attr, body.get(name))
        controls = dict(task.get("controls") or {}, **{name: ms})
        task["controls"] = {k: v for k, v in controls.items() if v is not None}
        if not task["controls"]:
            del task["controls"]
        save_config(config)
        _mqtt_soon()
    return jsonify({"id": device_id, name: ms})


def _only_reading(sensor, controls):
    """True, wenn die Bedienwerte nur lesen (z. B. state=status)."""
    reads = {name: attr.get("read") for name, attr in runner.attributes(sensor).items()
             if not runner.is_static(attr) and attr.get("read")}
    return bool(reads) and set(controls) <= set(reads) and all(controls[k] == reads[k] for k in controls)         and len(controls) > 0


@api.route("/devices/<device_id>/run", methods=["GET", "POST"])
def run_device(device_id):
    """Sensor messen oder Ausgang bedienen. Schalten nur per POST (JSON), per GET nur messen oder Zustand lesen."""
    task = find_task(device_id)
    if request.method == "POST":
        controls = _require_json()
    else:
        # Link-Vorschau und Vorabladen sollen möglichst nichts auslösen.
        purpose = " ".join(request.headers.get(h, "") for h in ("Sec-Purpose", "Purpose", "X-Moz"))
        if request.method == "HEAD" or "prefetch" in purpose.lower() or "preview" in purpose.lower():
            raise ApiError("Nur ausdrückliche Aufrufe", 405)
        controls = request.args.to_dict()
        sensor = get_sensor(task.get("sensorId")) or {}
        if sensor.get("type") != "sensor" and not _only_reading(sensor, controls):
            raise ApiError("Schalten nur per POST mit JSON, per GET nur Zustand lesen", 405)
    output, warning = run_task(task, controls)
    _mqtt_soon()
    answer = {"data": output, "warning": warning}
    remaining = timers.remaining_ms(device_id)
    if remaining is not None:
        answer["remaining_ms"] = remaining
    response = jsonify(answer)
    response.headers["Cache-Control"] = "no-store"
    return response


@api.route("/devices/<device_id>/diagnose", methods=["GET", "POST"])
def diagnose_device(device_id):
    """Selbsttest: prüft Einstellung, Schnittstelle und Sensor Schritt für Schritt. Schaltet nichts."""
    task = find_task(device_id)
    sensor = get_sensor(task.get("sensorId"))
    if not sensor:
        raise ApiError("Gerätetyp steht nicht in sensors.json", 404)
    answer = dict(runner.diagnose(task["sensorId"], sensor, task_values(task), device_id),
                  needsReboot=_needs_reboot(sensor, task))
    response = jsonify(answer)
    response.headers["Cache-Control"] = "no-store"
    return response


@api.route("/devices/<device_id>/history")
def device_history(device_id):
    task = find_task(device_id)
    try:
        hours = float(request.args.get("hours", 24))
    except ValueError:
        raise ApiError("hours ist keine Zahl")
    if not 0 < hours <= MAX_HISTORY_HOURS:
        raise ApiError("hours liegt außerhalb des erlaubten Bereichs")
    since = int((time.time() - hours * 3600) * 1000)
    try:
        rows = load_history_by_hash(history_ids(task)[0], since, MAX_HISTORY_POINTS)
    except Exception as e:
        print(f"[Verlauf] {e}")
        raise ApiError("Verlauf ist nicht verfügbar", 503)
    points = [[ts, data] for ts, data in rows if isinstance(data, dict) and "error" not in data]
    return jsonify({"points": points})


# ---------------------------------------------------------------- Lese-Schnittstellen für andere Geräte
# Sie liefern nur den zuletzt gemessenen Wert und fragen den Sensor nie zusätzlich ab.

OPEN_ENDPOINTS = {"devices.all_values", "devices.device_value", "devices.device_field",
                  "devices.device_history", "devices.device_apis", "devices.all_apis"}


@api.after_request
def _allow_reading(response):
    # Werte darf jede Seite lesen. Schalten und Ändern bleibt der eigenen Seite vorbehalten.
    if request.method == "GET" and request.endpoint in OPEN_ENDPOINTS:
        response.headers["Access-Control-Allow-Origin"] = "*"
    return response


def _device_name(task, sensor):
    return task.get("label") or (sensor or {}).get("name") or task.get("sensorId")


def _value_entry(task):
    sensor = get_sensor(task.get("sensorId"))
    device_id = task_id(task)
    last = runner.last_value(device_id) or {}
    ts = last.get("ts")
    return {
        "id": device_id, "name": _device_name(task, sensor), "sensorId": task.get("sensorId"),
        "values": last.get("data"),
        "units": {r["name"]: r.get("unit") for r in _returns(sensor or {})},
        "timestamp": ts,
        "age_s": round(time.time() - ts / 1000, 1) if ts else None,
        "warning": last.get("warning"), "error": last.get("error"),
        "remaining_ms": timers.remaining_ms(device_id),
    }


def device_api_list(task, brief=False):
    """brief: für das Dashboard, ohne Adressen, die nur wiederholen, was /value schon liefert."""
    sensor = get_sensor(task.get("sensorId")) or {}
    base = f"/api/devices/{quote(task_id(task), safe='')}"
    is_sensor = sensor.get("type") == "sensor"
    items = [{"method": "GET", "path": f"{base}/value", "title": "Letzter Wert"}]
    for info in _returns(sensor):
        label = info.get("label", info["name"])
        path = f"{base}/value/{quote(info['name'], safe='')}"
        if not brief:
            items.append({"method": "GET", "path": path, "title": f"Nur {label}"})
        items.append({"method": "GET", "path": f"{path}?format=text", "title": f"Nur {label}, reiner Text"})
    if is_sensor:
        items.append({"method": "GET", "path": f"{base}/history?hours=24", "title": "Verlauf"})
    if sensor.get("diagnose"):
        items.append({"method": "GET", "path": f"{base}/diagnose", "title": "Selbsttest (fragt den Sensor ab)"})
    if not brief:
        items.append({"method": "GET", "path": f"{base}/apis", "title": "Diese Liste"})
    # "action": löst etwas aus, deshalb im Dashboard kein anklickbarer Link. Schalten geht nur per POST.
    for title, values in _run_examples(sensor):
        if is_sensor or _only_reading(sensor, values):
            query = f"?{urlencode(values)}" if values else ""
            items.append({"method": "GET", "path": f"{base}/run{query}", "title": title, "action": not is_sensor})
        else:
            items.append({"method": "POST", "path": f"{base}/run", "title": title, "body": values, "action": True})
    if is_sensor and not brief:     # Messen per POST ist dasselbe wie per GET
        title, values = _run_examples(sensor)[0]
        items.append({"method": "POST", "path": f"{base}/run", "title": title, "body": values, "action": True})
    return items


def _run_examples(sensor):
    """Fertige Beispiele aus den Bedienelementen in sensors.json: [(Titel, Werte)]."""
    controls = _inputs(sensor, False)
    if not controls:
        return [("Neu messen (fragt den Sensor ab)" if sensor.get("type") == "sensor" else "Ausführen", {})]
    main = next((c for c in controls if c.get("type") == "array" and c.get("values")), None)
    required = {c["name"]: c["example"] for c in controls
                if c is not main and "example" in c and "default" not in c}
    examples = []
    for value in (main["values"] if main else [None]):
        values = dict({main["name"]: value} if main else {}, **required)
        title = (main.get("labels") or {}).get(value, value) if main else "Ausführen"
        examples.append((f"Bedienen: {title}", values))
    first_title, first = examples[0]
    for control in controls:
        if control is not main and "example" in control and "default" in control:
            label = (control.get("short") or control.get("label", control["name"])).split(" (")[0]
            amount = f"{control['example']} {control.get('unit', '')}".strip()
            examples.append((f"{first_title}, {label} {amount}", dict(first, **{control["name"]: control["example"]})))
    return examples


@api.route("/values")
def all_values():
    return jsonify({"values": [_value_entry(t) for t in tasks_of(load_config())]})


@api.route("/apis")
def all_apis():
    devices = [{"id": task_id(t), "name": _device_name(t, get_sensor(t.get("sensorId"))),
                "apis": device_api_list(t)} for t in tasks_of(load_config())]
    general = [{"method": "GET", "path": "/api/values", "title": "Alle letzten Werte"},
               {"method": "GET", "path": "/api/apis", "title": "Alle Schnittstellen"}]
    return jsonify({"devices": devices, "general": general})


@api.route("/devices/<device_id>/apis")
def device_apis(device_id):
    return jsonify({"id": device_id, "apis": device_api_list(find_task(device_id))})


@api.route("/devices/<device_id>/value")
def device_value(device_id):
    entry = _value_entry(find_task(device_id))
    if entry["values"] is None:
        entry["error"] = entry["error"] or "Noch kein Wert seit dem Start"
        return jsonify(entry), 503
    return jsonify(entry)


@api.route("/devices/<device_id>/value/<field>")
def device_field(device_id, field):
    entry = _value_entry(find_task(device_id))
    if field not in entry["units"]:
        raise ApiError("Diesen Wert gibt es nicht", 404)
    if entry["values"] is None or field not in entry["values"]:
        raise ApiError(entry["error"] or "Noch kein Wert seit dem Start", 503)
    value = entry["values"][field]
    if request.args.get("format") == "text":
        return str(value), 200, {"Content-Type": "text/plain; charset=utf-8"}
    return jsonify({"id": entry["id"], "field": field, "value": value, "unit": entry["units"][field],
                    "timestamp": entry["timestamp"], "age_s": entry["age_s"], "error": entry["error"]})
