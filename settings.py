# Copyright (C) 2026 thr-developer
# SPDX-License-Identifier: GPL-3.0-only
"""Einstellungen-Seite und ihre Schnittstellen: MQTT / Home Assistant. Passwort und Schlüssel liegen in auth.py.

Ablage: settings.json im Datenordner (0600, Dienstbenutzer). Das MQTT-Passwort geht nie zurück an den Browser.
"""
import json
import os
import re
import socket
import threading

from flask import Blueprint, jsonify, render_template, request

import auth
from config_manager import STATE_DIR

SETTINGS_FILE = os.path.join(STATE_DIR, "settings.json")
_lock = threading.Lock()

api = Blueprint("settings", __name__)

HOST_RE = re.compile(r"^[A-Za-z0-9]([A-Za-z0-9.-]{0,252})$|^[0-9a-fA-F:]{2,45}$")
TOPIC_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_./-]{0,99}$")
CLIENT_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
PATH_RE = re.compile(r"^/[A-Za-z0-9_./-]{1,200}$")


def mqtt_defaults():
    host = socket.gethostname().lower()
    return {"enabled": False, "setupDone": False, "host": "", "port": 1883, "username": "", "password": "", "tls": False,
            "caFile": "", "insecure": False, "clientId": f"pi-gpio-dashboard-{host}"[:64],
            "topicPrefix": f"pi-gpio-dashboard/{host}", "discovery": True, "discoveryPrefix": "homeassistant",
            "retain": True, "qos": 1, "interval": 60}


def load():
    try:
        with open(SETTINGS_FILE, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save(data):
    tmp = SETTINGS_FILE + ".tmp"
    with _lock:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=1)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, SETTINGS_FILE)


def mqtt_settings():
    return dict(mqtt_defaults(), **(load().get("mqtt") or {}))


def public_mqtt(settings):
    """Für den Browser: ohne Passwort, nur ob eins gesetzt ist."""
    shown = {k: v for k, v in settings.items() if k != "password"}
    shown["passwordSet"] = bool(settings.get("password"))
    return shown


class Invalid(ValueError):
    pass


def checked_mqtt(body, current):
    """Prüft die Eingaben. Fehlt ein Feld, gilt der bisherige Wert. Passwort: leer lässt es, passwordClear löscht es."""
    if not isinstance(body, dict):
        raise Invalid("JSON-Objekt erwartet")
    s = dict(current)
    for key in ("enabled", "setupDone", "tls", "insecure", "discovery", "retain"):
        if key in body:
            s[key] = bool(body[key])
    for key, regex, label in (("host", HOST_RE, "Broker"), ("clientId", CLIENT_RE, "Client-ID"),
                              ("topicPrefix", TOPIC_RE, "Topic-Präfix"), ("discoveryPrefix", TOPIC_RE, "Discovery-Präfix")):
        if key in body:
            value = str(body[key] or "").strip()
            if value and not regex.match(value):
                raise Invalid(f"{label} ungültig")
            s[key] = value
    if "username" in body:
        s["username"] = str(body["username"] or "")[:128]
    if body.get("password"):
        s["password"] = str(body["password"])[:256]
    if body.get("passwordClear"):
        s["password"] = ""
    if "caFile" in body:
        ca = str(body["caFile"] or "").strip()
        if ca and (not PATH_RE.match(ca) or ".." in ca or not os.path.isfile(ca)):
            raise Invalid("CA-Datei nicht gefunden")
        s["caFile"] = ca
    for key, low, high, label in (("port", 1, 65535, "Port"), ("qos", 0, 2, "QoS"), ("interval", 10, 3600, "Intervall")):
        if key in body:
            try:
                value = int(body[key])
            except (TypeError, ValueError):
                raise Invalid(f"{label} ist keine Zahl")
            if not low <= value <= high:
                raise Invalid(f"{label} muss zwischen {low} und {high} liegen")
            s[key] = value
    if s["enabled"] and not s["host"]:
        raise Invalid("Broker fehlt")
    if any(c in s["topicPrefix"] + s["discoveryPrefix"] for c in "+#"):
        raise Invalid("Topics dürfen kein + oder # enthalten")
    return s


# ---------------------------------------------------------------- Seite und Schnittstellen

@api.route("/settings")
def settings_page():
    import i18n
    from devices import ui_version
    return render_template("settings.html", version=ui_version(), languages=i18n.language_names(),
                           csrf=auth.csrf_token(), password_set=auth.password_set(),
                           host=request.host)


