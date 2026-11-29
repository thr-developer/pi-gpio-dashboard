// Copyright (C) 2026 thr-developer
// SPDX-License-Identifier: GPL-3.0-only
"use strict";
// Einstellungen: Passwort, API-Schlüssel, MQTT / Home Assistant. Geprüft wird im Backend (auth.py, settings.py).

const passwordSet = document.body.dataset.password === "yes";

function pwInput(autocomplete) {
    return el("input", { type: "password", autocomplete, minLength: 8 });
}

function row(label, input) {
    return el("label", {}, label, input);
}

// ---------------------------------------------------------------- Passwort

// Das Dashboard merkt sich "Warnband verbergen" pro Browser (dashboard.js), hier lässt es sich zurücknehmen.
function showWarningLink() {
    const link = el("button", { type: "button", className: "quiet small", textContent: t("Warnband wieder anzeigen") });
    link.onclick = () => {
        try { localStorage.removeItem("pgd-hide-no-password"); } catch { /* nichts gemerkt */ }
        ui.toast(t("Das Warnband erscheint wieder im Dashboard"), { type: "ok" });
    };
    return link;
}

function passwordForm() {
    const box = $("passwordBox");
    const error = el("p", { className: "error", hidden: true });
    const fail = (e) => { error.replaceChildren(withCommands(e.message)); error.hidden = false; };
    const neu = pwInput("new-password");
    const again = pwInput("new-password");
    const check = () => {
        if (neu.value !== again.value) throw new Error(t("Die Passwörter stimmen nicht überein"));
    };
    if (!passwordSet) {
        const code = el("input", { type: "text", autocomplete: "one-time-code" });
        const save = el("button", { type: "submit", textContent: t("Passwort festlegen") });
        const form = el("form", { className: "form" },
            el("p", { className: "stateLine bad", textContent: t("Kein Passwort gesetzt – jeder im Netz kann alles steuern.") }),
            showWarningLink(),
            el("p", { className: "hint", textContent: t("Den Einrichtungscode zeigt install.sh am Ende an.") }),
            el("div", { className: "grid2" }, row(t("Einrichtungscode"), code), row(t("Neues Passwort (mindestens 8 Zeichen)"), neu),
                row(t("Passwort wiederholen"), again)), save, error);
        form.onsubmit = (ev) => {
            ev.preventDefault();
            run(save, async () => {
                check();
                await call("/api/auth/password", "POST", { setupCode: code.value, new: neu.value });
                location.reload();
            }).catch(fail);
        };
        box.replaceChildren(form);
        return;
    }
    const old = pwInput("current-password");
    const change = el("button", { type: "submit", textContent: t("Passwort ändern") });
    const clear = el("button", { type: "button", className: "danger", textContent: t("Passwort entfernen (leer)") });
    const logout = el("button", { type: "button", textContent: t("Abmelden") });
    const form = el("form", { className: "form" }, el("p", { className: "stateLine ok", textContent: t("✓ Passwort gesetzt") }),
        el("div", { className: "grid2" }, row(t("Aktuelles Passwort"), old), row(t("Neues Passwort (mindestens 8 Zeichen)"), neu),
            row(t("Passwort wiederholen"), again)),
        el("div", { className: "btnRow" }, change, clear, logout), error);
    form.onsubmit = (ev) => {
        ev.preventDefault();
        run(change, async () => {
            check();
            await call("/api/auth/password", "POST", { old: old.value, new: neu.value });
            location.reload();
        });
    };
    clear.onclick = async () => {
        if (!await ui.confirm(t("Ohne Passwort kann jeder im Netz alles steuern."), { title: t("Passwort entfernen?"), okText: t("Entfernen"), danger: true })) return;
        run(clear, async () => {
            await call("/api/auth/password", "POST", { old: old.value, new: "" });
            location.reload();
        });
    };
    logout.onclick = () => run(logout, async () => { await call("/api/auth/logout", "POST", {}); location.href = "/login"; });
    box.replaceChildren(form);
}

// ---------------------------------------------------------------- Zustand im Kopf eines Bereichs

function setBadge(badge, ok, text) {
    badge.hidden = false;
    badge.className = `foldState ${ok ? "ok" : "bad"}`;
    badge.textContent = text;
}

// ---------------------------------------------------------------- API-Schlüssel

