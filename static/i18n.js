// Copyright (C) 2026 thr-developer
// SPDX-License-Identifier: GPL-3.0-only
"use strict";
// Sprache der Oberfläche. Grundsprache im Code ist Deutsch, weitere Sprachen liegen in static/i18n/.
// Kürzel -> Name, vom Backend aus den Dateien in static/i18n/ erzeugt.
const LANGUAGES = JSON.parse(document.body.dataset.languages);
const LANGS = Object.keys(LANGUAGES);

function storedLanguage() {
    try {
        return localStorage.getItem("lang");
    } catch {
        return null;
    }
}

function browserLanguage() {
    for (const wanted of navigator.languages || [navigator.language]) {
        const short = (wanted || "").toLowerCase().split("-")[0];
        if (LANGS.includes(short)) return short;
    }
    return LANGS.includes("en") ? "en" : LANGS[0];
}

const LANG = LANGS.includes(storedLanguage()) ? storedLanguage() : browserLanguage();
let TEXTS = {};

function t(text, ...values) {
    const found = TEXTS[text] || text;
    return found.replace(/\{(\d)\}/g, (m, i) => values[i]);
}

function setLanguage(lang) {
    try {
        localStorage.setItem("lang", lang);
    } catch {
        // Ohne Speicher gilt die Wahl nur bis zum Neuladen.
    }
    location.reload();
}

function translatePage() {
    document.documentElement.lang = LANG;
    for (const node of document.querySelectorAll("[data-t]")) node.textContent = t(node.dataset.t);
    for (const node of document.querySelectorAll("[data-t-label]")) node.setAttribute("aria-label", t(node.dataset.tLabel));
    for (const node of document.querySelectorAll("[data-t-title]")) node.title = t(node.dataset.tTitle);
    const select = document.createElement("select");
    select.setAttribute("aria-label", t("Sprache"));
    for (const [code, name] of Object.entries(LANGUAGES)) select.append(new Option(name, code, code === LANG, code === LANG));
    select.onchange = () => setLanguage(select.value);
    document.getElementById("langs").replaceChildren(select);
}

async function startWithLanguage(scripts) {
    if (LANG !== "de") {
        TEXTS = await fetch(`/static/i18n/${LANG}.json?v=${document.body.dataset.version}`).then((r) => r.json()).catch(() => ({}));
    }
    translatePage();
    for (const src of scripts) {
        await new Promise((done) => {
            const script = document.createElement("script");
            Object.assign(script, { src, async: false, onload: done, onerror: done });
            document.body.append(script);
        });
    }
}
