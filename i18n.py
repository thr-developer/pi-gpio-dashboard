# Copyright (C) 2026 thr-developer
# SPDX-License-Identifier: GPL-3.0-only
"""Übersetzt die Antworten der API. Grundsprache ist Deutsch, static/i18n/<sprache>.json enthält
die übrigen: deutscher Text -> Übersetzung, {0}, {1} stehen für eingesetzte Werte."""
import json
import os
import re
from functools import lru_cache

from flask import request

FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "i18n")
BASE = "de"
# Nur diese Felder sind Texte für Menschen, alles andere bleibt unverändert.
TEXT_FIELDS = {"error", "message", "name", "short", "summary", "label", "title", "function", "pinProblem", "status_text"}
LIST_FIELDS = {"notes"}
MAP_FIELDS = {"labels"}


def languages():
    return [BASE] + sorted(f[:-5] for f in os.listdir(FOLDER) if f.endswith(".json") and f != f"{BASE}.json")


@lru_cache(maxsize=None)
def language_names():
    """{Kürzel: Name in der eigenen Sprache}, aus den vorhandenen Dateien."""
    names = {BASE: "Deutsch"}
    for lang in languages()[1:]:
        with open(os.path.join(FOLDER, f"{lang}.json"), encoding="utf-8") as f:
            names[lang] = json.load(f).get("_name", lang)
    return names


@lru_cache(maxsize=None)
def _catalog(lang):
    with open(os.path.join(FOLDER, f"{lang}.json"), encoding="utf-8") as f:
        texts = json.load(f)
    patterns = []
    for source, target in texts.items():
        if "{0}" in source:
            regex = re.sub(r"\\\{\d\\\}", "(.+?)", re.escape(source))
            patterns.append((re.compile(regex + r"\Z", re.S), target))
    # Längere Vorlagen zuerst, sie sind genauer.
    patterns.sort(key=lambda p: -len(p[0].pattern))
    return texts, patterns


def translate(text, lang, depth=0):
    if lang == BASE or not isinstance(text, str) or not text:
        return text
    texts, patterns = _catalog(lang)
    if text in texts:
        return texts[text]
    if depth < 3:
        for regex, target in patterns:
            match = regex.match(text)
            if match:
                parts = [translate(g, lang, depth + 1) for g in match.groups()]
                return re.sub(r"\{(\d)\}", lambda m: parts[int(m.group(1))], target)
    return text


def wanted_language():
    asked = request.args.get("lang")
    known = languages()
    if asked in known:
        return asked
    if not request.headers.get("Accept-Language"):
        return BASE
    return request.accept_languages.best_match(known) or ("en" if "en" in known else BASE)


def _walk(value, lang):
    if isinstance(value, list):
        return [_walk(v, lang) for v in value]
    if not isinstance(value, dict):
        return value
    # Eigener Name eines Geräts bleibt, wie ihn der Nutzer eingegeben hat.
    own = bool(value.get("label")) and "sensorId" in value and "values" in value
    result = {}
    for key, item in value.items():
        if key in TEXT_FIELDS and isinstance(item, str) and not (own and key in ("name", "label")):
            result[key] = translate(item, lang)
        elif key in LIST_FIELDS and isinstance(item, list):
            result[key] = [translate(v, lang) for v in item]
        elif key in MAP_FIELDS and isinstance(item, dict):
            result[key] = {k: translate(v, lang) for k, v in item.items()}
        elif key == "labelBy" and isinstance(item, dict):     # {"Feld": {Wert: Beschriftung}}
            result[key] = {k: {kk: translate(vv, lang) for kk, vv in v.items()} if isinstance(v, dict) else v
                           for k, v in item.items()}
        else:
            result[key] = _walk(item, lang)
    return result


def translate_response(response):
    """after_request: JSON-Antworten in die gewünschte Sprache, Konfiguration und Verlauf ausgenommen."""
    if not response.is_json or request.path.startswith(("/static/", "/configuration/load", "/history/", "/sensors")):
        return response
    lang = wanted_language()
    response.headers.add("Vary", "Accept-Language")
    response.headers["Content-Language"] = lang
    if lang != BASE:
        response.set_data(json.dumps(_walk(response.get_json(), lang)))
    return response
