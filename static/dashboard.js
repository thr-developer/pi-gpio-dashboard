// Copyright (C) 2026 thr-developer
// SPDX-License-Identifier: GPL-3.0-only
"use strict";
// Baut die Oberfläche aus dem Katalog des Backends (sensors.json). Hier steht nichts
// über einzelne Sensoren: neue Typen brauchen keine Änderung an dieser Datei.

const REFRESH_MS = 5000;

// Warnband "kein Passwort": pro Browser verbergbar. Gemerkt wird, seit wann die App offen ist;
// wird ein Passwort später wieder entfernt, ändert sich der Wert und das Band erscheint erneut.
const HIDE_KEY = "pgd-hide-no-password";
(() => {
    const band = $("noPassword");
    if (!band || band.hidden) return;
    const since = document.body.dataset.openSince || "0";
    let hidden = false;
    try { hidden = localStorage.getItem(HIDE_KEY) === since; } catch { /* ohne Speicher immer sichtbar */ }
    band.hidden = hidden;
    $("hideWarning").onclick = () => {
        try { localStorage.setItem(HIDE_KEY, since); } catch { /* nur für diesen Aufruf */ }
        band.hidden = true;
    };
})();
const cards = new Map();   // Geräte-ID -> { el, signature, update }
let catalog = { types: [], pins: [], header: [], board: "" };


const devicePath = (d) => `/api/devices/${encodeURIComponent(d.id)}`;
const labelOf = (info) => info.label || info.name;

function pinLabel(pin) {
    const known = catalog.pins.find((p) => p.pin === Number(pin));
    return known ? `Pin ${known.pin} · GPIO${known.gpio}` : `Pin ${pin}`;
}

function formatValue(info, value) {
    if (value === undefined || value === null) return "–";
    if (info.labels && info.labels[value] !== undefined) return info.labels[value];
    return typeof value === "number" ? value.toLocaleString(LANG) : String(value);
}

// ---------------------------------------------------------------- Eingabefelder

function makeField(input, current) {
    let field;
    const value = current !== undefined ? current : input.default;
    const extra = [];
    if (input.gpio) {
        field = el("select", { required: true });
    } else if (input.type === "array") {
        field = el("select", {}, ...(input.values || []).map((v) =>
            el("option", { value: v, textContent: (input.labels || {})[v] || v })));
    } else if (input.type === "integer" || input.type === "float") {
        field = el("input", { type: "number", step: input.type === "integer" ? "1" : "any" });
        if (input.min !== undefined) field.min = input.min;
        if (input.max !== undefined) field.max = input.max;
    } else {
        field = el("input", { type: "text", maxLength: 128 });
        if (input.example) field.placeholder = input.example;
        if (input.suggestions) {
            // Gefundene Geräte zur Auswahl, eigene Eingabe bleibt möglich
            const list = el("datalist", { id: `list-${input.name}-${Math.random().toString(36).slice(2)}` },
                ...input.suggestions.map((s) => el("option", { value: s })));
            field.setAttribute("list", list.id);
            extra.push(list);
        }
    }
    if (input.gpio) field.dataset.pin = value === undefined ? "" : value;
    else if (value !== undefined) field.value = value;
    if (!input.optional && field.tagName === "INPUT") field.required = true;
    const caption = document.createTextNode(labelOf(input));
    return { name: input.name, gpio: input.gpio, pins: input.pins, input, caption, field, row: el("label", {}, caption, field, ...extra) };
}

// Regeln aus dem Katalog: "when" blendet Felder aus, "pinsBy" und "labelBy" hängen vom Wert eines anderen Feldes ab.
function rule(map, values) {
    const [other, table] = Object.entries(map || {})[0] || [];
    return other === undefined ? undefined : table[values[other]];
}

function applyRules(fields) {
    const values = Object.fromEntries(fields.map((f) => [f.name, f.field.value]));
    for (const f of fields) {
        const active = Object.entries(f.input.when || {}).every(([other, wanted]) => wanted.map(String).includes(String(values[other])));
        f.active = active;
        f.row.hidden = !active;
        f.field.disabled = !active;
        if (f.input.pinsBy) f.pins = rule(f.input.pinsBy, values) || [];
        if (f.input.labelBy) f.caption.textContent = rule(f.input.labelBy, values) || labelOf(f.input);
    }
}

function setupForm(fields, ownId) {
    applyRules(fields);
    fillPins(fields, ownId);
    for (const f of fields.filter((x) => !x.gpio)) {
        f.field.addEventListener("change", () => { applyRules(fields); fillPins(fields, ownId); });
    }
}

const activeFields = (fields) => fields.filter((f) => f.active !== false);

