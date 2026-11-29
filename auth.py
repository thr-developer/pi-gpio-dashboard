# Copyright (C) 2026 thr-developer
# SPDX-License-Identifier: GPL-3.0-only
"""Anmeldung nur mit Passwort (kein Benutzername) und Schutz, der immer gilt.

Ohne Passwort bleibt die App offen, ein Warnband im Dashboard weist darauf hin. Das erste Passwort
braucht den Einrichtungscode, den install.sh oder `pi-gpio-dashboard-passwort --reset` erzeugt.

Immer aktiv, auch ohne Passwort:
- Host-Header nur für die eigenen Namen und Adressen (gegen DNS-Rebinding)
- ändernde Anfragen aus dem Browser nur von der eigenen Seite (Origin/Referer) und mit CSRF-Token
- Sicherheits-Header (kein Einbetten in fremde Seiten)
API-Schlüssel (Authorization: Bearer ...) für Home Assistant & Co. brauchen kein CSRF-Token.
"""
import hashlib
import hmac
import json
import os
import re
import secrets
import socket
import subprocess
import threading
import time
from urllib.parse import urlsplit

from flask import Blueprint, jsonify, redirect, render_template, request, session

from config_manager import STATE_DIR

AUTH_FILE = os.path.join(STATE_DIR, "auth.json")
SECRET_FILE = os.path.join(STATE_DIR, ".session-key")
SETUP_FILE = os.environ.get("GPIO_APP_SETUP_CODE", os.path.join(STATE_DIR, "setup-code"))
MIN_LENGTH = 8
CHANGING = {"POST", "PUT", "PATCH", "DELETE"}
# Ohne Anmeldung erreichbar, wenn ein Passwort gesetzt ist
PUBLIC = ("/login", "/static/", "/api/auth/status", "/api/auth/login")
# Messwerte lesen bleibt immer offen, auch mit Passwort (nur GET, nichts Änderndes, CORS wie bisher)
READ_OPEN = re.compile(r"^/api/(values|apis|devices/[^/]+/(value(/[^/]+)?|history|apis))$")

api = Blueprint("auth", __name__)
_lock = threading.Lock()
_cache = {"stamp": None, "data": {}}
_fails = {}                 # Adresse -> [Fehlversuche, gesperrt bis]


# ---------------------------------------------------------------- Ablage

def _load():
    try:
        stat = os.stat(AUTH_FILE)
    except OSError:
        return {}
    stamp = (stat.st_mtime_ns, stat.st_size)
    with _lock:
        if _cache["stamp"] != stamp:
            try:
                with open(AUTH_FILE, encoding="utf-8") as f:
                    data = json.load(f)
                _cache.update(stamp=stamp, data=data if isinstance(data, dict) else {})
            except (OSError, ValueError):
                _cache.update(stamp=stamp, data={})
        return dict(_cache["data"])


def _save(data):
    tmp = AUTH_FILE + ".tmp"
    with _lock:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=1)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, AUTH_FILE)
        _cache["stamp"] = None


def secret_key():
    """Zufälliges Sitzungsgeheimnis, einmal erzeugt, nur für den Dienstbenutzer lesbar."""
    try:
        with open(SECRET_FILE, encoding="ascii") as f:
            key = f.read().strip()
        if len(key) >= 32:
            return key
    except OSError:
        pass
    key = secrets.token_hex(32)
    try:
        fd = os.open(SECRET_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="ascii") as f:
            f.write(key)
    except OSError as e:
        print(f"[Anmeldung] Sitzungsgeheimnis nicht speicherbar: {e}", flush=True)
    return key


def _hash_password(password):
    from werkzeug.security import generate_password_hash
    try:
        return generate_password_hash(password, method="scrypt")
    except Exception:       # Python ohne hashlib.scrypt
        return generate_password_hash(password, method="pbkdf2:sha256:600000")


def _check_password(data, password):
    from werkzeug.security import check_password_hash
    stored = data.get("password")
    return bool(stored) and isinstance(password, str) and check_password_hash(stored, password)


def _version(data):
    """Ändert sich mit dem Passwort, alte Sitzungen gelten dann nicht mehr."""
    return hashlib.sha256((data.get("password") or "").encode()).hexdigest()[:16]


def password_set():
    return bool(_load().get("password"))


def open_since():
    """Kennung für "seit wann ohne Passwort": ändert sich, wenn ein Passwort entfernt wird.
    Das Dashboard blendet das Warnband nur aus, solange diese Kennung gleich bleibt."""
    return str(_load().get("openSince") or 0)


# ---------------------------------------------------------------- Fehlversuche bremsen

def _client():
    return request.remote_addr or "?"


def _wait_seconds():
    count, until = _fails.get(_client(), (0, 0))
    return max(0, int(until - time.time()))