function copyButton(text) {
    const button = el("button", { type: "button", textContent: t("Kopieren") });
    button.onclick = async () => {
        try {
            await navigator.clipboard.writeText(text);
            ui.toast(t("Kopiert"), { type: "ok" });
        } catch {
            ui.toast(t("Kopieren nicht möglich, bitte markieren"), { type: "error" });
        }
    };
    return button;
}

// Vorgabe für den Namen eines Schlüssels, wie im Backend (auth.default_key_label): homeassistant - TT.MM.JJJJ HH:MM
function defaultKeyLabel(date = new Date()) {
    const two = (n) => String(n).padStart(2, "0");
    return `homeassistant - ${two(date.getDate())}.${two(date.getMonth() + 1)}.${date.getFullYear()} ${two(date.getHours())}:${two(date.getMinutes())}`;
}

async function showKeys() {
    const state = await call("/api/auth/status");
    const keys = state.keys || [];
    setBadge($("keyBadge"), keys.length > 0, keys.length ? t("✓ eingerichtet") : t("nicht eingerichtet"));
    $("keyBox").replaceChildren(keys.length ? el("ul", { className: "keyList" }, ...keys.map((k) => {
        const renew = el("button", { type: "button", textContent: t("Neu erzeugen") });
        const remove = el("button", { type: "button", className: "quiet", textContent: t("Löschen") });
        renew.onclick = () => run(renew, async () => {
            await call(`/api/auth/keys/${encodeURIComponent(k.id)}`, "DELETE");
            await createKey(k.label);
        });
        remove.onclick = async () => {
            if (!await ui.confirm(t("Geräte mit diesem Schlüssel kommen danach nicht mehr herein."), { title: t("Schlüssel löschen?"), okText: t("Löschen"), danger: true })) return;
            run(remove, async () => { await call(`/api/auth/keys/${encodeURIComponent(k.id)}`, "DELETE"); await showKeys(); });
        };
        const when = k.created ? new Date(k.created * 1000).toLocaleDateString(LANG) : "";
        // Ältere Schlüssel ohne Namen: Anzeige wie die heutige Vorgabe, gespeichert bleibt nichts anderes
        const name = k.label || (k.created ? defaultKeyLabel(new Date(k.created * 1000)) : "homeassistant");
        return el("li", {}, el("span", { textContent: `${name} · ${when}` }), el("span", { className: "btnRow" }, renew, remove));
    })) : el("p", { className: "hint", textContent: t("Noch kein API-Schlüssel.") }));
}

async function createKey(label) {
    const made = await call("/api/auth/keys", "POST", { label });
    $("keyShown").hidden = false;
    $("keyShown").replaceChildren(el("p", { className: "hint", textContent: t("Nur jetzt sichtbar, bitte kopieren:") }),
        el("div", { className: "btnRow" }, el("code", { textContent: made.key }), copyButton(made.key)));
    haExample(made.key);
    await showKeys();
}

function haExample(key) {
    const host = document.body.dataset.host;
    $("haExample").textContent = [
        "# configuration.yaml",
        "rest_command:",
        "  pi_ausgang_an:",
        `    url: "http://${host}/api/devices/<Geräte-ID>/run"`,
        "    method: POST",
        "    headers:",
        `      Authorization: "Bearer ${key || "<Schlüssel>"}"`,
        "    content_type: \"application/json\"",
        "    payload: '{\"state\": \"on\"}'",
        "",
        "sensor:",
        "  - platform: rest",
        "    name: Pi CO2",
        `    resource: "http://${host}/api/devices/<Geräte-ID>/value/co2?format=text"`,
        "    headers:",
        `      Authorization: "Bearer ${key || "<Schlüssel>"}"`,
        "    unit_of_measurement: ppm",
        "",
        "# Einfacher: MQTT mit Discovery (unten), dann erscheinen alle Geräte von selbst.",
    ].join("\n");
}

$("keyLabel").placeholder = defaultKeyLabel();
$("keyCreate").onclick = () => run($("keyCreate"), () => createKey($("keyLabel").value));

// ---------------------------------------------------------------- MQTT
// Geführte Einrichtung in drei Schritten, jeder zeigt nur, was gerade nötig ist:
// 1. Broker finden, 2. Anmelden (testet, speichert, schaltet ein). Danach eine Zustandsansicht ohne Schrittzahl.
// Die erscheint nur, wenn die Einrichtung einmal geklappt hat (setupDone). Alles Übrige unter „Erweitert“.