// Beschriftung eines Feldes bei den Werten eines Geräts (labelBy)
const labelFor = (input, values) => (input.labelBy && rule(input.labelBy, values)) || labelOf(input);

let usedPins = new Map();   // Geräte-ID -> belegte Pins

// Bietet nur freie Pins an: nicht von anderen Geräten und nicht im selben Formular belegt.
function fillPins(fields, ownId) {
    const pinFields = activeFields(fields).filter((f) => f.gpio);
    const selects = pinFields.map((f) => f.field);
    const allowed = pinFields.map((f) => f.pins);
    const taken = new Set();
    for (const [id, pins] of usedPins) if (id !== ownId) pins.forEach((p) => taken.add(p));
    const free = catalog.pins.map((p) => p.pin).filter((p) => !taken.has(p));
    const wanted = selects.map((s) => Number(s.value || s.dataset.pin));
    const chosen = [];
    const freeFor = allowed.map((a) => free.filter((p) => !a || a.includes(p)));
    selects.forEach((s, i) => {
        const later = wanted.slice(i + 1);
        let pin = freeFor[i].includes(wanted[i]) && !chosen.includes(wanted[i]) ? wanted[i] : undefined;
        if (pin === undefined) {
            const rest = freeFor[i].filter((p) => !chosen.includes(p));
            pin = rest.find((p) => !later.includes(p)) ?? rest[0];
        }
        chosen.push(pin);
    });
    selects.forEach((s, i) => {
        const options = freeFor[i].filter((p) => p === chosen[i] || !chosen.includes(p));
        if (chosen[i] === undefined) {
            s.replaceChildren(el("option", { value: "", textContent: t("Kein zulässiger Pin frei") }));
        } else {
            s.replaceChildren(...options.map((p) => el("option", { value: p, textContent: pinLabel(p) })));
            s.value = chosen[i];
        }
        s.onchange = () => fillPins(fields, ownId);
    });
}

function readFields(fields) {
    return Object.fromEntries(activeFields(fields).map((f) => [f.name, f.field.value]));
}

// ---------------------------------------------------------------- Karten

// Symbole nach ihrem Namen im Katalog, unabhängig vom Gerätetyp.
const ICONS = {
    thermometer: "M10 4a2 2 0 0 1 4 0v9.5a4.5 4.5 0 1 1-4 0zM12 9v8",
    cloud: "M7 18a4 4 0 0 1-.5-8 6 6 0 0 1 11.4 1.6A3.3 3.3 0 0 1 17 18z",
    probe: "M4 20l5-5M8 12l4 4M10.5 13.5l7-7a2.1 2.1 0 0 1 3 3l-7 7z",
    input: "M3 12h11M10 8l4 4-4 4M15 4h4a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1h-4",
    switch: "M8 7h8a5 5 0 0 1 0 10H8A5 5 0 0 1 8 7zM16 12h.01M13 12a3 3 0 1 0 6 0 3 3 0 1 0-6 0",
    edit: "M4 20h4L19 9l-4-4L4 16zM13 7l4 4",
    trash: "M5 7h14M10 7V4h4v3M7 7l1 13h8l1-13",
    refresh: "M20 11a8 8 0 1 0-2 6M20 5v6h-6",
    chip: "M8 8h8v8H8zM10 4v4M14 4v4M10 16v4M14 16v4M4 10h4M4 14h4M16 10h4M16 14h4",
};

function icon(name) {
    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("aria-hidden", "true");
    const path = document.createElementNS(ns, "path");
    path.setAttribute("d", ICONS[name] || ICONS.chip);
    svg.append(path);
    return svg;
}

function iconButton(name, label, onclick) {
    const button = el("button", { type: "button", className: "iconBtn", onclick }, icon(name));
    button.setAttribute("aria-label", label);
    ui.tip(button, label);
    return button;
}

