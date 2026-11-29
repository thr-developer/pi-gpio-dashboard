// Copyright (C) 2026 thr-developer
// SPDX-License-Identifier: GPL-3.0-only
"use strict";
// Befehle zum Abtippen stehen nie im Fließtext, sondern in einem grauen Feld mit Kopierknopf.
// In Meldungen aus dem Backend steht ein Befehl zwischen `Backticks`, withCommands() macht daraus solche Felder.

const COPY_ICON = '<svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true" focusable="false">'
    + '<rect x="5" y="5" width="9" height="9" rx="1.5" fill="none" stroke="currentColor" stroke-width="1.5"/>'
    + '<path d="M3.5 11H3a1 1 0 0 1-1-1V3a1 1 0 0 1 1-1h7a1 1 0 0 1 1 1v.5" fill="none" stroke="currentColor" stroke-width="1.5"/></svg>';

// navigator.clipboard gibt es nur über https oder localhost, im Heimnetz läuft die Seite meist über http.
async function copyCommand(text) {
    if (window.isSecureContext && navigator.clipboard) {
        try {
            await navigator.clipboard.writeText(text);
            return true;
        } catch {
            // weiter mit dem alten Weg
        }
    }
    const area = document.createElement("textarea");
    area.value = text;
    area.setAttribute("readonly", "");
    area.style.position = "fixed";
    area.style.opacity = "0";
    document.body.append(area);
    area.select();
    let ok = false;
    try {
        ok = document.execCommand("copy");
    } catch {
        ok = false;
    }
    area.remove();
    return ok;
}

// Macht aus <div class="cmd"><code>…</code></div> ein Feld, das beim Klick den Befehl kopiert.
function enhanceCommand(box) {
    if (box.dataset.ready) return box;
    box.dataset.ready = "1";
    const code = box.querySelector("code");
    const text = code.textContent.trim();
    const label = t("Befehl kopieren");
    const button = document.createElement("button");
    Object.assign(button, { type: "button", className: "cmdCopy", title: label, innerHTML: COPY_ICON });
    button.setAttribute("aria-label", `${label}: ${text}`);
    const state = document.createElement("span");
    state.className = "cmdState";
    state.setAttribute("role", "status");
    box.append(button, state);
    let timer = null;
    const copy = async (ev) => {
        if (ev.target !== button && !button.contains(ev.target) && window.getSelection().toString()) return;   // Markieren bleibt möglich
        const ok = await copyCommand(text);
        state.textContent = ok ? t("Kopiert") : t("Kopieren nicht möglich, bitte markieren");
        box.classList.toggle("copied", ok);
        clearTimeout(timer);
        timer = setTimeout(() => { state.textContent = ""; box.classList.remove("copied"); }, 2000);
    };
    box.addEventListener("click", copy);
    return box;
}

function commandBox(text) {
    const code = document.createElement("code");
    code.textContent = text;
    const box = document.createElement("div");
    box.className = "cmd";
    box.append(code);
    return enhanceCommand(box);
}

// Text mit `Befehlen`: Teile außerhalb der Backticks als Text, Befehle als Feld.
function withCommands(text) {
    const result = document.createDocumentFragment();
    String(text ?? "").split(/`([^`]+)`/).forEach((part, i) => {
        if (i % 2) result.append(commandBox(part));
        else if (part) result.append(part);
    });
    return result;
}

// Ohne Felder, z. B. für eine kurze Statuszeile.
function withoutCommandMarks(text) {
    return String(text ?? "").replace(/`([^`]+)`/g, "$1");
}

for (const box of document.querySelectorAll(".cmd")) enhanceCommand(box);
