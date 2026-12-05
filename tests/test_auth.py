# Copyright (C) 2026 thr-developer
# SPDX-License-Identifier: GPL-3.0-only
"""auth.py: Passwort, API-Schlüssel, geschützte Routen mit und ohne Anmeldung, Herkunfts- und CSRF-Prüfung."""
import json

import pytest

import app as app_module
import auth

PASSWORD = "richtig-123"
SETUP_CODE = "ABCD-EFGH"


def write_setup_code(isolated, code=SETUP_CODE):
    (isolated / "state" / "setup-code").write_text(code + "\n", encoding="ascii")


def new_client():
    return app_module.app.test_client()


@pytest.fixture
def protected(client, isolated):
    """Passwort gesetzt; `client` ist angemeldet."""
    write_setup_code(isolated)
    response = client.post("/api/auth/password", json={"new": PASSWORD, "setupCode": SETUP_CODE})
    assert response.status_code == 200
    return client


# ---------------------------------------------------------------- ohne Passwort

def test_without_password_everything_is_open(client, add_device):
    status = client.get("/api/auth/status").get_json()
    assert status["passwordSet"] is False
    assert status["keys"] == []
    assert client.get("/api/devices").status_code == 200
    assert add_device("gpioout", {"pin": 11}).status_code == 201
    assert client.get("/").status_code == 200


def test_login_page_redirects_without_password(client):
    response = client.get("/login")
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/")


# ---------------------------------------------------------------- Passwort festlegen

def test_first_password_needs_the_setup_code(client, isolated):
    response = client.post("/api/auth/password", json={"new": PASSWORD})
    assert response.status_code == 403
    write_setup_code(isolated)
    assert client.post("/api/auth/password", json={"new": PASSWORD, "setupCode": "FALSCH"}).status_code == 403
    assert auth.password_set() is False


def test_setup_code_is_case_insensitive_and_only_valid_once(client, isolated):
    write_setup_code(isolated)
    response = client.post("/api/auth/password", json={"new": PASSWORD, "setupCode": SETUP_CODE.lower()})
    assert response.status_code == 200
    assert response.get_json() == {"passwordSet": True}
    assert not (isolated / "state" / "setup-code").exists()


@pytest.mark.parametrize("new", ["kurz", "1234567", ["liste"]])
def test_password_needs_eight_characters(client, isolated, new):
    write_setup_code(isolated)
    response = client.post("/api/auth/password", json={"new": new, "setupCode": SETUP_CODE})
    assert response.status_code == 400
    assert auth.password_set() is False
    assert (isolated / "state" / "setup-code").exists()     # Code bleibt gültig


def test_empty_password_with_setup_code_is_rejected(client, isolated):
    write_setup_code(isolated)
    assert client.post("/api/auth/password", json={"new": "", "setupCode": SETUP_CODE}).status_code == 400


def test_password_is_stored_as_hash_only(protected, isolated):
    stored = (isolated / "state" / "auth.json").read_text(encoding="utf-8")
    assert PASSWORD not in stored
    assert json.loads(stored)["password"].startswith(("scrypt:", "pbkdf2:"))


# ---------------------------------------------------------------- geschützte Routen

PROTECTED_READS = ["/api/devices", "/api/types", "/api/auth/keys", "/configuration/load", "/settings",
                   "/api/settings/mqtt", "/api/settings/port", "/history/load", "/sensors"]
OPEN_READS = ["/api/values", "/api/apis", "/api/auth/status", "/login", "/static/dashboard.css"]


@pytest.mark.parametrize("path", PROTECTED_READS)
def test_protected_reads_need_login(protected, path):
    response = new_client().get(path)
    assert response.status_code in (302, 401)
    if path.startswith("/api/"):
        assert response.status_code == 401
        assert response.get_json() == {"error": "Anmeldung nötig"}


def test_dashboard_redirects_to_login(protected):
    response = new_client().get("/")
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")


@pytest.mark.parametrize("path", OPEN_READS)
def test_reading_stays_open(protected, path):
    assert new_client().get(path).status_code == 200


def test_device_values_stay_open_but_running_does_not(protected, add_device):
    device = add_device("gpioout", {"pin": 11}).get_json()["id"]
    guest = new_client()
    assert guest.get(f"/api/devices/{device}/value").status_code in (200, 503)
    assert guest.get(f"/api/devices/{device}/apis").status_code == 200
    assert guest.get(f"/api/devices/{device}/value").headers["Access-Control-Allow-Origin"] == "*"
    assert guest.get(f"/api/devices/{device}/run?state=status").status_code == 401
    assert guest.post(f"/api/devices/{device}/run", json={"state": "on"}).status_code == 401
    assert guest.get("/sensor/gpioout/11?state=status").status_code == 200
    assert guest.post("/sensor/gpioout/11?state=on").status_code == 401


