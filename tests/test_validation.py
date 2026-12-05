# Copyright (C) 2026 thr-developer
# SPDX-License-Identifier: GPL-3.0-only
"""Eingabeprüfung: runner.py, Geräte-API (doppelt belegte Pins), Timer, Einstellungen."""
import json
import math
import re

import pytest

import config_manager
import devices
import runner
import settings
import timers
from runner import ApiError
from sensors import get_sensor

PIN = {"type": "integer", "gpio": True, "static": True, "label": "Pin"}


# ---------------------------------------------------------------- runner.check_value

@pytest.mark.parametrize("attr, value, expected", [
    ({"type": "integer", "label": "Zahl"}, "42", 42),
    ({"type": "integer", "label": "Zahl"}, 7, 7),
    ({"type": "float", "label": "Wert"}, "2.5", 2.5),
    ({"type": "integer", "label": "Zahl", "default": 30}, None, 30),
    ({"type": "integer", "label": "Zahl", "default": 30}, "", 30),
    ({"type": "integer", "label": "Zahl", "min": 0, "max": 10}, "10", 10),
    ({"type": "array", "label": "Wahl", "values": ["a", "b"]}, "b", "b"),
    ({"type": "array", "label": "Wahl", "values": ["a", "b"], "default": "a"}, None, "a"),
    ({"type": "string", "label": "Text"}, "ttyUSB0", "ttyUSB0"),
    ({"type": "string", "label": "Text"}, "28-0000abc.1:x", "28-0000abc.1:x"),
    ({"type": "string", "label": "Text", "optional": True}, "", None),
    ({"type": "string", "label": "Text", "optional": True}, None, None),
])
def test_check_value_accepts(attr, value, expected):
    assert runner.check_value("feld", attr, value) == expected


@pytest.mark.parametrize("attr, value, message", [
    ({"type": "integer", "label": "Zahl"}, None, "Zahl fehlt"),
    ({"type": "integer", "label": "Zahl"}, "", "Zahl fehlt"),
    ({"type": "integer", "label": "Zahl"}, "abc", "Zahl ist keine Zahl"),
    ({"type": "integer", "label": "Zahl"}, "1.5", "Zahl ist keine Zahl"),
    ({"type": "integer", "label": "Zahl"}, [1], "Zahl ist keine Zahl"),
    ({"type": "float", "label": "Wert"}, "nan", "Wert ist keine Zahl"),
    ({"type": "float", "label": "Wert"}, "inf", "Wert ist keine Zahl"),
    ({"type": "float", "label": "Wert"}, "-inf", "Wert ist keine Zahl"),
    ({"type": "float", "label": "Wert"}, math.nan, "Wert ist keine Zahl"),
    ({"type": "integer", "label": "Zahl", "min": 0, "max": 10}, "11", "Zahl liegt außerhalb des erlaubten Bereichs"),
    ({"type": "integer", "label": "Zahl", "min": 0, "max": 10}, "-1", "Zahl liegt außerhalb des erlaubten Bereichs"),
    ({"type": "array", "label": "Wahl", "values": ["a", "b"]}, "c", "Wahl: ungültige Auswahl"),
    ({"type": "string", "label": "Text"}, "zwei Worte", "Text: nur Buchstaben, Ziffern und _ . : - erlaubt"),
    ({"type": "string", "label": "Text"}, "../etc/passwd", "Text: nur Buchstaben, Ziffern und _ . : - erlaubt"),
    ({"type": "string", "label": "Text"}, "a;rm", "Text: nur Buchstaben, Ziffern und _ . : - erlaubt"),
    ({"type": "string", "label": "Text"}, "x" * 65, "Text: nur Buchstaben, Ziffern und _ . : - erlaubt"),
    ({"type": "string", "label": "Text"}, 5, "Text: nur Buchstaben, Ziffern und _ . : - erlaubt"),
])
def test_check_value_rejects(attr, value, message):
    with pytest.raises(ApiError) as error:
        runner.check_value("feld", attr, value)
    assert error.value.message == message
    assert error.value.status == 400


@pytest.mark.parametrize("pin", [11, 40, "11"])
def test_usable_pin(pin):
    assert runner.check_value("pin", PIN, pin) == int(pin)


@pytest.mark.parametrize("pin", [1, 2, 6, 9, 17, 27, 28, 0, 41, -3])
def test_power_ground_reserved_and_unknown_pins_are_rejected(pin):
    with pytest.raises(ApiError, match=f"Pin {pin} ist kein nutzbarer GPIO-Pin"):
        runner.check_value("pin", PIN, pin)