// Schalter und Timer, gesteuert über "widget" im Katalog. Andere Bedienelemente bekommen Schaltflächen.
function controlArea(device) {
    const box = el("div", { className: "controls" });
    const main = device.controls.find((c) => c.type === "array");
    const timer = device.controls.find((c) => c.widget === "timer");
    const others = device.controls.filter((c) => c !== main && c !== timer).map((c) => makeField(c));
    others.forEach((f) => box.append(f.row));
    const send = (button, extra, okText) => {
        button.setAttribute("aria-busy", "true");
        return run(button, () => {
            for (const f of others) {
                if (!f.field.checkValidity()) throw new Error(t("{0}: ungültiger Wert", f.row.firstChild.textContent));
            }
            return call(`${devicePath(device)}/run`, "POST", { ...readFields(others), ...extra });
        }, okText).finally(() => button.removeAttribute("aria-busy"));
    };
    const text = (value) => (main.labels || {})[value] || value;
    let update = () => {};
    let duration = null;
    let toggle = null;
    if (main && main.widget === "switch") {
        const knob = el("button", { type: "button", className: "switch" }, el("span", { className: "knob" }));
        knob.setAttribute("role", "switch");
        knob.setAttribute("aria-label", device.name);
        knob.onclick = () => {
            const next = knob.getAttribute("aria-checked") === "true" ? main.off : main.on;
            const extra = next === main.on && duration ? duration.value() : {};
            if (!extra) return;
            send(knob, { [main.name]: next, ...extra }, `${device.name}: ${text(next)}`);
        };
        toggle = knob;
        update = (current) => knob.setAttribute("aria-checked", String(current === main.on));
        if (timer) {
            duration = timerArea(device, timer);
            box.append(duration.el);
        }
    } else {
        const buttons = el("div", { className: "actions" });
        for (const value of main ? main.values || [] : [null]) {
            const b = el("button", { type: "button", className: main ? "" : "primary", textContent: main ? text(value) : t("Ausführen") });
            b.onclick = () => send(b, main ? { [main.name]: value } : {}, t("Ausgeführt"));
            buttons.append(b);
        }
        if (device.type !== "sensor") box.append(buttons);
    }
    const read = main && main.widget === "switch" ? { [main.name]: main.read } : device.type === "sensor" ? {} : null;
    return { box, update, toggle, duration, read: read && ((button) => send(button, read, device.type === "sensor" ? t("Gemessen") : t("Zustand gelesen"))) };
}

// Dauer in Millisekunden für das Einschalten oben. Leer heißt dauerhaft. Sie wird je Gerät gespeichert.
function timerArea(device, timer) {
    // step "any": 10, 11, … sind erlaubt, ganze Zahlen prüft valid().
    const input = el("input", { type: "number", min: timer.min, max: timer.max, step: "any", inputMode: "numeric", placeholder: t("dauerhaft") });
    const valid = () => input.checkValidity() && (input.value === "" || Number.isInteger(Number(input.value)));
    const complain = () => ui.toast(t("Bitte eine ganze Zahl von {0} bis {1} eingeben oder leer lassen.",
        timer.min.toLocaleString(LANG), timer.max.toLocaleString(LANG)), { type: "error" });
    let dirty = false;      // noch nicht gespeicherte Eingabe nicht überschreiben
    input.oninput = () => { dirty = true; };
    input.onchange = async () => {
        if (!valid()) return complain();
        const sent = input.value;
        try {
            await call(`${devicePath(device)}/duration`, "PUT", { [timer.name]: sent === "" ? null : Number(sent) });
            ui.toast(t("Gespeichert"), { type: "ok" });
            if (input.value === sent) dirty = false;
        } catch (e) {
            ui.toast(e.message, { type: "error" });
        }
    };
    const left = el("p", { className: "meta", hidden: true });
    let end = null;
    let clock = null;
    const tick = () => {
        const ms = end === null ? 0 : end - performance.now();
        left.hidden = end === null;
        left.textContent = end === null ? "" : t("Noch {0}", formatLeft(Math.max(0, ms)));
        if (end !== null && ms > 0 && left.isConnected) return;
        const ran = clock !== null;
        clearInterval(clock);
        clock = null;
        if (ran && end !== null && left.isConnected) setTimeout(refresh, 400);
    };
    return {
        el: el("details", { className: "timer" }, el("summary", { textContent: t("Timer") }), el("label", {}, labelOf(timer), input)),
        left,
        value() {
            if (!valid()) return complain(), null;
            return input.value === "" ? {} : { [timer.name]: Number(input.value) };
        },
        update(d) {
            const stored = d.stored?.[timer.name];
            if (!dirty && document.activeElement !== input) input.value = stored ?? "";
            end = d.remainingMs === null || d.remainingMs === undefined ? null : performance.now() + d.remainingMs;
            tick();
            if (end !== null && clock === null && d.remainingMs > 0) clock = setInterval(tick, 100);
        },
    };
}

function formatLeft(ms) {
    if (ms < 60000) return `${(ms / 1000).toLocaleString(LANG, { minimumFractionDigits: 1, maximumFractionDigits: 1 })} s`;
    const s = Math.ceil(ms / 1000);
    const two = (n) => String(n).padStart(2, "0");
    return `${Math.floor(s / 3600)}:${two(Math.floor(s / 60) % 60)}:${two(s % 60)} h`;
}