def _failed():
    count, _ = _fails.get(_client(), (0, 0))
    count += 1
    # ab dem dritten Fehlversuch exponentiell, höchstens 5 Minuten
    until = time.time() + (min(2 ** (count - 3), 300) if count >= 3 else 0)
    _fails[_client()] = (count, until)
    if len(_fails) > 1000:
        _fails.clear()


def _succeeded():
    _fails.pop(_client(), None)


def _throttle():
    wait = _wait_seconds()
    if wait:
        return jsonify({"error": f"Zu viele Fehlversuche, bitte {wait} s warten"}), 429
    return None


# ---------------------------------------------------------------- Prüfungen

def _bearer():
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        return False
    digest = hashlib.sha256(header[7:].strip().encode()).hexdigest()
    return any(hmac.compare_digest(digest, k.get("hash", "")) for k in _load().get("keys", []) if isinstance(k, dict))


def logged_in():
    data = _load()
    return bool(data.get("password")) and session.get("pw") == _version(data)


def authenticated():
    return not password_set() or logged_in() or _bearer()


def csrf_token():
    if "csrf" not in session:
        session["csrf"] = secrets.token_urlsafe(24)
    return session["csrf"]


_hosts = {"time": 0, "names": set()}


def allowed_hosts():
    """Eigene Namen und Adressen, dazu GPIO_APP_ALLOWED_HOSTS (Komma oder Leerzeichen, * für alle)."""
    if time.time() - _hosts["time"] > 60:
        names = {"localhost", "127.0.0.1", "::1"}
        host = socket.gethostname().lower()
        names |= {host, f"{host}.local"}
        try:
            names.add(socket.getfqdn().lower())
            out = subprocess.run(["hostname", "-I"], capture_output=True, text=True, timeout=3).stdout
            names |= {a.lower() for a in out.split()}
        except (OSError, subprocess.TimeoutExpired):
            pass
        _hosts.update(time=time.time(), names=names)
    # Einträge mit Port (z. B. pi.example:8080) gelten für jeden Port, verglichen wird nur der Name,
    # damit ein Portwechsel auf der Seite Einstellungen die Liste nicht ungültig macht.
    extra = os.environ.get("GPIO_APP_ALLOWED_HOSTS", "").replace(",", " ").lower().split()
    return _hosts["names"] | {e if e == "*" else _hostname(e) for e in extra}


def _hostname(value):
    """Name ohne Port, auch für [IPv6]:Port."""
    value = (value or "").strip().lower()
    if value.startswith("["):
        return value[1:value.find("]")] if "]" in value else value
    return value.rsplit(":", 1)[0] if value.count(":") == 1 else value


def _deny(message, status):
    if request.path.startswith("/api/") or request.is_json or request.method != "GET":
        return jsonify({"error": message}), status
    return message, status, {"Content-Type": "text/plain; charset=utf-8"}


def before_request():
    """Für die ganze App: Host, Herkunft, CSRF, Anmeldung."""
    allowed = allowed_hosts()
    if "*" not in allowed and _hostname(request.host) not in allowed:
        return _deny("Unbekannter Hostname. Weitere Namen in /etc/default/pi-gpio-dashboard (GPIO_APP_ALLOWED_HOSTS)", 400)
    bearer = _bearer()
    if request.method in CHANGING and not bearer:
        origin = request.headers.get("Origin") or request.headers.get("Referer")
        fetch_site = request.headers.get("Sec-Fetch-Site")
        if origin and origin != "null" and urlsplit(origin).netloc.lower() != request.host.lower():
            return _deny("Anfrage von einer fremden Seite abgelehnt", 403)
        if fetch_site and fetch_site not in ("same-origin", "none"):
            return _deny("Anfrage von einer fremden Seite abgelehnt", 403)
        if origin or fetch_site:        # aus einem Browser: CSRF-Token nötig
            sent = request.headers.get("X-CSRF-Token") or request.form.get("csrf", "")
            if not sent or not hmac.compare_digest(sent, session.get("csrf", "")):
                return _deny("Sicherheitsprüfung fehlgeschlagen, bitte die Seite neu laden", 403)
    if request.path.startswith(PUBLIC) or not password_set() or bearer or logged_in():
        return None
    if request.method == "GET" and (READ_OPEN.match(request.path) or (
            re.match(r"^/sensor/gpioout/\d+$", request.path) and request.args.get("state") == "status")):
        return None
    if request.path.startswith("/api/") or request.method != "GET" or request.is_json:
        return jsonify({"error": "Anmeldung nötig"}), 401
    return redirect("/login")


def security_headers(response):
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Content-Security-Policy"] = "frame-ancestors 'none'"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "same-origin"
    return response


# ---------------------------------------------------------------- Seiten und Schnittstellen

def _login(password):
    data = _load()
    if not _check_password(data, password):
        _failed()
        return False
    _succeeded()
    session["pw"] = _version(data)
    session.permanent = True
    return True


