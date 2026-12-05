# Copyright (C) 2026 thr-developer
# SPDX-License-Identifier: GPL-3.0-only
"""sensors.json: jeder Gerätetyp ist gültig, jedes Skript existiert, Pflichtfelder und Typen stimmen."""
import ast
import json
import os

import pytest

import serial_ports
import sensors
from gpio_pins import USABLE_PINS

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
with open(os.path.join(ROOT, "sensors.json"), encoding="utf-8") as _f:
    RAW = json.load(_f)
TYPES = RAW["sensors"]
IDS = sorted(TYPES)

DEVICE_KINDS = {"sensor", "out"}
ATTRIBUTE_TYPES = {"integer", "float", "string", "array"}
RETURN_TYPES = {"integer", "float", "string"}
WIDGETS = {"switch", "timer"}
SUGGESTIONS = {"serial-usb", "outputs"}
FAMILIES = {"pi4", "pi5", "other"}
TYPE_FIELDS = {"name", "short", "summary", "icon", "type", "script", "inprocess", "sensorId", "startup", "endpoint",
               "input", "max", "diagnose", "uarts", "timeout", "retries", "retry_delay", "thresholds",
               "attributes", "return"}
ATTRIBUTE_FIELDS = {"type", "gpio", "static", "argument", "pins", "overlay", "widget", "on", "off", "read", "label",
                    "labels", "short", "default", "min", "max", "optional", "example", "unit", "aliases", "when",
                    "pinsBy", "labelBy", "boards", "history", "suggest", "values"}


def attrs(sensor_id):
    return TYPES[sensor_id].get("attributes") or {}


def earlier(sensor_id, name):
    """Felder, die in sensors.json vor `name` stehen ("when" und "pinsBy" dürfen nur auf sie zeigen)."""
    names = list(attrs(sensor_id))
    return names[:names.index(name)]


def test_file_is_an_object_with_sensors():
    assert isinstance(TYPES, dict) and TYPES


def test_app_loads_the_catalog_without_error():
    sensors._stamp = None
    assert sensors.get_sensors().keys() == TYPES.keys()
    assert sensors.catalog_error() is None


@pytest.mark.parametrize("sensor_id", IDS)
def test_required_fields(sensor_id):
    sensor = TYPES[sensor_id]
    for field in ("name", "short", "summary", "icon", "type", "script", "attributes"):
        assert field in sensor, f"{sensor_id}: '{field}' fehlt"
    for field in ("name", "short", "summary", "icon", "script"):
        assert isinstance(sensor[field], str) and sensor[field].strip(), f"{sensor_id}: '{field}' leer"
    assert sensor["type"] in DEVICE_KINDS
    assert isinstance(sensor["attributes"], dict)
    assert sensor.get("sensorId", sensor_id) == sensor_id
    assert set(sensor) <= TYPE_FIELDS, f"{sensor_id}: unbekannte Felder {set(sensor) - TYPE_FIELDS}"


@pytest.mark.parametrize("sensor_id", IDS)
def test_optional_type_fields(sensor_id):
    sensor = TYPES[sensor_id]
    for field in ("inprocess", "diagnose", "input"):
        assert isinstance(sensor.get(field, False), bool)
    for field in ("max", "retries"):
        if field in sensor:
            assert isinstance(sensor[field], int) and not isinstance(sensor[field], bool) and sensor[field] >= 0
    for field in ("timeout", "retry_delay"):
        if field in sensor:
            assert isinstance(sensor[field], (int, float)) and sensor[field] > 0
    if sensor["type"] == "sensor":
        assert sensor.get("return"), f"{sensor_id}: Sensor ohne 'return'"


@pytest.mark.parametrize("sensor_id", IDS)
def test_script_exists_inside_the_project(sensor_id):
    script = os.path.normpath(os.path.join(ROOT, TYPES[sensor_id]["script"]))
    assert script.startswith(os.path.join(ROOT, "sensors") + os.sep)
    assert os.path.isfile(script), f"{sensor_id}: {script} fehlt"
    with open(script, encoding="utf-8") as f:
        source = f.read()
    ast.parse(source)
    assert source.startswith("#!/usr/bin/env python3")


