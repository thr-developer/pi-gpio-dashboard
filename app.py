#!/usr/bin/env python3
# Copyright (C) 2026 thr-developer
# SPDX-License-Identifier: GPL-3.0-only
"""pi-gpio-dashboard: Flask-Backend und Auslieferung des Dashboards."""
import gzip
import os
from datetime import datetime, timezone

from flask import Flask, jsonify, render_template, request

from waitress import serve

import auth
import i18n
import gpio_inputs
import mqtt_bridge
import settings
import poller
import runner
import startup
import timers
from config_manager import load_config, save_config
from db import init_db, load_history
from devices import api as devices_api, check_output_pins, current_settings, key_for, ui_version
from runner import ApiError
from sensors import get_sensor, get_sensors

app = Flask(__name__)
# Sitzung nur für Anmeldung und CSRF-Token. Lax: Links aus anderen Seiten (z. B. Home Assistant) behalten die Anmeldung;
# gegen CSRF schützen Token und Herkunftsprüfung (auth.py). Secure nur bei HTTPS, im Heimnetz läuft die App meist über HTTP.
app.config.update(SECRET_KEY=auth.secret_key(), SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
                  SESSION_COOKIE_NAME="pgd_session", PERMANENT_SESSION_LIFETIME=30 * 24 * 3600)
# Bewusst kein CORS: Nur die eigene Seite darf schalten und speichern.
app.before_request(auth.before_request)
app.register_blueprint(auth.api)
app.register_blueprint(settings.api)
app.register_blueprint(devices_api)


@app.before_request
def _secure_cookie():
    app.config["SESSION_COOKIE_SECURE"] = request.is_secure


@app.errorhandler(Exception)
def _unexpected(error):
    """Keine internen Einzelheiten nach außen, nur ins Protokoll."""
    from werkzeug.exceptions import HTTPException
    if isinstance(error, HTTPException):
        return jsonify({"error": error.description or error.name}), error.code
    print(f"[Fehler] {request.method} {request.path}: {error!r}", flush=True)
    return jsonify({"error": "Interner Fehler, Einzelheiten im Protokoll des Dienstes"}), 500


def get_cpu_temperature():
    try:
        with open("/sys/class/thermal/thermal_zone0/temp") as f:
            return round(int(f.read()) / 1000.0, 1)
    except (OSError, ValueError):
        return None


@app.after_request
def compress(response):
    """Antworten übersetzen, dann Text gezippt ausliefern."""
    response = auth.security_headers(i18n.translate_response(response))
    texts = ("text/html", "text/css", "text/javascript", "application/json")
    if request.method != "GET" or response.status_code != 200 or response.mimetype not in texts             or "Content-Encoding" in response.headers or "gzip" not in request.headers.get("Accept-Encoding", ""):
        return response
    response.direct_passthrough = False
    data = response.get_data()
    if len(data) > 1024:
        response.set_data(gzip.compress(data, 5))
        response.headers["Content-Encoding"] = "gzip"
        etag, _ = response.get_etag()
        if etag:
            response.set_etag(etag, weak=True)
    response.headers.add("Vary", "Accept-Encoding")
    return response


# ---------------------------------------------------------------- Seiten

@app.route("/")
def home():
    return render_template("dashboard.html", version=ui_version(), languages=i18n.language_names(),
                           csrf=auth.csrf_token(), password_set=auth.password_set(), open_since=auth.open_since())


# ---------------------------------------------------------------- System

@app.route("/system/status")
def system_status():
    cpu_temp = get_cpu_temperature()
    if cpu_temp is None:
        return jsonify({"error": "CPU-Temperatur nicht lesbar"}), 500
    return jsonify({"cpu_temp": cpu_temp, "status": "online"})


@app.route("/system/time")
def system_time():
    return jsonify({"utc_iso": datetime.now(timezone.utc).isoformat()})


# ---------------------------------------------------------------- Alte Endpunkte (bleiben kompatibel)

@app.route("/sensors")
def list_sensors():
    return jsonify({"sensors": get_sensors()})


@app.route("/sensor/<sensor_id>/<int:pin1>", methods=["GET", "POST"])
@app.route("/sensor/<sensor_id>/<int:pin1>/<int:pin2>", methods=["GET", "POST"])
def read_sensor(sensor_id, pin1, pin2=None):
    """Früheres Format. Ausgänge: nur eingerichtete Pins, Schalten nur per POST, GET liest nur den Zustand."""
    sensor = get_sensor(sensor_id)
    if not sensor:
        return jsonify({"error": "Gerätetyp nicht gefunden"}), 404

    attrs = runner.attributes(sensor)
    pin_names = [n for n, a in attrs.items() if runner.is_pin(n, a)]
    values = {n: p for n, p in zip(pin_names, (pin1, pin2)) if p is not None}
    static = dict(values)
    try:
        if not pin_names:
            raise ApiError("Dieser Sensor hat keine Pins, bitte /api/devices benutzen")
        if sensor.get("type") != "sensor":
            if key_for(sensor_id, static) not in current_settings():
                raise ApiError("Kein eingerichtetes Gerät an diesem Pin", 404)
            check_output_pins(sensor_id, set(static.values()))
        if sensor_id == "gpioout":
            values["state"] = request.args.get("state", "status" if request.method == "GET" else "off").lower()
            values["ms"] = request.args.get("ms", request.args.get("switchback"))
            if request.method == "GET" and values["state"] != "status":
                raise ApiError("Schalten nur per POST, per GET nur ?state=status", 405)
        output, warning = timers.execute(sensor_id, sensor, values, key_for(sensor_id, static))
    except ApiError as e:
        return jsonify({"error": e.message}), e.status

    resp = jsonify(output)
    if warning:
        resp.headers["X-Warning"] = warning
    return resp


@app.route("/configuration/save", methods=["POST"])
def route_save_config():
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get("tasks"), list):
        return jsonify({"error": "Erwartet wird ein Objekt mit der Liste 'tasks'"}), 400
    try:
        save_config(data)
    except OSError as e:
        print(f"[Konfiguration] {e}", flush=True)
        return jsonify({"error": "Konfiguration ließ sich nicht speichern"}), 500
    timers.settle(current_settings(data))
    return jsonify({"status": "success", "message": "Konfiguration gespeichert"})


@app.route("/configuration/load")
def route_load_config():
    return jsonify(load_config())


@app.route("/history/load")
def route_load_history():
    try:
        history = load_history(sensor_id=request.args.get("sensor_id"),
                               since=request.args.get("since"))
        return jsonify({"history": history})
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    except Exception as e:
        print(f"[Verlauf] {e!r}", flush=True)
        return jsonify({"error": "Verlauf ist nicht verfügbar"}), 500


if __name__ == "__main__":
    startup.run_once_per_boot()     # vor dem Webserver, unabhängig von der Datenbank
    timers.restore(get_sensor, current_settings())
    init_db()
    poller.start()
    gpio_inputs.start()         # Eingänge (GPIO In) überwachen
    mqtt_bridge.restart()       # nur, wenn in den Einstellungen eingeschaltet
    # "*" lauscht auf IPv4 und IPv6. Eine Messung kann länger dauern, deshalb mehrere Threads.
    serve(app, listen=f"{os.environ.get('GPIO_APP_HOST', '*')}:{os.environ.get('GPIO_APP_PORT', '80')}",
          threads=8, ident=None, max_request_body_size=1024 * 1024)