def test_pin_outside_the_allowed_list():
    attr = dict(PIN, pins=[11, 13])
    with pytest.raises(ApiError, match="Pin: Pin 12 ist nicht zulässig"):
        runner.check_value("pin", attr, 12)


def test_pins_depend_on_the_connection():
    attr = get_sensor("mhz19c")["attributes"]["pin"]
    assert runner.check_value("pin", attr, 10, {"connection": "uart"}) == 10
    with pytest.raises(ApiError, match="ist nicht zulässig"):
        runner.check_value("pin", attr, 11, {"connection": "uart"})
    assert runner.check_value("pin", attr, 11, {"connection": "pwm"}) == 11


def test_one_wire_pin_is_not_allowed_while_the_overlay_uses_it(tree):
    # w1-gpio auf GPIO 4 (Pin 7): drei 32-Bit-Werte, der mittlere ist die GPIO-Nummer
    node = tree / "onewire@0"
    node.mkdir()
    (node / "gpios").write_bytes((1).to_bytes(4, "big") + (4).to_bytes(4, "big") + (0).to_bytes(4, "big"))
    attr = get_sensor("gpioout")["attributes"]["pin"]
    with pytest.raises(ApiError, match="Pin 7 ist nicht zulässig"):
        runner.check_value("pin", attr, 7)


def test_board_specific_choice(board):
    attr = get_sensor("mhz19c")["attributes"]["connection"]
    board("other")
    with pytest.raises(ApiError, match="auf diesem Modell nicht möglich"):
        runner.check_value("connection", attr, "uart_7_29")
    board("pi4")
    assert runner.check_value("connection", attr, "uart_7_29") == "uart_7_29"


# ---------------------------------------------------------------- Argumente für die Skripte

def test_script_args_use_bcm_numbers_and_skip_settings():
    sensor = get_sensor("gpioout")
    # Pin 11 ist GPIO 17; "start" und "ms" sind keine Argumente
    assert runner.script_args(sensor, {"pin": 11, "start": "1", "state": "on", "ms": 500}) == ["17", "on"]


def test_script_args_leave_inactive_fields_empty():
    sensor = get_sensor("mhz19c")
    assert runner.script_args(sensor, {"connection": "uart", "pin": 10, "pin2": 8}) == ["uart", "15", "14", "", ""]
    assert runner.script_args(sensor, {"connection": "pwm", "pin": 12, "pin2": 8}) == ["pwm", "18", "", "5000", ""]
    assert runner.script_args(sensor, {"connection": "usb", "device": "ttyUSB0"}) == ["usb", "", "", "", "ttyUSB0"]


def test_script_args_check_every_value():
    with pytest.raises(ApiError, match="USB-Gerät: nur Buchstaben"):
        runner.script_args(get_sensor("mhz19c"), {"connection": "usb", "device": "$(reboot)"})


def test_script_must_stay_inside_the_project():
    with pytest.raises(ApiError) as error:
        runner.script_path({"script": "../outside.py"})
    assert error.value.status == 500


# ---------------------------------------------------------------- Geräte anlegen und ändern

def config():
    return config_manager.load_config()


def test_add_output(client, add_device):
    response = add_device("gpioout", {"pin": 11}, label="Lampe")
    assert response.status_code == 201
    task = config()["tasks"][0]
    assert task["id"] == response.get_json()["id"]
    assert task["sensorId"] == "gpioout"
    assert task["label"] == "Lampe"
    assert task["attributes"]["pin"] == {"type": "integer", "value": "11"}
    assert task["attributes"]["start"] == {"type": "array", "value": "0"}     # Vorgabe aus sensors.json


@pytest.mark.parametrize("second", [
    ("gpioout", {"pin": 11}),
    ("gpioin", {"pin": 11}),
    ("dht22", {"pin": 11}),
])
def test_pin_in_use_is_rejected(client, add_device, second):
    assert add_device("gpioout", {"pin": 11}).status_code == 201
    response = add_device(*second)
    assert response.status_code == 409
    assert response.get_json()["error"] == "Pin 11 ist schon belegt"
    assert len(config()["tasks"]) == 1


def test_uart_pins_of_a_sensor_count_as_used(client, add_device):
    assert add_device("mhz19c", {"connection": "uart", "pin": 10, "pin2": 8}).status_code == 201
    for pin in (8, 10):
        response = add_device("gpioin", {"pin": pin})
        assert response.status_code == 409
        assert response.get_json()["error"] == f"Pin {pin} ist schon belegt"


def test_second_sensor_on_the_same_uart_is_rejected(client, add_device):
    assert add_device("mhz19c", {"connection": "uart", "pin": 10, "pin2": 8}).status_code == 201
    response = add_device("mhz19c", {"connection": "uart", "pin": 10, "pin2": 8})
    assert response.status_code == 409