@api.route("/login", methods=["GET", "POST"])
def login_page():
    import i18n
    from devices import ui_version
    error = ""
    if request.method == "POST":
        if _wait_seconds():
            error = f"Zu viele Fehlversuche, bitte {_wait_seconds()} s warten"
        elif _login(request.form.get("password", "")):
            return redirect("/")
        else:
            error = "Passwort falsch"
    if not password_set():
        return redirect("/")
    lang = i18n.wanted_language()
    return render_template("login.html", version=ui_version(), csrf=csrf_token(), error=i18n.translate(error, lang),
                           languages=i18n.language_names()), (401 if error else 200)


@api.route("/api/auth/status")
def status():
    data = _load()
    answer = {"passwordSet": bool(data.get("password")), "loggedIn": logged_in(), "csrf": csrf_token(),
              "setupCodeExists": os.path.exists(SETUP_FILE)}
    if authenticated():
        answer["keys"] = [{"id": k.get("id"), "label": k.get("label", ""), "created": k.get("created")}
                          for k in data.get("keys", []) if isinstance(k, dict)]
    return jsonify(answer)


@api.route("/api/auth/login", methods=["POST"])
def login_api():
    blocked = _throttle()
    if blocked:
        return blocked
    body = request.get_json(silent=True) or {}
    if not _login(body.get("password", "")):
        return jsonify({"error": "Passwort falsch"}), 401
    return jsonify({"loggedIn": True})


@api.route("/api/auth/logout", methods=["POST"])
def logout():
    session.pop("pw", None)
    return jsonify({"loggedIn": False})


def _read_setup_code():
    try:
        with open(SETUP_FILE, encoding="ascii") as f:
            return f.read().strip()
    except (OSError, UnicodeDecodeError):
        return ""


@api.route("/api/auth/password", methods=["POST"])
def set_password():
    """Festlegen (mit Einrichtungscode), ändern oder entfernen (mit altem Passwort). Leeres neues Passwort entfernt es."""
    blocked = _throttle()
    if blocked:
        return blocked
    body = request.get_json(silent=True) or {}
    new = body.get("new") or ""
    data = _load()
    if not isinstance(new, str) or (new and len(new) < MIN_LENGTH):
        return jsonify({"error": f"Das Passwort braucht mindestens {MIN_LENGTH} Zeichen"}), 400
    if data.get("password"):
        if not logged_in() or not _check_password(data, body.get("old", "")):
            _failed()
            return jsonify({"error": "Altes Passwort falsch"}), 403
    else:
        code = _read_setup_code()
        given = str(body.get("setupCode") or "").strip()
        if not code or not given or not hmac.compare_digest(given.upper(), code.upper()):
            _failed()
            return jsonify({"error": "Einrichtungscode falsch oder schon benutzt. Neuer Code auf dem Pi: `sudo pi-gpio-dashboard-passwort --reset`"}), 403
        if not new:
            return jsonify({"error": "Bitte ein Passwort eingeben"}), 400
    _succeeded()
    if new:
        data["password"] = _hash_password(new)
    else:
        data.pop("password", None)
        data["openSince"] = int(time.time())     # Warnband erscheint wieder
    _save(data)
    try:
        os.remove(SETUP_FILE)       # der Code gilt nur einmal
    except OSError:
        pass
    session["pw"] = _version(data) if new else None
    return jsonify({"passwordSet": bool(new)})


def default_key_label(when=None):
    return "homeassistant - " + time.strftime("%d.%m.%Y %H:%M", time.localtime(when))


@api.route("/api/auth/keys", methods=["POST"])
def create_key():
    body = request.get_json(silent=True) or {}
    label = str(body.get("label") or "").strip()[:40]
    if not label:       # Vorgabe: Name mit Datum und Uhrzeit (Ortszeit des Pi), gespeichert als Wert
        label = default_key_label()
    key = "pgd_" + secrets.token_urlsafe(32)
    data = _load()
    entry = {"id": secrets.token_hex(4), "label": label, "created": int(time.time()),
             "hash": hashlib.sha256(key.encode()).hexdigest()}
    data["keys"] = [k for k in data.get("keys", []) if isinstance(k, dict)] + [entry]
    _save(data)
    return jsonify({"id": entry["id"], "key": key, "label": label}), 201


@api.route("/api/auth/keys/<key_id>", methods=["DELETE"])
def delete_key(key_id):
    data = _load()
    keys = [k for k in data.get("keys", []) if isinstance(k, dict)]
    rest = [k for k in keys if k.get("id") != key_id]
    if len(rest) == len(keys):
        return jsonify({"error": "Schlüssel nicht gefunden"}), 404
    data["keys"] = rest
    _save(data)
    return jsonify({"status": "removed"})