@pytest.mark.parametrize("method, path", [
    ("post", "/api/devices"), ("put", "/api/devices/x"), ("delete", "/api/devices/x"),
    ("post", "/api/devices/x/run"), ("post", "/api/system/reboot"), ("post", "/configuration/save"),
    ("put", "/api/settings/mqtt"), ("post", "/api/settings/port"), ("post", "/api/auth/keys"),
    ("delete", "/api/auth/keys/x"),
])
def test_changes_need_login(protected, system, method, path):
    response = getattr(new_client(), method)(path, json={"confirm": True})
    assert response.status_code == 401
    assert system.calls == []


def test_logged_in_client_has_access(protected, add_device):
    assert protected.get("/api/devices").status_code == 200
    assert add_device("gpioout", {"pin": 11}).status_code == 201


# ---------------------------------------------------------------- Anmelden und Abmelden

def test_login_and_logout(protected):
    guest = new_client()
    assert guest.post("/api/auth/login", json={"password": "falsch-123"}).status_code == 401
    assert guest.get("/api/devices").status_code == 401
    assert guest.post("/api/auth/login", json={"password": PASSWORD}).get_json() == {"loggedIn": True}
    assert guest.get("/api/devices").status_code == 200
    assert guest.get("/api/auth/status").get_json()["loggedIn"] is True
    assert guest.post("/api/auth/logout").status_code == 200
    assert guest.get("/api/devices").status_code == 401


def test_login_form(protected):
    guest = new_client()
    response = guest.post("/login", data={"password": "falsch-123"})
    assert response.status_code == 401
    response = guest.post("/login", data={"password": PASSWORD})
    assert response.status_code == 302
    assert guest.get("/api/devices").status_code == 200


def test_session_cookie_settings(protected):
    guest = new_client()
    response = guest.post("/api/auth/login", json={"password": PASSWORD})
    cookie = response.headers["Set-Cookie"]
    assert cookie.startswith("pgd_session=")
    assert "HttpOnly" in cookie and "SameSite=Lax" in cookie


def test_repeated_failures_are_slowed_down(protected):
    guest = new_client()
    for _ in range(4):
        assert guest.post("/api/auth/login", json={"password": "falsch-123"}).status_code == 401
    response = guest.post("/api/auth/login", json={"password": PASSWORD})
    assert response.status_code == 429
    assert "Zu viele Fehlversuche" in response.get_json()["error"]


@pytest.mark.xfail(strict=True, reason="Fehler in auth.py: Die Sperre von 1 s nach dem dritten Fehlversuch wird "
                                       "durch int() auf 0 s abgerundet und greift nie, gebremst wird erst ab dem vierten")
def test_third_failure_already_slows_down(protected):
    guest = new_client()
    for _ in range(3):
        guest.post("/api/auth/login", json={"password": "falsch-123"})
    assert guest.post("/api/auth/login", json={"password": PASSWORD}).status_code == 429


def test_success_resets_the_counter(protected):
    guest = new_client()
    for _ in range(2):
        guest.post("/api/auth/login", json={"password": "falsch-123"})
    assert guest.post("/api/auth/login", json={"password": PASSWORD}).status_code == 200
    assert auth._fails == {}


# ---------------------------------------------------------------- Passwort ändern und entfernen

def test_change_password_needs_the_old_one(protected):
    response = protected.post("/api/auth/password", json={"old": "falsch-123", "new": "neues-pass-1"})
    assert response.status_code == 403
    response = protected.post("/api/auth/password", json={"old": PASSWORD, "new": "neues-pass-1"})
    assert response.status_code == 200
    guest = new_client()
    assert guest.post("/api/auth/login", json={"password": PASSWORD}).status_code == 401
    assert guest.post("/api/auth/login", json={"password": "neues-pass-1"}).status_code == 200


def test_change_password_needs_login(protected):
    guest = new_client()
    response = guest.post("/api/auth/password", json={"old": PASSWORD, "new": "neues-pass-1"})
    assert response.status_code == 401
    assert new_client().post("/api/auth/login", json={"password": PASSWORD}).status_code == 200


def test_password_change_ends_other_sessions(protected):
    other = new_client()
    other.post("/api/auth/login", json={"password": PASSWORD})
    assert other.get("/api/devices").status_code == 200
    protected.post("/api/auth/password", json={"old": PASSWORD, "new": "neues-pass-1"})
    assert protected.get("/api/devices").status_code == 200
    assert other.get("/api/devices").status_code == 401


def test_remove_password(protected):
    response = protected.post("/api/auth/password", json={"old": PASSWORD, "new": ""})
    assert response.get_json() == {"passwordSet": False}
    assert auth.password_set() is False
    assert auth.open_since() != "0"         # Warnband erscheint wieder
    assert new_client().get("/api/devices").status_code == 200


# ---------------------------------------------------------------- API-Schlüssel

def create_key(client, label=None):
    response = client.post("/api/auth/keys", json={"label": label} if label else {})
    assert response.status_code == 201
    return response.get_json()


def bearer(key):
    return {"Authorization": f"Bearer {key}"}


def test_api_key_is_shown_once_and_stored_as_hash(protected, isolated):
    created = create_key(protected, "Home Assistant")
    assert created["key"].startswith("pgd_") and len(created["key"]) > 40
    stored = (isolated / "state" / "auth.json").read_text(encoding="utf-8")
    assert created["key"] not in stored
    keys = protected.get("/api/auth/status").get_json()["keys"]
    assert keys == [{"id": created["id"], "label": "Home Assistant", "created": keys[0]["created"]}]
    assert "key" not in json.dumps(keys).replace('"keys"', "")