def test_pins_of_one_device_must_differ():
    sensor = {"attributes": {"pin": dict(PIN), "pin2": dict(PIN, label="Pin 2")}}
    with pytest.raises(ApiError, match="Die Pins müssen verschieden sein"):
        devices._checked_values(sensor, {"pin": 11, "pin2": 11})


def test_editing_keeps_the_own_pin_and_rejects_foreign_pins(client, add_device):
    first = add_device("gpioout", {"pin": 11}).get_json()["id"]
    add_device("gpioout", {"pin": 13})
    assert client.put(f"/api/devices/{first}", json={"values": {"pin": 11}, "label": "Neu"}).status_code == 200
    response = client.put(f"/api/devices/{first}", json={"values": {"pin": 13}})
    assert response.status_code == 409
    assert response.get_json()["error"] == "Pin 13 ist schon belegt"
    assert client.put(f"/api/devices/{first}", json={"values": {"pin": 15}}).status_code == 200
    pins = sorted(int(t["attributes"]["pin"]["value"]) for t in config()["tasks"])
    assert pins == [13, 15]


def test_removed_device_frees_its_pin(client, add_device):
    device = add_device("gpioout", {"pin": 11}).get_json()["id"]
    assert client.delete(f"/api/devices/{device}").status_code == 200
    assert add_device("gpioin", {"pin": 11}).status_code == 201
    assert client.delete("/api/devices/unbekannt").status_code == 404


@pytest.mark.parametrize("sensor_id, values, message", [
    ("gpioout", {}, "Pin fehlt"),
    ("gpioout", {"pin": "elf"}, "Pin ist keine Zahl"),
    ("gpioout", {"pin": 27}, "Pin 27 ist kein nutzbarer GPIO-Pin"),
    ("gpioout", {"pin": 11, "start": "2"}, "Startwert: ungültige Auswahl"),
    ("gpioin", {"pin": 11, "debounce": 5000}, "Entprellzeit (ms) liegt außerhalb des erlaubten Bereichs"),
    ("gpioin", {"pin": 11, "mode": "egal"}, "Modus: ungültige Auswahl"),
    ("gpioin", {"pin": 11, "target": "gibtsnicht"}, "Ausgang zum Schalten nicht gefunden"),
    ("mhz19c", {"connection": "uart", "pin": 11, "pin2": 8}, "RX-Pin (an TX des Sensors): Pin 11 ist nicht zulässig"),
    ("mhz19c", {"connection": "usb", "device": "../../dev/sda"}, "USB-Gerät: nur Buchstaben, Ziffern und _ . : - erlaubt"),
    ("mhz19c", {"connection": "usb"}, "USB-Gerät fehlt"),
    ("unbekannt", {"pin": 11}, "Unbekannter Gerätetyp"),
])
def test_invalid_devices_are_rejected(client, add_device, sensor_id, values, message):
    response = add_device(sensor_id, values)
    assert response.status_code == 400
    assert response.get_json()["error"] == message
    assert config()["tasks"] == []


def test_input_can_switch_an_existing_output(client, add_device):
    output = add_device("gpioout", {"pin": 11}).get_json()["id"]
    assert add_device("gpioin", {"pin": 13, "target": output}).status_code == 201


def test_values_must_be_an_object(client):
    response = client.post("/api/devices", json={"sensorId": "gpioout", "values": [11]})
    assert response.status_code == 400
    assert response.get_json()["error"] == "values muss ein Objekt sein"


def test_json_is_required(client):
    response = client.post("/api/devices", data={"sensorId": "gpioout", "values": "{}"})
    assert response.status_code == 415
    assert client.post("/api/devices", data="[]", content_type="application/json").status_code == 400


def test_limit_per_pi(client, add_device, catalog):
    catalog(lambda types: types["gpioout"].update(max=1))
    assert add_device("gpioout", {"pin": 11}).status_code == 201
    response = add_device("gpioout", {"pin": 13})
    assert response.status_code == 409
    assert response.get_json()["error"] == "GPIO Out: höchstens 1 je Raspberry Pi"


def test_device_without_pins_only_once(client, add_device):
    assert add_device("ds18b20", {"address": "28-0000000001"}).status_code == 201
    response = add_device("ds18b20", {"address": "28-0000000001"})
    assert response.status_code == 409
    assert add_device("ds18b20", {"address": "28-0000000002"}).status_code == 201


