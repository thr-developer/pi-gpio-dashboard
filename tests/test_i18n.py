# Copyright (C) 2026 thr-developer
# SPDX-License-Identifier: GPL-3.0-only
"""i18n: Deutsch und Englisch haben dieselben Schlüssel.

Deutsch ist die Grundsprache im Code, static/i18n/en.json ordnet jedem deutschen Text die englische
Übersetzung zu. Geprüft wird deshalb: Jeder deutsche Text aus Templates, JavaScript, Python und
sensors.json hat einen Eintrag in en.json, und jeder Eintrag hat dieselben Platzhalter wie sein Schlüssel.
"""
import ast
import glob
import html
import json
import os
import re

import gpio_pins
import i18n
import settings

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
with open(os.path.join(ROOT, "static", "i18n", "en.json"), encoding="utf-8") as _f:
    EN = json.load(_f)
PLACEHOLDER = re.compile(r"\{\d\}")


def is_translated(text):
    """Eintrag vorhanden (auch als Vorlage mit {0}) oder ein Text ohne Sprache wie "DHT22", "Pin", "CO₂"."""
    if i18n.translate(text, "en") != text or text in EN:
        return True
    # Produktnamen, Einheiten, Kürzel: kein Wort mit vier oder mehr Kleinbuchstaben
    return not re.search(r"[a-zäöüß]{4,}", text)


def missing(texts):
    return sorted({t for t in texts if t and t.strip() and not is_translated(t)})


# ---------------------------------------------------------------- en.json selbst

def test_english_catalog_is_valid():
    assert isinstance(EN, dict) and EN
    assert EN["_name"] == "English"
    for key, value in EN.items():
        assert isinstance(value, str) and value.strip(), f"Leere Übersetzung: {key!r}"


def test_placeholders_match():
    wrong = [k for k, v in EN.items() if sorted(PLACEHOLDER.findall(k)) != sorted(PLACEHOLDER.findall(v))]
    assert wrong == []


def test_the_check_finds_missing_texts():
    assert missing({"Völlig neuer Text", "Gerät nicht gefunden", "DHT22"}) == ["Völlig neuer Text"]


def test_no_german_file_is_needed():
    # Grundsprache ohne eigene Datei; eine de.json würde neben dem Code auseinanderlaufen
    assert not os.path.exists(os.path.join(ROOT, "static", "i18n", "de.json"))
    assert i18n.languages()[:1] == ["de"] and "en" in i18n.languages()
    assert i18n.language_names()["en"] == "English"


# ---------------------------------------------------------------- Texte der Oberfläche

def template_texts():
    found = set()
    for path in glob.glob(os.path.join(ROOT, "templates", "*.html")):
        with open(path, encoding="utf-8") as f:
            found |= {html.unescape(m) for m in re.findall(r'data-t(?:-label|-title)?="([^"]*)"', f.read())}
    return found


def javascript_texts():
    found = set()
    for path in glob.glob(os.path.join(ROOT, "static", "*.js")):
        with open(path, encoding="utf-8") as f:
            source = f.read()
        found |= {json.loads(f'"{m}"') for m in re.findall(r'\bt\("((?:[^"\\]|\\.)*)"', source)}
        found |= set(re.findall(r"\bt\('((?:[^'\\]|\\.)*)'", source))
    return found


def test_templates_are_found():
    assert len(template_texts()) > 20 and len(javascript_texts()) > 100


def test_every_template_text_is_translated():
    assert missing(template_texts()) == []


def test_every_javascript_text_is_translated():
    assert missing(javascript_texts()) == []


# ---------------------------------------------------------------- Meldungen der API

def _template(node):
    """Text eines Literals; f-Strings werden zur Vorlage mit {0}, {1}, ... wie in en.json."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        parts, index = [], 0
        for value in node.values:
            if isinstance(value, ast.Constant):
                parts.append(value.value)
            else:
                parts.append(f"{{{index}}}")
                index += 1
        return "".join(parts)
    return None


def python_messages():
    found = set()
    for path in glob.glob(os.path.join(ROOT, "*.py")):
        with open(path, encoding="utf-8") as f:
            tree = ast.parse(f.read())
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                name = getattr(node.func, "id", None) or getattr(node.func, "attr", None)
                if name in ("ApiError", "Invalid", "_deny") and node.args:
                    found.add(_template(node.args[0]))
            if isinstance(node, ast.Dict):
                for key, value in zip(node.keys, node.values):
                    if isinstance(key, ast.Constant) and key.value in ("error", "message", "title"):
                        found.add(_template(value))
    found.discard(None)
    return found


def test_python_messages_are_found():
    messages = python_messages()
    assert "Gerät nicht gefunden" in messages
    assert "Pin {0} ist schon belegt" in messages


def test_every_api_message_is_translated():
    assert missing(python_messages()) == []


def test_port_errors_are_translated():
    assert missing(settings.PORT_ERRORS.values()) == []


def test_pin_explanations_are_translated():
    texts = set()
    for pin in gpio_pins.header_layout():
        texts.add(pin["function"])
        texts.update(pin["notes"])
    assert missing(texts) == []


# ---------------------------------------------------------------- Texte aus sensors.json

def catalog_texts():
    with open(os.path.join(ROOT, "sensors.json"), encoding="utf-8") as f:
        types = json.load(f)["sensors"]
    found = set()
    for sensor in types.values():
        found.update(sensor.get(field) for field in ("name", "short", "summary"))
        for section in ("attributes", "return"):
            for attr in (sensor.get(section) or {}).values():
                found.update(attr.get(field) for field in ("label", "short"))
                found.update((attr.get("labels") or {}).values())
                for table in (attr.get("labelBy") or {}).values():
                    found.update(table.values())
    found.discard(None)
    return found


def test_every_catalog_text_is_translated():
    assert missing(catalog_texts()) == []


# ---------------------------------------------------------------- Übersetzen zur Laufzeit

def test_translate():
    assert i18n.translate("Gerät nicht gefunden", "en") == EN["Gerät nicht gefunden"]
    assert i18n.translate("Pin 11 ist schon belegt", "en") == EN["Pin {0} ist schon belegt"].replace("{0}", "11")
    assert i18n.translate("Gerät nicht gefunden", "de") == "Gerät nicht gefunden"
    assert i18n.translate("Unbekannter Text", "en") == "Unbekannter Text"


def test_api_answers_in_the_wanted_language(client):
    german = client.get("/api/devices/gibtsnicht/value", headers={"Accept-Language": "de-DE"})
    english = client.get("/api/devices/gibtsnicht/value", headers={"Accept-Language": "en-US,en;q=0.9"})
    assert german.get_json() == {"error": "Gerät nicht gefunden"}
    assert english.get_json() == {"error": EN["Gerät nicht gefunden"]}
    assert english.headers["Content-Language"] == "en"
    assert client.get("/api/devices/gibtsnicht/value?lang=de",
                      headers={"Accept-Language": "en"}).get_json() == {"error": "Gerät nicht gefunden"}


def test_own_device_names_are_not_translated(client, add_device):
    add_device("gpioout", {"pin": 11}, label="Ausgänge")       # zufällig ein Schlüssel in en.json
    devices = client.get("/api/devices", headers={"Accept-Language": "en"}).get_json()["devices"]
    assert devices[0]["name"] == "Ausgänge"
    assert devices[0]["label"] == "Ausgänge"