const STATES = { off: "aus", connecting: "verbinde …", connected: "verbunden", disconnected: "getrennt", error: "Fehler" };
const mqtt = { settings: null, status: null, step: 1 };

function statusText(st) {
    return t(STATES[st.state] || st.state) + (st.message && st.state !== "connected" ? ` – ${st.message}` : "");
}

function statusClass(st) {
    return st.state === "connected" ? "ok" : st.state === "error" || st.state === "disconnected" ? "bad" : "";
}

function stepHead(number, title, text) {
    return [
        el("p", { className: "stepCount", textContent: t("Schritt {0} von 2", number) }),
        el("h3", { className: "stepTitle", textContent: title }),
        el("p", { className: "stepText", textContent: text }),
    ];
}

function field(label, input, hint) {
    return el("label", { className: "stepField" }, el("span", { textContent: label }), input,
        hint ? el("small", { className: "meta", textContent: hint }) : "");
}

function messageLine() {
    const line = el("p", { className: "stepMessage", role: "status" });
    return {
        line,
        set(text, kind = "") {
            line.className = `stepMessage ${kind}`;
            line.replaceChildren(withCommands(text));
        },
    };
}

// Wie run(), aber der Fehler steht im Schritt statt in einer Meldung, die verschwindet.
async function busy(button, msg, action) {
    button.disabled = true;
    try {
        await action();
    } catch (e) {
        msg.set(e.message, "error");
    } finally {
        button.disabled = false;
    }
}

// Prüfung über /api/settings/mqtt/test, Erweitert-Werte zählen mit.
function testBody(extra) {
    return Object.assign(readForm(), extra);
}

function mqttBadge() {
    const s = mqtt.settings, st = mqtt.status || {};
    if (s.enabled) setBadge($("mqttBadge"), st.state === "connected", st.state === "connected" ? t("✓ verbunden") : t(STATES[st.state] || st.state));
    else setBadge($("mqttBadge"), false, s.setupDone ? t("ausgeschaltet") : t("nicht eingerichtet"));
}