def test_dht22_pin_goes_through_the_helper_not_into_config_txt(client, add_device, system, isolated):
    assert add_device("dht22", {"pin": 7}).status_code == 201
    helper = [c for c in system.calls if "add" in c]
    assert helper == [["sudo", "-n", "/usr/local/sbin/pi-gpio-dashboard-dht-overlay", "add", "4"]]
    assert not (isolated / "boot" / "config.txt").exists()


def test_uart_is_requested_once(client, add_device, system, isolated):
    (isolated / "boot" / "config.txt").write_text("enable_uart=1\n", encoding="utf-8")
    assert add_device("mhz19c", {"connection": "uart", "pin": 10, "pin2": 8}).status_code == 201
    assert not [c for c in system.calls if "config-add" in c]


def test_broken_configuration_is_never_replaced(client, add_device, isolated):
    path = isolated / "state" / "configuration.json"
    path.write_text("{kaputt", encoding="utf-8")
    response = add_device("gpioout", {"pin": 11})
    assert response.status_code == 500
    assert path.read_text(encoding="utf-8") == "{kaputt"


def test_old_save_endpoint_checks_the_format(client):
    assert client.post("/configuration/save", json={"tasks": "nein"}).status_code == 400
    assert client.post("/configuration/save", json=[]).status_code == 400
    assert client.post("/configuration/save", json={"tasks": []}).status_code == 200


# ---------------------------------------------------------------- Schalten

@pytest.fixture
def output(client, add_device):
    return add_device("gpioout", {"pin": 11}).get_json()["id"]


def test_switch_via_post(client, output, system):
    response = client.post(f"/api/devices/{output}/run", json={"state": "on"})
    assert response.status_code == 200
    assert response.get_json()["data"] == {"state": "on"}
    assert ["pinctrl", "set", "17", "op", "dh"] in system.commands("pinctrl")
    assert client.post(f"/api/devices/{output}/run", json={"state": "status"}).get_json()["data"] == {"state": "on"}


@pytest.mark.parametrize("query", ["?state=on", "?state=off", ""])
def test_switching_via_get_is_refused(client, output, system, query):
    response = client.get(f"/api/devices/{output}/run{query}")
    assert response.status_code == 405
    assert not [c for c in system.commands("pinctrl") if c[1] == "set"]


def test_reading_via_get_is_allowed(client, output, system):
    response = client.get(f"/api/devices/{output}/run?state=status")
    assert response.status_code == 200
    assert response.get_json()["data"] == {"state": "unset"}
    assert not [c for c in system.commands("pinctrl") if c[1] == "set"]


def test_link_previews_trigger_nothing(client, output, system):
    response = client.get(f"/api/devices/{output}/run?state=status", headers={"Sec-Purpose": "prefetch"})
    assert response.status_code == 405
    assert system.commands("pinctrl") == []


def test_invalid_state_is_rejected(client, output, system):
    response = client.post(f"/api/devices/{output}/run", json={"state": "an"})
    assert response.status_code == 400
    assert response.get_json()["error"] == "Zustand: ungültige Auswahl"
    assert system.commands("pinctrl") == []


@pytest.mark.parametrize("ms", [5, 86400001, "lang", 1.5, True])
def test_timer_duration_is_checked(client, output, system, ms):
    response = client.post(f"/api/devices/{output}/run", json={"state": "on", "ms": ms})
    assert response.status_code == 400
    assert system.commands("pinctrl") == []


def test_timer_runs_in_the_server(client, output):
    response = client.post(f"/api/devices/{output}/run", json={"state": "on", "ms": 60000})
    assert response.status_code == 200
    assert 0 < response.get_json()["remaining_ms"] <= 60000
    assert client.post(f"/api/devices/{output}/run", json={"state": "off"}).status_code == 200
    assert timers.remaining_ms(output) is None


@pytest.mark.parametrize("value, expected", [(None, None), ("", None), (0, None), (10, 10), ("250", 250)])
def test_check_ms_accepts(value, expected):
    attr = get_sensor("gpioout")["attributes"]["ms"]
    assert timers.check_ms(attr, value) == expected


def test_stored_duration_is_checked(client, output):
    assert client.put(f"/api/devices/{output}/duration", json={"ms": 1000}).status_code == 200
    assert client.put(f"/api/devices/{output}/duration", json={"ms": 1}).status_code == 400
    assert config()["tasks"][0]["controls"] == {"ms": 1000}


def test_old_endpoint_switches_only_configured_outputs_and_only_via_post(client, output, system):
    assert client.get("/sensor/gpioout/11?state=on").status_code == 405
    assert client.post("/sensor/gpioout/13?state=on").status_code == 404
    assert client.post("/sensor/gpioout/11?state=on").status_code == 200
    assert ["pinctrl", "set", "17", "op", "dh"] in system.commands("pinctrl")