function editDialog(device) {
    const label = el("input", { type: "text", maxLength: 60, value: device.label || "" });
    const fields = device.settings.map((s) => makeField(s, device.values[s.name]));
    setupForm(fields, device.id);
    const error = el("p", { className: "error", hidden: true });
    const formId = `edit-${device.id}`;
    const form = el("form", { className: "form", id: formId }, el("label", {}, t("Name (optional)"), label), ...fields.map((f) => f.row));
    const save = el("button", { type: "submit", textContent: t("Speichern") });
    save.setAttribute("form", formId);
    const cancel = el("button", { type: "button", textContent: t("Abbrechen") });
    cancel.dataset.bsDismiss = "modal";
    const dialog = ui.modal({ title: t("{0} bearbeiten", device.name), body: [form, error], footer: [cancel, save] });
    dialog.element.addEventListener("shown.bs.modal", () => label.focus());
    form.onsubmit = async (ev) => {
        ev.preventDefault();
        try {
            await call(devicePath(device), "PUT", { label: label.value, values: readFields(fields) });
            dialog.close();
            ui.toast(t("Gespeichert"), { type: "ok" });
            refresh();
        } catch (e) {
            error.textContent = e.message;
            error.hidden = false;
        }
    };
}

function rebootNote(device) {
    const button = el("button", { type: "button", textContent: t("Jetzt neu starten") });
    button.onclick = async () => {
        if (!await ui.confirm(t("Alle Ausgänge bekommen danach ihren Startwert. Die Seite ist etwa zwei Minuten nicht erreichbar."),
            { title: t("Raspberry Pi neu starten?"), okText: t("Neu starten"), danger: true })) return;
        run(button, () => call("/api/system/reboot", "POST", { confirm: true }), t("Der Pi startet neu …"));
    };
    return el("div", { className: "notice", hidden: !device.needsReboot }, el("p", { textContent: t("Wird nach dem nächsten Neustart aktiv.") }), button);
}

// Selbsttest aus dem Backend: Zustand auf der Karte, Prüfschritte zum Aufklappen.
function diagnosisArea(device) {
    const status = el("p", { className: "meta" });
    const steps = el("ul", { className: "checks" });
    const button = el("button", { type: "button", textContent: t("Selbsttest") });
    button.onclick = () => run(button, () => call(`${devicePath(device)}/diagnose`, "POST", {}));
    const box = el("div", { className: "diag" }, el("div", { className: "diagHead" }, status, button),
        el("details", {}, el("summary", { textContent: t("Prüfschritte") }), steps));
    let shown = null;
    return {
        box,
        update(d) {
            const diag = d.diagnosis;
            if (!diag) {
                status.className = "meta";
                status.textContent = t("Noch kein Selbsttest");
                steps.replaceChildren();
                return;
            }
            if (shown === diag.ts) return;
            shown = diag.ts;
            const when = new Date(diag.ts).toLocaleTimeString(LANG);
            status.className = diag.ok ? "meta ok" : "error";
            status.textContent = diag.ok ? t("Selbsttest bestanden ({0})", when) : t("Selbsttest: {0} ({1})", withoutCommandMarks(diag.message), when);
            steps.replaceChildren(...(diag.checks || []).map((c) =>
                el("li", { className: c.ok ? "ok" : "bad" }, `${c.ok ? "✓" : "✗"} `, withCommands(c.message))));
        },
    };
}

