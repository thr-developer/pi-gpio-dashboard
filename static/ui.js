// Copyright (C) 2026 thr-developer
// SPDX-License-Identifier: GPL-3.0-only
"use strict";
// Dialoge und kurze Meldungen auf Basis von Bootstrap (Modal, Toast).

function el(tag, props = {}, ...children) {
    const node = Object.assign(document.createElement(tag), props);
    node.append(...children);
    return node;
}

const ui = {
    // Öffnet ein Modal und liefert { element, close }. onHidden läuft, wenn es zu ist.
    modal({ title, body, footer, onHidden }) {
        const id = `modal-${Math.random().toString(36).slice(2)}`;
        const x = el("button", { type: "button", className: "btn-close" });
        x.dataset.bsDismiss = "modal";
        x.setAttribute("aria-label", t("Schließen"));
        const content = el("div", { className: "modal-content" },
            el("div", { className: "modal-header" }, el("h3", { className: "modal-title", id, textContent: title }), x),
            el("div", { className: "modal-body" }, ...body));
        if (footer) content.append(el("div", { className: "modal-footer" }, ...footer));
        const element = el("div", { className: "modal fade", tabIndex: -1 },
            el("div", { className: "modal-dialog modal-dialog-centered modal-dialog-scrollable" }, content));
        element.setAttribute("aria-labelledby", id);
        document.body.append(element);
        const modal = new bootstrap.Modal(element);
        element.addEventListener("hidden.bs.modal", () => {
            modal.dispose();
            element.remove();
            onHidden?.();
        });
        modal.show();
        return { element, close: () => modal.hide() };
    },

    // Rückfrage. Liefert true bei Bestätigung, sonst false (auch Esc und Klick daneben).
    confirm(text, { title = t("Bitte bestätigen"), okText = t("OK"), danger = false } = {}) {
        return new Promise((resolve) => {
            let answer = false;
            const yes = el("button", { type: "button", className: danger ? "danger" : "primary", textContent: okText });
            const no = el("button", { type: "button", textContent: t("Abbrechen") });
            no.dataset.bsDismiss = "modal";
            const dialog = ui.modal({ title, body: [el("p", { textContent: text })], footer: [no, yes], onHidden: () => resolve(answer) });
            yes.onclick = () => { answer = true; dialog.close(); };
            dialog.element.addEventListener("shown.bs.modal", () => no.focus());
        });
    },

    // Beschriftung für Symbolknöpfe (Maus und Tastatur), wird bei jedem Anzeigen neu angelegt.
    tip(element, text) {
        const hide = () => bootstrap.Tooltip.getInstance(element)?.dispose();
        const show = () => {
            if (element.isConnected && !bootstrap.Tooltip.getInstance(element)) {
                new bootstrap.Tooltip(element, { title: text, trigger: "manual", container: "body" }).show();
            }
        };
        element.addEventListener("mouseenter", show);
        element.addEventListener("focus", () => { if (element.matches(":focus-visible")) show(); });
        for (const event of ["mouseleave", "blur", "click"]) element.addEventListener(event, hide);
    },

    // Fenster am Element: Maus und Tastaturfokus zeigen es, am Touchscreen das Antippen.
    // content(touch) liefert frischen Inhalt, onPick läuft bei Klick (Maus) oder Enter.
    popover(element, title, content, onPick) {
        let touch = false;
        const show = (byTouch) => {
            if (element.classList.contains("popOpen")) return;
            ui.closePopovers();
            const pop = new bootstrap.Popover(element, { title, content: content(byTouch), html: true, trigger: "manual", container: "body", placement: "auto", animation: false });
            element.classList.add("popOpen");
            pop.show();
        };
        element.addEventListener("pointerdown", (ev) => { touch = ev.pointerType === "touch"; });
        element.addEventListener("keydown", () => { touch = false; });
        element.addEventListener("pointerenter", (ev) => { if (ev.pointerType === "mouse") show(false); });
        element.addEventListener("pointerleave", (ev) => { if (ev.pointerType === "mouse") ui.closePopovers(); });
        element.addEventListener("focus", () => { if (element.matches(":focus-visible")) show(false); });
        element.addEventListener("blur", () => { if (!touch) ui.closePopovers(); });
        element.addEventListener("click", () => {
            if (touch) return element.classList.contains("popOpen") ? ui.closePopovers() : show(true);
            ui.closePopovers();
            onPick();
        });
    },

    closePopovers() {
        for (const element of document.querySelectorAll(".popOpen")) {
            element.classList.remove("popOpen");
            bootstrap.Popover.getInstance(element)?.dispose();
        }
    },

    // Kurze Meldung, blendet sich aus. type: "ok", "info" oder "error" (bleibt länger).
    toast(text, { type = "info" } = {}) {
        const close = el("button", { type: "button", className: "btn-close" });
        close.dataset.bsDismiss = "toast";
        close.setAttribute("aria-label", t("Schließen"));
        const element = el("div", { className: `toast fade ${type}` }, el("div", { className: "toast-body" }, el("span", {}, withCommands(text)), close));
        element.setAttribute("role", type === "error" ? "alert" : "status");
        $("toasts").append(element);
        const toast = new bootstrap.Toast(element, { autohide: true, delay: type === "error" ? 9000 : 3500 });
        element.addEventListener("hidden.bs.toast", () => { toast.dispose(); element.remove(); });
        toast.show();
    },
};

document.addEventListener("click", (ev) => {
    if (!ev.target.closest(".popover, .popOpen")) ui.closePopovers();
});
document.addEventListener("keydown", (ev) => {
    if (ev.key === "Escape") ui.closePopovers();
});

// ---------------------------------------------------------------- Für alle Seiten
const $ = (id) => document.getElementById(id);

// Anfrage an das Backend. Das CSRF-Token steht im body der Seite, die Sitzung kennt es (auth.py).
async function call(path, method = "GET", body) {
    const options = { method, cache: "no-store", headers: { "Accept-Language": LANG, "X-CSRF-Token": document.body.dataset.csrf || "" } };
    if (body !== undefined) {
        options.headers["Content-Type"] = "application/json";
        options.body = JSON.stringify(body);
    }
    const res = await fetch(path, options);
    if (res.status === 401 && !path.startsWith("/api/auth/")) { location.href = "/login"; return new Promise(() => {}); }
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || t("Fehler {0}", res.status));
    return data;
}

// Knopf sperren, Aktion ausführen, Ergebnis melden, danach die Seite auffrischen (falls sie das kann)
async function run(button, action, okText) {
    button.disabled = true;
    try {
        await action();
        if (okText) ui.toast(okText, { type: "ok" });
    } catch (e) {
        ui.toast(e.message, { type: "error" });
    } finally {
        button.disabled = false;
        if (typeof refresh === "function") refresh();
    }
}