def test_reboot_needs_confirmation(client, system):
    assert client.post("/api/system/reboot", json={}).status_code == 400
    assert client.post("/api/system/reboot", json={"confirm": "yes"}).status_code == 400
    assert not [c for c in system.calls if "reboot" in c]
    assert client.post("/api/system/reboot", json={"confirm": True}).status_code == 202
    assert ["sudo", "-n", "/usr/bin/systemctl", "reboot"] in system.calls


# ---------------------------------------------------------------- Verlauf und Werte lesen

@pytest.mark.parametrize("hours", ["abc", "0", "-1", str(24 * 730 + 1)])
def test_history_hours_are_checked(client, output, database, hours):
    assert client.get(f"/api/devices/{output}/history?hours={hours}").status_code == 400


def test_unknown_value_field(client, output):
    assert client.get(f"/api/devices/{output}/value/gibtsnicht").status_code == 404


# ---------------------------------------------------------------- Einstellungen: MQTT und Port

def mqtt(**changes):
    return settings.checked_mqtt(changes, settings.mqtt_defaults())


def test_valid_mqtt_settings():
    s = mqtt(enabled=True, host="homeassistant.local", port="1883", qos=1, interval=60, topicPrefix="pi/zero")
    assert (s["host"], s["port"], s["qos"], s["interval"], s["topicPrefix"]) == ("homeassistant.local", 1883, 1, 60, "pi/zero")


@pytest.mark.parametrize("changes, message", [
    ({"host": "zwei worte"}, "Broker ungültig"),
    ({"host": "-start"}, "Broker ungültig"),
    ({"clientId": "a b"}, "Client-ID ungültig"),
    ({"topicPrefix": "/oben"}, "Topic-Präfix ungültig"),
    ({"topicPrefix": "pi/#"}, "Topic-Präfix ungültig"),
    ({"discoveryPrefix": "home+"}, "Discovery-Präfix ungültig"),
    ({"port": 0}, "Port muss zwischen 1 und 65535 liegen"),
    ({"port": "x"}, "Port ist keine Zahl"),
    ({"qos": 3}, "QoS muss zwischen 0 und 2 liegen"),
    ({"interval": 5}, "Intervall muss zwischen 10 und 3600 liegen"),
    ({"caFile": "/etc/../etc/ssl/ca.pem"}, "CA-Datei nicht gefunden"),
    ({"caFile": "relativ.pem"}, "CA-Datei nicht gefunden"),
    ({"enabled": True, "host": ""}, "Broker fehlt"),
])
def test_invalid_mqtt_settings(changes, message):
    with pytest.raises(settings.Invalid, match=re.escape(message)):
        mqtt(**changes)


def test_mqtt_password_is_never_sent_back(client, monkeypatch):
    import mqtt_bridge
    monkeypatch.setattr(mqtt_bridge, "restart", lambda: None)
    response = client.put("/api/settings/mqtt", json={"host": "broker", "username": "pi", "password": "geheim123"})
    assert response.status_code == 200
    assert "geheim123" not in response.get_data(as_text=True)
    shown = client.get("/api/settings/mqtt").get_json()
    assert "geheim123" not in json.dumps(shown)
    assert client.put("/api/settings/mqtt", json={"port": 0}).status_code == 400


@pytest.fixture
def ports(monkeypatch):
    monkeypatch.setattr(settings, "port_in_use", lambda port: port == 8002)


@pytest.mark.parametrize("body, status", [
    ({"port": 8001}, 400),                          # ohne Bestätigung
    ({"port": 1234, "confirm": True}, 400),         # nicht in der Liste
    ({"port": "abc", "confirm": True}, 400),
    ({"port": 80, "confirm": True}, 409),           # schon eingestellt
    ({"port": 8002, "confirm": True}, 409),         # belegt
])
def test_port_choice_is_checked(client, ports, system, body, status):
    assert client.post("/api/settings/port", json=body).status_code == status
    assert system.calls == []


def test_port_change_uses_the_helper(client, ports, system):
    response = client.post("/api/settings/port", json={"port": 8001, "confirm": True})
    assert response.status_code == 202
    assert system.calls == [["sudo", "-n", "/usr/local/sbin/pi-gpio-dashboard-port", "8001"]]


def test_port_helper_errors_are_reported(client, ports, system):
    system.handlers.append(lambda cmd: system.result(cmd, returncode=4))
    response = client.post("/api/settings/port", json={"port": 8001, "confirm": True})
    assert response.status_code == 409
    assert response.get_json()["error"] == "Der Port ist belegt, bitte einen anderen wählen"