@api.route("/api/settings/mqtt")
def get_mqtt():
    import mqtt_bridge
    return jsonify({"settings": public_mqtt(mqtt_settings()), "status": mqtt_bridge.status()})


@api.route("/api/settings/mqtt", methods=["PUT"])
def put_mqtt():
    import mqtt_bridge
    try:
        new = checked_mqtt(request.get_json(silent=True), mqtt_settings())
    except Invalid as e:
        return jsonify({"error": str(e)}), 400
    data = load()
    data["mqtt"] = new
    save(data)
    mqtt_bridge.restart()
    return jsonify({"settings": public_mqtt(new), "status": mqtt_bridge.status()})


@api.route("/api/settings/mqtt/test", methods=["POST"])
def test_mqtt():
    import mqtt_bridge
    try:
        candidate = checked_mqtt(request.get_json(silent=True), mqtt_settings())
    except Invalid as e:
        return jsonify({"error": str(e)}), 400
    if not candidate["host"]:
        return jsonify({"error": "Broker fehlt"}), 400
    ok, message, reached = mqtt_bridge.test_connection(candidate)
    return jsonify({"ok": ok, "message": message, "reached": reached})


@api.route("/api/settings/mqtt/status")
def mqtt_status():
    import mqtt_bridge
    return jsonify(mqtt_bridge.status())


# ---------------------------------------------------------------- Port der App
# Nur diese Auswahl, kein freies Feld. Dieselbe Liste steht im Hilfsskript, in der sudo-Regel und in install.sh.
PORTS = (80, 8000, 8001, 8002, 8003, 8004, 8005)
PORT_HELPER = os.environ.get("GPIO_APP_PORT_HELPER", "/usr/local/sbin/pi-gpio-dashboard-port")
PORT_ERRORS = {2: "Dieser Port ist nicht erlaubt", 3: "Dieser Port ist schon eingestellt",
               4: "Der Port ist belegt, bitte einen anderen wählen", 5: "Ein Portwechsel läuft schon"}


def current_port():
    try:
        return int(os.environ.get("GPIO_APP_PORT", "80"))
    except ValueError:
        return 80


def port_in_use(port):
    """True, wenn auf dem Pi schon etwas auf diesem Port lauscht (IPv4 oder IPv6)."""
    for family, address in ((socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1")):
        try:
            with socket.socket(family, socket.SOCK_STREAM) as s:
                s.settimeout(0.3)
                if s.connect_ex((address, port)) == 0:
                    return True
        except OSError:
            continue
    return False


@api.route("/api/settings/port")
def get_port():
    now = current_port()
    return jsonify({"port": now, "choices": [{"port": p, "inUse": p != now and port_in_use(p)} for p in PORTS],
                    "helper": os.path.exists(PORT_HELPER)})


@api.route("/api/settings/port", methods=["POST"])
def change_port():
    """Wechselt den Port über das Hilfsskript (sudo, nur die erlaubten Werte). Nicht mit API-Schlüssel."""
    import subprocess
    if request.headers.get("Authorization"):
        return jsonify({"error": "Den Port nur über die Seite Einstellungen ändern"}), 403
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or body.get("confirm") is not True:
        return jsonify({"error": "Bestätigung fehlt"}), 400
    try:
        port = int(body.get("port"))
    except (TypeError, ValueError):
        return jsonify({"error": "Dieser Port ist nicht erlaubt"}), 400
    if port not in PORTS:
        return jsonify({"error": "Dieser Port ist nicht erlaubt"}), 400
    if port == current_port():
        return jsonify({"error": PORT_ERRORS[3]}), 409
    if port_in_use(port):
        return jsonify({"error": PORT_ERRORS[4]}), 409
    sudo = [] if os.environ.get("GPIO_APP_NO_SUDO") else ["sudo", "-n"]
    try:
        result = subprocess.run(sudo + [PORT_HELPER, str(port)], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired) as e:
        print(f"[Port] {e!r}", flush=True)
        return jsonify({"error": "Hilfsskript für den Port fehlt, install.sh erneut ausführen"}), 500
    if result.returncode != 0:
        print(f"[Port] {(result.stderr or result.stdout).strip()}", flush=True)
        message = PORT_ERRORS.get(result.returncode, "Portwechsel nicht möglich (sudo-Regel oder Hilfsskript fehlt, install.sh erneut ausführen)")
        return jsonify({"error": message}), 409 if result.returncode in PORT_ERRORS else 500
    return jsonify({"port": port, "previous": current_port(), "waitSeconds": 30}), 202