function renderMqtt() {
    mqttBadge();
    const box = $("mqttWizard");
    const s = mqtt.settings;
    if (mqtt.step === 1) {
        const host = el("input", { value: s.host || "homeassistant.local", autocomplete: "off", spellcheck: false });
        const next = el("button", { type: "submit", className: "primary", textContent: t("Weiter") });
        const msg = messageLine();
        const form = el("form", { className: "step" },
            ...stepHead(1, t("Broker finden"), t("Der Broker ist Mosquitto in Home Assistant. Meist passt homeassistant.local, sonst die IP-Adresse von Home Assistant.")),
            field(t("Adresse von Home Assistant"), host),
            el("div", { className: "stepButtons" }, next), msg.line);
        form.onsubmit = (ev) => {
            ev.preventDefault();
            const value = host.value.trim();
            if (!value) { msg.set(t("Bitte eine Adresse eingeben"), "error"); return; }
            msg.set(t("Suche den Broker …"));
            busy(next, msg, async () => {
                const result = await call("/api/settings/mqtt/test", "POST", testBody({ host: value, username: "", password: "" }));
                if (!result.reached) {
                    msg.set(t("Unter {0} antwortet kein Broker. Läuft in Home Assistant das Add-on „Mosquitto broker“? Adresse prüfen.", value), "error");
                    return;
                }
                mqtt.settings = Object.assign({}, s, { host: value });
                mqtt.step = 2;
                renderMqtt();
            });
        };
        box.replaceChildren(form);
        host.focus();
        return;
    }
    if (mqtt.step === 2) {
        const user = el("input", { value: s.username || "pi-gpio", autocomplete: "off", spellcheck: false });
        const pass = el("input", { type: "password", autocomplete: "new-password",
            placeholder: s.passwordSet ? t("gesetzt – leer lassen zum Behalten") : "" });
        const back = el("button", { type: "button", className: "quiet", textContent: t("Zurück") });
        const connect = el("button", { type: "submit", className: "primary", textContent: t("Verbinden") });
        const msg = messageLine();
        const form = el("form", { className: "step" },
            ...stepHead(2, t("Anmelden"), t("In Home Assistant unter Einstellungen → Personen → Benutzer einen eigenen Benutzer für den Pi anlegen. Hier denselben Namen und dasselbe Passwort eintragen.")),
            el("p", { className: "meta", textContent: t("Broker: {0}", s.host) }),
            el("div", { className: "grid2" }, field(t("Benutzer"), user), field(t("Passwort"), pass)),
            el("div", { className: "stepButtons" }, back, connect), msg.line);
        back.onclick = () => { mqtt.step = 1; renderMqtt(); };
        form.onsubmit = (ev) => {
            ev.preventDefault();
            const body = testBody({ host: s.host, username: user.value.trim(), password: pass.value });
            msg.set(t("Verbinde …"));
            busy(connect, msg, async () => {
                const result = await call("/api/settings/mqtt/test", "POST", body);
                if (!result.ok) {
                    msg.set(result.reached ? t("Home Assistant lehnt die Anmeldung ab. Benutzer und Passwort prüfen.") : result.message, "error");
                    return;
                }
                const data = await call("/api/settings/mqtt", "PUT", Object.assign(body, { enabled: true, setupDone: true }));
                applyMqtt(data);
                mqtt.step = 3;
                renderMqtt();
                watchStatus();
            });
        };
        box.replaceChildren(form);
        (s.passwordSet ? user : pass).focus();
        return;
    }
    // Zustand: eingerichtet, ein- oder ausgeschaltet
    const st = mqtt.status || {};
    const on = Boolean(s.enabled);
    const state = el("strong", { className: `mqttState ${on ? statusClass(st) : ""}`, textContent: on ? statusText(st) : t("aus") });
    const change = el("button", { type: "button", className: "quiet", textContent: t("Einrichtung ändern") });
    const toggle = el("button", { type: "button", className: on ? "" : "primary", textContent: on ? t("Ausschalten") : t("Einschalten") });
    const parts = [
        el("h3", { className: "stepTitle", textContent: on ? t("Eingerichtet") : t("Ausgeschaltet") }),
        el("p", { className: "stepText", textContent: on
            ? t("Die Geräte erscheinen in Home Assistant unter Einstellungen → Geräte & Dienste → MQTT, als ein Gerät mit dem Namen dieses Pi.")
            : t("MQTT ist ausgeschaltet. Die Einrichtung bleibt gespeichert.") }),
        el("p", {}, `${t("Status:")} `, state),
        el("p", { className: "meta", textContent: t("Broker: {0} · Benutzer: {1}", `${s.host}:${s.port}`, s.username || "–") }),
    ];
    if (on && st.last) parts.push(el("p", { className: "meta", textContent: t("letzte Nachricht {0}: {1}", new Date(st.last.ts).toLocaleTimeString(LANG), st.last.topic) }));
    parts.push(el("div", { className: "stepButtons" }, change, toggle));
    change.onclick = () => { mqtt.step = 1; renderMqtt(); };
    toggle.onclick = () => run(toggle, async () => {
        applyMqtt(await call("/api/settings/mqtt", "PUT", { enabled: !on }));
        renderMqtt();
        if (!on) watchStatus();
    });
    box.replaceChildren(el("div", { className: "step" }, ...parts));
}

// Nach dem Einschalten ein paar Sekunden mitlesen, bis die Verbindung steht oder scheitert.
let watching = null;
function watchStatus(tries = 10) {
    clearTimeout(watching);
    watching = setTimeout(async () => {
        try {
            mqtt.status = await call("/api/settings/mqtt/status");
        } catch {
            return;
        }
        if (mqtt.step === 3) renderMqtt();
        if (mqtt.status.state === "connecting" && tries > 1) watchStatus(tries - 1);
    }, 1500);
}

function applyMqtt(data) {
    mqtt.settings = data.settings;
    mqtt.status = data.status;
    fillForm(data.settings);
}

function fillForm(s) {
    const form = $("mqttForm");
    for (const input of form.elements) {
        if (!input.name || input.name === "passwordClear") continue;
        if (input.type === "checkbox") input.checked = Boolean(s[input.name]);
        else if (s[input.name] !== undefined) input.value = s[input.name];
    }
    form.elements.passwordClear.checked = false;
}

function readForm() {
    const out = {};
    for (const input of $("mqttForm").elements) {
        if (!input.name) continue;
        out[input.name] = input.type === "checkbox" ? input.checked : input.value;
    }
    return out;
}

async function loadMqtt() {
    applyMqtt(await call("/api/settings/mqtt"));
    mqtt.step = mqtt.settings.setupDone || mqtt.settings.enabled ? 3 : 1;
    renderMqtt();
}