function makeCard(device) {
    const values = el("div", { className: "values" });
    const error = el("p", { className: "error", hidden: true });
    const time = el("p", { className: "meta" });
    const pinText = device.settings
        .filter((s) => s.gpio && device.values[s.name] !== undefined)
        .map((s) => (labelOf(s) === "Pin" ? "" : `${labelFor(s, device.values).split(" (")[0]}: `) + pinLabel(device.values[s.name])).join(", ");
    const extra = device.settings
        .filter((s) => !s.gpio && device.values[s.name] !== undefined)
        .map((s) => `${labelOf(s)}: ${(s.labels || {})[device.values[s.name]] || device.values[s.name]}`).join(", ");
    const tools = el("div", { className: "tools" });
    if (device.known) tools.append(iconButton("edit", t("Bearbeiten"), () => editDialog(device)));
    const remove = iconButton("trash", t("Entfernen"), async () => {
        if (await ui.confirm(t("„{0}“ aus der Liste entfernen? Der Verlauf bleibt gespeichert.", device.name), { title: t("Gerät entfernen?"), okText: t("Entfernen"), danger: true })) {
            run(remove, () => call(devicePath(device), "DELETE"), t("Entfernt"));
        }
    });
    tools.append(remove);
    const head = el("header", { className: "cardHead" },
        el("div", {}, el("h3", { textContent: device.name }), el("p", { className: "meta", textContent: pinText || extra })), tools);
    const node = el("article", { className: "card" }, head,
        el("p", { className: "error", hidden: !device.pinProblem, textContent: device.pinProblem ? t("{0}. Bitte bearbeiten.", device.pinProblem) : "" }),
        rebootNote(device));

    let controls = null;
    const diag = device.diagnose ? diagnosisArea(device) : null;
    if (device.known) {
        controls = controlArea(device);
        const state = el("div", { className: "stateRow" }, values);
        if (controls.toggle) state.append(controls.toggle);
        if (controls.read) state.append(iconButton("refresh", device.type === "sensor" && !device.returns.some((r) => r.active) ? t("Jetzt messen") : t("Zustand lesen"), (ev) => controls.read(ev.currentTarget)));
        node.append(state, error, time);
        if (diag) node.append(diag.box);
        if (controls.duration) node.append(controls.duration.left);
        if (pinText && extra) node.append(el("p", { className: "meta", textContent: extra }));
        node.append(controls.box);
        if (device.type === "sensor") node.append(historyArea(device));
        node.append(apiArea(device));
    } else {
        node.append(values, el("p", { className: "error", textContent: t("Typ „{0}“ steht nicht in sensors.json", device.sensorId) }));
    }

    return {
        el: node,
        update(d) {
            const last = d.last || {};
            const switcher = (d.controls || []).find((c) => c.widget === "switch");
            values.replaceChildren(...d.returns.flatMap((info) => {
                const value = last.data ? last.data[info.name] : undefined;
                if (info.optional && value === undefined) return [];
                if (info.active) {      // Eingang: Zustand groß wie beim Ausgang, aktiv hervorgehoben
                    const cls = value === undefined ? "unknown" : info.active.includes(value) ? "on" : "idle";
                    return el("p", { className: `state ${cls}`, textContent: value === undefined ? t("Unbekannt") : formatValue(info, value) });
                }
                if (switcher && info.name === switcher.name) {
                    const known = value !== undefined;
                    return el("p", { className: `state ${value === switcher.on ? "on" : value === switcher.off ? "off" : "unknown"}`, textContent: known ? formatValue(info, value) : t("Unbekannt") });
                }
                const unit = value !== undefined && info.unit ? ` ${info.unit}` : "";
                const row = el("p", { className: "value" }, `${formatValue(info, value)}${unit} `,
                    el("small", { textContent: labelOf(info) }));
                if (last.warning === "warning" || last.warning === "critical") row.classList.add(last.warning);
                return row;
            }));
            error.hidden = !last.error;
            error.textContent = last.error ? t("Letzter Versuch fehlgeschlagen: {0}", last.error) : "";
            time.textContent = last.ts ? t("Stand {0}", new Date(last.ts).toLocaleTimeString(LANG)) : t("Noch kein Wert seit dem Start");
            controls?.duration?.update(d);
            diag?.update(d);
            if (controls) controls.update(last.data && switcher ? last.data[switcher.name] : undefined);
        },
    };
}

// ---------------------------------------------------------------- Verlauf