@pytest.mark.parametrize("sensor_id", IDS)
def test_script_matches_the_way_it_is_called(sensor_id):
    sensor = TYPES[sensor_id]
    with open(os.path.join(ROOT, sensor["script"]), encoding="utf-8") as f:
        source = f.read()
    functions = {n.name for n in ast.walk(ast.parse(source)) if isinstance(n, ast.FunctionDef)}
    if sensor.get("inprocess"):
        assert "run" in functions, f"{sensor_id}: inprocess braucht run(args, quick)"
    else:
        # Als Programm gestartet: gibt genau ein JSON-Objekt aus, bei Fehlern {"error": ...}
        assert "print(json.dumps(" in source and '{"error": ' in source, sensor_id
    if sensor.get("diagnose"):
        assert "--diagnose" in source


@pytest.mark.parametrize("sensor_id", IDS)
def test_attribute_fields_and_types(sensor_id):
    for name, attr in attrs(sensor_id).items():
        where = f"{sensor_id}.{name}"
        assert isinstance(attr, dict), where
        assert set(attr) <= ATTRIBUTE_FIELDS, f"{where}: unbekannte Felder {set(attr) - ATTRIBUTE_FIELDS}"
        assert attr.get("type") in ATTRIBUTE_TYPES, where
        assert isinstance(attr.get("label"), str) and attr["label"], f"{where}: 'label' fehlt"
        for flag in ("gpio", "static", "argument", "optional", "history"):
            assert isinstance(attr.get(flag, True), bool), f"{where}: '{flag}' muss true/false sein"
        if attr["type"] == "array":
            values = attr.get("values")
            assert isinstance(values, list) and values, f"{where}: Auswahl ohne 'values'"
            assert all(isinstance(v, str) for v in values), f"{where}: Auswahlwerte sind Texte"
            assert len(set(values)) == len(values)
            if "default" in attr:
                assert attr["default"] in values, f"{where}: 'default' ist keine Auswahl"
            assert set(attr.get("labels", {})) <= set(values), f"{where}: 'labels' für unbekannte Werte"
        if attr["type"] in ("integer", "float"):
            number = int if attr["type"] == "integer" else (int, float)
            for field in ("min", "max", "default", "example"):
                if field in attr:
                    assert isinstance(attr[field], number) and not isinstance(attr[field], bool), f"{where}.{field}"
            if "min" in attr and "max" in attr:
                assert attr["min"] <= attr["max"], where
        if "suggest" in attr:
            assert attr["suggest"] in SUGGESTIONS, where


@pytest.mark.parametrize("sensor_id", IDS)
def test_pins(sensor_id):
    pin_fields = [n for n, a in attrs(sensor_id).items() if a.get("gpio", n in ("pin", "pin2"))]
    for name in pin_fields:
        attr = attrs(sensor_id)[name]
        where = f"{sensor_id}.{name}"
        assert attr["type"] == "integer", f"{where}: Pins sind Zahlen"
        assert attr.get("static", True), f"{where}: Pins werden beim Einrichten festgelegt"
        tables = [attr["pins"]] if "pins" in attr else []
        if "pinsBy" in attr:
            assert len(attr["pinsBy"]) == 1, where
            other, table = next(iter(attr["pinsBy"].items()))
            assert other in earlier(sensor_id, name), f"{where}: 'pinsBy' zeigt auf ein späteres Feld"
            assert set(table) <= set(attrs(sensor_id)[other].get("values", [])), where
            tables += list(table.values())
        for pins in tables:
            assert pins and len(set(pins)) == len(pins), where
            assert set(pins) <= set(USABLE_PINS), f"{where}: nicht nutzbare Pins {set(pins) - set(USABLE_PINS)}"