$("mqttForm").onsubmit = (ev) => {
    ev.preventDefault();
    const button = $("mqttForm").querySelector("button[type=submit]");
    run(button, async () => {
        applyMqtt(await call("/api/settings/mqtt", "PUT", readForm()));
        if (mqtt.step === 3) renderMqtt();
    }, t("Gespeichert"));
};

// ---------------------------------------------------------------- Port der Seite

const urlFor = (port) => `${location.protocol}//${location.hostname}${Number(port) === 80 ? "" : `:${port}`}`;

async function loadPort() {
    const data = await call("/api/settings/port");
    $("portNow").textContent = `${data.port} · ${urlFor(data.port)}`;
    $("portBadge").textContent = `${data.port} · ${urlFor(data.port)}`;
    $("portChoice").replaceChildren(...data.choices.map((c) => el("option", {
        value: c.port, disabled: c.port !== data.port && c.inUse,
        textContent: c.port === data.port ? t("{0} (aktuell)", c.port) : c.inUse ? t("{0} (belegt)", c.port) : String(c.port),
    })));
    // Vorausgewählt ist immer der aktuelle Port, wechseln geht erst nach einer anderen Wahl.
    $("portChoice").value = data.port;
    const button = $("portForm").querySelector("button");
    const sync = () => { button.disabled = !data.helper || Number($("portChoice").value) === data.port; };
    $("portChoice").onchange = sync;
    sync();
    if (!data.helper) $("portMessage").textContent = t("Hilfsskript für den Port fehlt, install.sh erneut ausführen");
}

// Erreichbar heißt: der Server antwortet überhaupt (andere Herkunft, deshalb ohne Inhalt).
async function reachable(base) {
    try {
        await fetch(`${base}/api/auth/status`, { mode: "no-cors", cache: "no-store", signal: AbortSignal.timeout(2500) });
        return true;
    } catch {
        return false;
    }
}

async function waitFor(base, seconds) {
    const end = Date.now() + seconds * 1000;
    while (Date.now() < end) {
        if (await reachable(base)) return true;
        await new Promise((r) => setTimeout(r, 1500));
    }
    return false;
}

$("portForm").onsubmit = async (ev) => {
    ev.preventDefault();
    const port = Number($("portChoice").value);
    const target = urlFor(port);
    const old = location.origin;
    if (!await ui.confirm(t("Die Seite ist danach nur noch unter {0} erreichbar. Lesezeichen und Home Assistant (REST) entsprechend anpassen.", target),
        { title: t("Port auf {0} wechseln?", port), okText: t("Port wechseln") })) return;
    const button = $("portForm").querySelector("button");
    run(button, async () => {
        await call("/api/settings/port", "POST", { port, confirm: true });
        $("portMessage").textContent = t("Wechsel läuft, warte auf {0} …", target);
        await new Promise((r) => setTimeout(r, 3000));      // der alte Dienst beendet sich erst
        if (await waitFor(target, 40)) {
            location.href = `${target}/settings#port`;
            return;
        }
        $("portMessage").textContent = t("Neuer Port nicht erreichbar, der Pi stellt den alten wieder her …");
        if (await waitFor(old, 40)) location.reload();
        else $("portMessage").textContent = t("Die Seite antwortet gerade nicht. Später {0} oder {1} versuchen.", target, old);
    });
};

passwordForm();
haExample("");
loadPort().catch((e) => ui.toast(e.message, { type: "error" }));
showKeys().catch((e) => ui.toast(e.message, { type: "error" }));
loadMqtt().catch((e) => ui.toast(e.message, { type: "error" }));
setInterval(() => {
    if (document.hidden || mqtt.step !== 3 || !mqtt.settings?.enabled) return;
    call("/api/settings/mqtt/status").then((st) => {
        const before = mqtt.status || {};
        mqtt.status = st;
        if (st.state !== before.state || st.message !== before.message || st.last?.ts !== before.last?.ts) renderMqtt();
    }).catch(() => {});
}, 5000);

// ---------------------------------------------------------------- Bereiche
// Alle Bereiche sind eingeklappt. Ein Link wie /settings#port öffnet den passenden Bereich.
function openFromHash() {
    const section = location.hash ? document.getElementById(location.hash.slice(1)) : null;
    const fold = section?.querySelector(":scope > details.fold");
    if (!fold) return;
    fold.open = true;
    section.scrollIntoView({ block: "start" });
}
window.addEventListener("hashchange", openFromHash);
openFromHash();