function chart(points, info) {
    const data = points.map(([t, v]) => [t, v[info.name]]).filter(([, v]) => typeof v === "number");
    if (data.length < 2) return el("p", { className: "meta", textContent: t("{0}: zu wenige Werte", labelOf(info)) });
    const W = 300, H = 80;
    const ts = data.map((d) => d[0]), vs = data.map((d) => d[1]);
    const t0 = ts[0], t1 = ts[ts.length - 1], lo = Math.min(...vs), hi = Math.max(...vs);
    const x = (t) => ((t - t0) / (t1 - t0 || 1)) * W;
    const y = (v) => H - 4 - ((v - lo) / (hi - lo || 1)) * (H - 8);
    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
    svg.setAttribute("preserveAspectRatio", "none");
    svg.setAttribute("role", "img");
    const unit = info.unit ? ` ${info.unit}` : "";
    const text = t("{0}: {1} bis {2}", labelOf(info), lo.toLocaleString(LANG), hi.toLocaleString(LANG) + unit);
    svg.setAttribute("aria-label", text);
    const line = document.createElementNS(ns, "polyline");
    line.setAttribute("points", data.map(([t, v]) => `${x(t).toFixed(1)},${y(v).toFixed(1)}`).join(" "));
    svg.append(line);
    const clock = (t) => new Date(t).toLocaleString(LANG, { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
    return el("figure", {}, el("figcaption", { className: "meta", textContent: text }), svg,
        el("p", { className: "meta ends" }, el("span", { textContent: clock(t0) }), el("span", { textContent: clock(t1) })));
}

function historyArea(device) {
    const content = el("div");
    const range = el("select", {}, ...[["24", t("24 Stunden")], ["168", t("7 Tage")], ["720", t("30 Tage")], ["8760", t("1 Jahr")]]
        .map(([v, t]) => el("option", { value: v, textContent: t })));
    range.setAttribute("aria-label", t("Zeitraum"));
    const details = el("details", {}, el("summary", { textContent: t("Verlauf") }), range, content);
    const load = async () => {
        content.textContent = t("Lade …");
        try {
            const { points } = await call(`${devicePath(device)}/history?hours=${range.value}`);
            content.replaceChildren(...device.returns.filter((info) => info.type !== "string").map((info) => chart(points, info)));
        } catch (e) {
            content.textContent = e.message;
        }
    };
    details.ontoggle = () => { if (details.open) load(); };
    range.onchange = load;
    return details;
}

// ---------------------------------------------------------------- Schnittstellen

function copyText(text) {
    const area = el("textarea", { value: text });   // navigator.clipboard gibt es nur über https
    document.body.append(area);
    area.select();
    const ok = document.execCommand("copy");
    area.remove();
    return ok;
}

function apiArea(device) {
    const list = el("ul", { className: "apis" });
    for (const a of device.apis) {
        const url = location.origin + a.path;
        const body = JSON.stringify(a.body || {});
        const text = a.method === "POST"
            ? `curl -X POST -H "Content-Type: application/json" -d "${body.replaceAll('"', '\\"')}" "${url}"`
            : url;
        // Adressen, die etwas auslösen, sind bewusst keine Links.
        const target = a.action
            ? el("code", { textContent: a.method === "POST" ? `${a.path}  ${body}` : a.path })
            : el("a", { href: url, target: "_blank", rel: "noopener", textContent: a.path });
        const copy = el("button", { type: "button", className: "quiet", textContent: t("Kopieren") });
        copy.setAttribute("aria-label", t("Adresse kopieren: {0}", a.title));
        copy.onclick = () => {
            copy.textContent = copyText(text) ? t("Kopiert") : t("Nicht möglich");
            setTimeout(() => { copy.textContent = t("Kopieren"); }, 1500);
        };
        list.append(el("li", {}, el("small", { textContent: `${a.method} · ${a.title}` }), el("span", {}, target, copy)));
    }
    const hint = device.type === "sensor" ? "" : t("Achtung: Wer eine GET-Adresse mit „run“ aufruft, schaltet sofort. Nicht in Chats verschicken.");
    return el("details", {}, el("summary", { textContent: t("JSON-Schnittstellen") }),
        el("p", { className: "meta", textContent: hint }), list);
}

// ---------------------------------------------------------------- Liste

function render(devices) {
    const seen = new Set();
    for (const d of devices) {
        seen.add(d.id);
        const signature = JSON.stringify([d.name, d.label, d.values, d.known, d.type, d.settings, d.controls, d.returns, d.apis, d.pinProblem, d.needsReboot]);
        let card = cards.get(d.id);
        if (!card || card.signature !== signature) {
            const fresh = makeCard(d);
            fresh.signature = signature;
            if (card && card.box === boxFor(d)) card.el.replaceWith(fresh.el);
            else { if (card) card.el.remove(); boxFor(d).append(fresh.el); }
            fresh.box = boxFor(d);
            cards.set(d.id, fresh);
            card = fresh;
        }
        card.update(d);
    }
    for (const [id, card] of cards) {
        if (!seen.has(id)) { card.el.remove(); cards.delete(id); }
    }
    for (const id of ["outputs", "sensors"]) {
        const box = $(id);
        box.querySelector(".empty")?.remove();
        if (!box.querySelector("article")) {
            box.append(el("p", { className: "hint empty", textContent: t("Noch nichts eingerichtet.") }));
        }
    }
}

const boxFor = (d) => $(d.known && d.type !== "sensor" ? "outputs" : "sensors");

// Beim Laden der Seite den Zustand jedes Ausgangs einmal lesen. Das schaltet nichts.
const stateRead = new Set();
async function readOutputs(devices) {
    for (const d of devices) {
        const main = (d.controls || []).find((c) => c.widget === "switch");
        if (!main || stateRead.has(d.id)) continue;
        stateRead.add(d.id);
        // Ein Fehler steht danach auf der Karte.
        await call(`${devicePath(d)}/run`, "POST", { [main.name]: main.read }).catch(() => {});
        refresh();
    }
}

// Einmal je Gerät ohne Ergebnis den Selbsttest anstoßen, nacheinander. Das schaltet nichts.
const diagnosed = new Set();
async function diagnoseNew(devices) {
    for (const d of devices) {
        if (!d.diagnose || d.diagnosis || diagnosed.has(d.id)) continue;
        diagnosed.add(d.id);
        await call(`${devicePath(d)}/diagnose`, "POST", {}).catch(() => {});
        refresh();
    }
}

let refreshing = false;
async function refresh() {
    if (refreshing) return;
    refreshing = true;
    try {
        const { devices, version } = await call("/api/devices");
        // Neuer Stand auf dem Pi: Seite selbst neu laden, aber nicht mitten in einer Eingabe.
        const busy = document.querySelector(".modal") || document.activeElement?.matches("input:not([type=radio]), select");
        if (version !== document.body.dataset.version && !busy) { location.reload(); return; }
        const pins = new Map(devices.map((d) => [d.id, d.pins]));
        const counts = {};
        for (const d of devices) counts[d.sensorId] = (counts[d.sensorId] || 0) + 1;
        if (JSON.stringify(counts) !== JSON.stringify(typeCounts)) {
            typeCounts = counts;
            renderTiles();
        }
        const changed = JSON.stringify([...pins]) !== JSON.stringify([...usedPins]);
        usedPins = pins;
        pinDevices = new Map(devices.flatMap((d) => d.pins.map((p) => [p, d])));
        const owners = new Map(devices.flatMap((d) => d.pins.map((p) => [p, d.name])));
        if (JSON.stringify([...owners]) !== JSON.stringify([...pinOwners])) {
            pinOwners = owners;
            renderPinPlan();
        }
        render(devices);
        readOutputs(devices);
        diagnoseNew(devices);
        if (changed) fillPins(addFields);
        const s = await call("/system/status").catch(() => null);
        $("status").textContent = s ? t("Verbunden · CPU {0} °C", s.cpu_temp.toLocaleString(LANG)) : t("Verbunden");
    } catch (e) {
        $("status").textContent = t("Keine Verbindung zum Pi");
    } finally {
        refreshing = false;
    }
}

// ---------------------------------------------------------------- Pinplan

const PIN_KINDS = [["3v3", t("3,3 V")], ["5v", t("5 V")], ["gnd", t("Masse")], ["i2c", "I²C"], ["uart", "UART"],
    ["spi", "SPI"], ["id", "ID-EEPROM"], ["gpio", "GPIO"]];
let pinOwners = new Map();   // Pin -> Gerätename
let pinDevices = new Map();  // Pin -> Gerät

function pinText(p) {
    const gpio = p.gpio === null ? "" : `GPIO${p.gpio}`;
    return [gpio, p.name].filter(Boolean).join(" · ");
}

function takePin(pin) {
    const target = activeFields(addFields).find((f) => f.gpio && (!f.pins || f.pins.includes(pin)));
    if (!target) {
        return ui.toast(addFields.some((f) => f.gpio) ? t("Pin {0} ist für diesen Typ nicht zulässig.", pin) : t("Dieser Typ braucht keinen Pin."), { type: "error" });
    }
    target.field.value = pin;
    fillPins(addFields);
    ui.toast(t("Pin {0} übernommen", pin), { type: "ok" });
    $("addForm").scrollIntoView({ block: "center" });
    target.field.focus({ preventScroll: true });
}

const pinTitle = (p) => `Pin ${p.pin}${p.gpio === null ? ` · ${p.name}` : ` · GPIO ${p.gpio}`}`;

function pinFits(p) {
    return p.usable && !pinDevices.get(p.pin) && activeFields(addFields).some((f) => f.gpio && (!f.pins || f.pins.includes(p.pin)));
}

// Inhalt des Fensters am Pin. Texte zu Funktion und Besonderheiten kommen aus dem Backend.
function pinDetails(p, touch) {
    const device = pinDevices.get(p.pin);
    const box = el("div", { className: "pinInfo" }, el("p", { className: "fn", textContent: p.function }));
    if (device) {
        box.append(el("p", {}, el("strong", { textContent: t("Belegt: {0}", device.name) })));
        for (const s of device.settings.filter((x) => !x.gpio && device.values[x.name] !== undefined)) {
            box.append(el("p", { textContent: `${labelOf(s)}: ${(s.labels || {})[device.values[s.name]] || device.values[s.name]}` }));
        }
    } else {
        box.append(el("p", {}, el("strong", { textContent: p.usable ? t("Frei") : t("Nicht nutzbar") })));
    }
    for (const note of p.notes || []) box.append(el("p", { className: "meta", textContent: note }));
    if (p.usable && !device) {
        const type = catalog.types.find((t) => t.sensorId === chosenType);
        const fits = pinFits(p);
        if (type) box.append(el("p", { className: fits ? "fits" : "fitsNot", textContent: fits ? t("Für {0} zulässig", type.short) : t("Für {0} nicht zulässig", type.short) }));
        if (fits && !touch) box.append(el("p", { className: "meta", textContent: t("Klicken zum Übernehmen") }));
        if (fits && touch) {
            const take = el("button", { type: "button", className: "primary", textContent: t("Übernehmen") });
            take.onclick = () => { ui.closePopovers(); takePin(p.pin); };
            box.append(take);
        }
    }
    return box;
}

function pinParts(p) {
    const owner = pinOwners.get(p.pin);
    const free = p.usable && !owner;
    const side = p.pin % 2 ? "bottom" : "top";       // wie auf dem Zero: gerade Pins am Rand
    const state = owner ? " used" : free ? "" : " fixed";
    const text = el("div", { className: `pinText ${side} k-${p.kind}${state}` });
    const gpio = p.gpio === null ? "" : `GPIO${p.gpio}`;
    text.append(el("span", { textContent: gpio || p.name }));
    if (gpio && p.name) text.append(el("small", { textContent: p.name }));
    if (owner) text.append(el("strong", { textContent: owner.split(" (")[0] }));
    const num = el("button", { type: "button", className: `pinNum ${side} k-${p.kind}${state}`, textContent: p.pin });
    num.setAttribute("aria-label", `Pin ${p.pin}, ${p.function}, ${owner ? t("belegt: {0}", owner) : free ? t("frei") : t("nicht nutzbar")}`);
    ui.popover(num, pinTitle(p), (touch) => pinDetails(p, touch), () => { if (pinFits(p)) takePin(p.pin); });
    const column = Math.ceil(p.pin / 2);
    text.style.gridArea = `${side === "top" ? 1 : 4} / ${column}`;
    num.style.gridArea = `${side === "top" ? 2 : 3} / ${column}`;
    return [text, num];
}

function renderPinPlan() {
    $("pinBoard").textContent = catalog.board;
    ui.closePopovers();
    $("pinGrid").replaceChildren(...catalog.header.flatMap(pinParts));
    $("pinLegend").replaceChildren(
        ...PIN_KINDS.map(([kind, text]) => el("li", {}, el("span", { className: `k-${kind}` }), text)),
        el("li", {}, el("span", { className: "swatch" }), t("belegt")));
}

// ---------------------------------------------------------------- Gerät hinzufügen

let addFields = [];
let typeCounts = {};        // Gerätetyp -> Anzahl eingerichteter Geräte
let chosenType = null;

function typeBlock(type) {
    return type.max && (typeCounts[type.sensorId] || 0) >= type.max ? t("Höchstens {0} möglich", type.max) : "";
}

function renderTiles() {
    const free = catalog.types.filter((t) => !typeBlock(t));
    if (!free.some((t) => t.sensorId === chosenType)) chosenType = free.length ? free[0].sensorId : null;
    const focused = document.activeElement?.name === "addType" ? document.activeElement.value : null;
    $("addType").replaceChildren(...catalog.types.map((t) => {
        const reason = typeBlock(t);
        const radio = el("input", { type: "radio", name: "addType", value: t.sensorId, checked: t.sensorId === chosenType, disabled: Boolean(reason) });
        radio.onchange = () => { chosenType = t.sensorId; buildAddFields(); };
        return el("label", { className: reason ? "tile blocked" : "tile" }, radio, icon(t.icon),
            el("strong", { textContent: t.short }), el("span", { textContent: reason || t.summary }));
    }));
    if (focused) $("addType").querySelector(`input[value="${focused}"]`)?.focus();
    buildAddFields();
}

async function loadCatalog() {
    catalog = await call("/api/types");
    renderPinPlan();
    renderTiles();
    if (catalog.error) ui.toast(catalog.error, { type: "error" });
}

function buildAddFields() {
    const type = catalog.types.find((t) => t.sensorId === chosenType);
    addFields = type ? type.inputs.map((i) => makeField(i)) : [];
    setupForm(addFields);
    $("addFields").replaceChildren(...addFields.map((f) => f.row));
}

$("addForm").onsubmit = (ev) => {
    ev.preventDefault();
    run($("addForm").querySelector("button"), async () => {
        await call("/api/devices", "POST", {
            sensorId: chosenType, label: $("addLabel").value, values: readFields(addFields),
        });
        $("addLabel").value = "";
    }, t("Hinzugefügt"));
};

// Der Katalog und alle Texte kommen in der gewählten Sprache.
loadCatalog().catch((e) => ui.toast(e.message, { type: "error" })).finally(refresh);
setInterval(() => { if (!document.hidden) refresh(); }, REFRESH_MS);