def test_api_key_without_name_gets_a_default_name(protected):
    assert create_key(protected)["label"].startswith("homeassistant - ")


def test_api_key_grants_access(protected, add_device, system):
    key = create_key(protected)["key"]
    guest = new_client()
    assert guest.get("/api/devices", headers=bearer(key)).status_code == 200
    device = add_device("gpioout", {"pin": 11}).get_json()["id"]
    response = guest.post(f"/api/devices/{device}/run", json={"state": "on"}, headers=bearer(key))
    assert response.status_code == 200
    assert ["pinctrl", "set", "17", "op", "dh"] in system.commands("pinctrl")


@pytest.mark.parametrize("header", ["Bearer pgd_falsch", "Bearer ", "Basic abc", "pgd_ohne_bearer"])
def test_wrong_api_key_is_rejected(protected, header):
    assert new_client().get("/api/devices", headers={"Authorization": header}).status_code == 401


def test_api_key_needs_no_csrf_token(protected):
    key = create_key(protected)["key"]
    response = new_client().post("/api/devices", json={"sensorId": "gpioout", "values": {"pin": 11}},
                                 headers=dict(bearer(key), Origin="http://localhost"))
    assert response.status_code == 201


def test_deleted_api_key_stops_working(protected):
    created = create_key(protected)
    assert protected.delete(f"/api/auth/keys/{created['id']}").status_code == 200
    assert new_client().get("/api/devices", headers=bearer(created["key"])).status_code == 401
    assert protected.delete(f"/api/auth/keys/{created['id']}").status_code == 404


def test_api_key_cannot_change_the_port(protected, system):
    key = create_key(protected)["key"]
    response = new_client().post("/api/settings/port", json={"port": 8001, "confirm": True}, headers=bearer(key))
    assert response.status_code == 403
    assert system.calls == []


def test_keys_are_hidden_from_guests(protected):
    create_key(protected)
    assert "keys" not in new_client().get("/api/auth/status").get_json()


# ---------------------------------------------------------------- immer aktiv: Herkunft, CSRF, Host

def test_browser_requests_need_the_csrf_token(client, system):
    headers = {"Origin": "http://localhost"}
    body = {"confirm": True}
    response = client.post("/api/system/reboot", json=body, headers=headers)
    assert response.status_code == 403
    assert response.get_json()["error"] == "Sicherheitsprüfung fehlgeschlagen, bitte die Seite neu laden"
    token = client.get("/api/auth/status").get_json()["csrf"]
    response = client.post("/api/system/reboot", json=body, headers=dict(headers, **{"X-CSRF-Token": token}))
    assert response.status_code == 202


def test_token_of_another_session_is_rejected(client):
    token = new_client().get("/api/auth/status").get_json()["csrf"]
    client.get("/api/auth/status")
    response = client.post("/api/system/reboot", json={"confirm": True},
                           headers={"Origin": "http://localhost", "X-CSRF-Token": token})
    assert response.status_code == 403


@pytest.mark.parametrize("headers", [
    {"Origin": "http://evil.example"},
    {"Referer": "http://evil.example/page"},
    {"Sec-Fetch-Site": "cross-site"},
    {"Sec-Fetch-Site": "same-site"},
])
def test_foreign_pages_cannot_change_anything(client, system, headers):
    token = client.get("/api/auth/status").get_json()["csrf"]
    response = client.post("/api/system/reboot", json={"confirm": True}, headers=dict(headers, **{"X-CSRF-Token": token}))
    assert response.status_code == 403
    assert system.calls == []


@pytest.mark.parametrize("host", ["evil.example", "192.0.2.1", "pi.evil.example"])
def test_unknown_host_names_are_rejected(client, host):
    response = client.get("/api/values", headers={"Host": host})
    assert response.status_code == 400


@pytest.mark.parametrize("host", ["localhost", "pi.local", "pi.local:8001", "127.0.0.1:80", "[::1]:8000"])
def test_own_host_names_are_accepted(client, host):
    assert client.get("/api/values", headers={"Host": host}).status_code == 200


def test_extra_host_names_from_the_environment(client, monkeypatch):
    monkeypatch.setenv("GPIO_APP_ALLOWED_HOSTS", "dashboard.example:8080, other.example")
    assert client.get("/api/values", headers={"Host": "dashboard.example:8001"}).status_code == 200
    assert client.get("/api/values", headers={"Host": "other.example"}).status_code == 200


def test_security_headers(client):
    response = client.get("/")
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Content-Security-Policy"] == "frame-ancestors 'none'"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["Referrer-Policy"] == "same-origin"


def test_switching_endpoints_send_no_cors_header(client, add_device):
    device = add_device("gpioout", {"pin": 11}).get_json()["id"]
    response = client.post(f"/api/devices/{device}/run", json={"state": "on"})
    assert "Access-Control-Allow-Origin" not in response.headers