@pytest.mark.parametrize("sensor_id", IDS)
def test_conditions_refer_to_earlier_choices(sensor_id):
    for name, attr in attrs(sensor_id).items():
        where = f"{sensor_id}.{name}"
        for rule in ("when", "labelBy"):
            for other, wanted in (attr.get(rule) or {}).items():
                assert other in earlier(sensor_id, name), f"{where}: '{rule}' zeigt auf '{other}'"
                choices = attrs(sensor_id)[other].get("values", [])
                assert set(wanted) <= set(choices), f"{where}: '{rule}' nennt unbekannte Werte"
        for value, families in (attr.get("boards") or {}).items():
            assert value in attr.get("values", []), where
            assert set(families) <= FAMILIES, where


@pytest.mark.parametrize("sensor_id", IDS)
def test_widgets(sensor_id):
    widgets = []
    for name, attr in attrs(sensor_id).items():
        if "widget" not in attr:
            continue
        where = f"{sensor_id}.{name}"
        assert attr["widget"] in WIDGETS, where
        assert attr.get("static") is False, f"{where}: Bedienelemente sind nicht static"
        widgets.append(attr["widget"])
        if attr["widget"] == "switch":
            for field in ("on", "off", "read"):
                assert attr.get(field) in attr["values"], f"{where}: '{field}' ist keine Auswahl"
        if attr["widget"] == "timer":
            assert attr["type"] == "integer" and attr.get("argument") is False, where
            assert 1 <= attr["min"] <= attr["max"], where
    assert len(widgets) == len(set(widgets)), f"{sensor_id}: jedes Bedienelement nur einmal"
    if "timer" in widgets:
        assert "switch" in widgets, f"{sensor_id}: Timer ohne Schalter"


@pytest.mark.parametrize("sensor_id", [i for i in IDS if "startup" in TYPES[i]])
def test_startup_value(sensor_id):
    rule = TYPES[sensor_id]["startup"]
    start = attrs(sensor_id)[rule["attribute"]]
    control = attrs(sensor_id)[rule["control"]]
    assert start.get("static", True) and start.get("argument") is False
    assert set(rule["values"]) == set(start["values"])
    assert set(rule["values"].values()) <= set(control["values"])
    assert rule["read"] in control["values"]


@pytest.mark.parametrize("sensor_id", IDS)
def test_return_fields(sensor_id):
    for name, info in (TYPES[sensor_id].get("return") or {}).items():
        where = f"{sensor_id}.return.{name}"
        assert info.get("type") in RETURN_TYPES, where
        assert isinstance(info.get("label"), str) and info["label"], where
        assert isinstance(info.get("labels", {}), dict), where


@pytest.mark.parametrize("sensor_id", IDS)
def test_thresholds_name_return_fields(sensor_id):
    for field, rules in (TYPES[sensor_id].get("thresholds") or {}).items():
        assert field in TYPES[sensor_id]["return"]
        assert set(rules) <= {"warning", "critical"}


@pytest.mark.parametrize("sensor_id", [i for i in IDS if "uarts" in TYPES[i]])
def test_uart_entries_are_allowed_by_the_sudo_rule(sensor_id):
    connection = attrs(sensor_id)["connection"]
    for value, table in TYPES[sensor_id]["uarts"].items():
        assert value in connection["values"]
        assert set(table) <= FAMILIES
        for spec in table.values():
            assert serial_ports.CONFIG_ENTRY.match(spec["config"]), spec["config"]
            assert spec["device"]


@pytest.mark.parametrize("sensor_id", [i for i in IDS if "endpoint" in TYPES[i]])
def test_endpoint_placeholders_are_attributes(sensor_id):
    import re
    for name in re.findall(r"\{(\w+)\}", TYPES[sensor_id]["endpoint"]):
        assert name in attrs(sensor_id)


def test_broken_catalog_keeps_the_last_valid_state(catalog, tmp_path):
    catalog()
    assert "gpioout" in sensors.get_sensors()
    (tmp_path / "sensors.json").write_text('{"sensors": {"x": {}}}', encoding="utf-8")
    sensors._stamp = None
    assert "gpioout" in sensors.get_sensors()
    assert "'script' fehlt" in sensors.catalog_error()
