#!/bin/bash
# Copyright (C) 2026 thr-developer
# SPDX-License-Identifier: GPL-3.0-only
# Richtet pi-gpio-dashboard ein oder aktualisiert es / installs or updates pi-gpio-dashboard.
# Aufruf / usage: sudo bash install.sh [--dry-run] [--uart] [--port N] [--repo URL] [--branch NAME]
#                 [--user NAME] [--disable-broken-sources] [--reboot] [--uninstall] [--version] [--help]
#
# Das Skript geht von einem bestehenden System aus, dessen Aufbau es nicht kennt:
# - Zuerst Bestandsaufnahme und Plan, dann wird ohne Rückfrage installiert. Was schon passt, wird übersprungen.
# - Port 80, wenn frei, sonst 8000 bis 8005 (--port N legt ihn fest). Wechsel später auf der Seite Einstellungen.
# - Fremde Dienste und Pakete werden nie gestoppt, gestartet, deaktiviert oder deinstalliert.
# - config.txt nur mit --uart, Paketquellen nur mit --disable-broken-sources, Neustart nur mit --reboot.
# The script assumes an existing system it does not know. Plan first, then it installs without asking and
# skips what is already in place. Other services and packages are never touched.
{   # ganz einlesen, bevor etwas läuft (curl | bash)
set -Eeuo pipefail
export PATH=/usr/sbin:/usr/bin:/sbin:/bin DEBIAN_FRONTEND=noninteractive LC_ALL=C.UTF-8

SCRIPT_VERSION=2026.11.26          # wie die Datei VERSION / same as the file VERSION
NAME=pi-gpio-dashboard
REPO=https://github.com/thr-developer/pi-gpio-dashboard.git
BRANCH=main
APP=/opt/$NAME
CLONE=/opt/$NAME-src                    # eigener Klon, wenn neben dem Skript kein Programm liegt
STATE=/var/lib/$NAME
DEFAULTS=/etc/default/$NAME
SVC=$NAME
UNIT=/etc/systemd/system/$SVC.service
SUDOERS=/etc/sudoers.d/092-$NAME
HELPER=/usr/local/sbin/$NAME-dht-overlay
PWHELPER=/usr/local/sbin/$NAME-passwort     # Passwort zurücksetzen, Einrichtungscode
PWALIAS=/usr/local/sbin/$NAME-password      # gleiches Skript, englischer Name
PORTHELPER=/usr/local/sbin/$NAME-port       # Port wechseln (Seite Einstellungen)
PORTS="80 8000 8001 8002 8003 8004 8005"    # dieselbe Auswahl wie in der App und im Hilfsskript
SETUP_CODE=""
LOG=/var/log/$NAME-install.log
MANIFEST_DIR=/var/lib/$NAME-install     # root-eigen, siehe manifest_add
MANIFEST=$MANIFEST_DIR/manifest         # Pakete, die install.sh selbst neu installiert hat
OLD_MANIFEST=$STATE/.install-manifest   # früherer Ort (bis bef4405), wird verlegt
SVC_USER=gpiodash
MARK="$NAME service"                    # Kommentar des Dienstbenutzers
OWN=$NAME                               # steht in jeder Datei, die install.sh anlegt
PACKAGES="git curl sudo python3 python3-venv python3-pip python3-flask python3-serial python3-waitress python3-libgpiod python3-paho-mqtt"
# Frühere Namen dieses Projekts: werden gelesen und kopiert, nie verändert.
OLD_SVC=gpioapp
OLD_STATE=/var/lib/gpio-app
OLD_DEFAULTS=/etc/default/gpio-app
OLD_LEFTOVERS="/etc/systemd/system/gpioapp.service /etc/default/gpio-app /etc/sudoers.d/092-gpio-app /etc/sudoers.d/091-gpio-update /usr/local/sbin/gpio-app-dht-overlay /var/lib/gpio-app"
# Hauptquellen von Raspberry Pi OS / main package sources
MAIN_RE='(^|\.)(debian\.org|raspbian\.org|raspberrypi\.com|raspberrypi\.org)$'
APT_DIR=${PGD_APT_DIR:-/etc/apt}       # anderer Ordner nur für Tests
TTY=${PGD_TTY:-/dev/tty}               # Antworten kommen vom Terminal, eine Datei nur für Tests

STAMP=$(date +%Y%m%d-%H%M%S)
UART=0; REBOOT=0; UNINSTALL=0; PORT=""; PORT_GIVEN=0; DISABLE_BROKEN=0; YES=0; DRY=0; INTERACTIVE=0
WARNINGS=(); NOTES=(); BACKUPS=(); MIGRATED=(); DONE_STEPS=(); SKIPPED=(); NEW_PKGS=()
NEED_REBOOT=0; SWITCHED=0; DONE=0; TMP=""; OLD_OWNER=""; EXECUTING=0
APT_FAILS=""; MISSING=""; SIM_NEW=""; SIM_UPGRADE=""; SIM_OK=1; SIM_OUT=""

ok() { echo "[OK]   $1 | $2"; }
warn() { echo "[WARN] $1 | $2"; WARNINGS+=("$1 | $2"); }
note() { NOTES+=("$1 | $2"); }
say() { echo "## $1 | $2"; }                       # deutsch | english
die() { echo "[FEHLER] $1 | ERROR: $2" >&2; exit 1; }
did() { DONE_STEPS+=("$1 | $2"); ok "$1" "$2"; }
skip() { SKIPPED+=("$1 | $2"$'\n'"      nachholen | later: $3"); echo "[--]   übersprungen: $1 | skipped: $2"; }
present() { SKIPPED+=("$1 | $2 (übersprungen, vorhanden | skipped, present)"); echo "[==]   vorhanden, übersprungen: $1 | present, skipped"; }

# Schritt ankündigen. Es gibt keine Rückfragen, das Skript läuft auch ohne Terminal (curl | sudo bash).
step() { echo "[>>]   $1 | $2"; }

# Liste der Pakete, die install.sh neu installiert hat. Root-eigener Ordner 0700, Datei 0600:
# uninstall.sh --pakete entfernt als root, was hier steht, deshalb darf der Dienstbenutzer nicht schreiben.
PKG_RE='^[a-z0-9][a-z0-9.+-]{0,99}$'
manifest_dir() {
    if [ -L "$MANIFEST_DIR" ] || { [ -e "$MANIFEST_DIR" ] && [ "$(stat -c %u "$MANIFEST_DIR")" != 0 ]; }; then
        die "$MANIFEST_DIR gehört nicht root, bitte selbst prüfen" "$MANIFEST_DIR is not owned by root, please check it"
    fi
    install -d -m 700 -o root -g root "$MANIFEST_DIR"
}
manifest_add() {    # gültige Paketnamen anhängen
    local p
    [ $# -gt 0 ] || return 0
    manifest_dir
    for p in "$@"; do
        if [[ $p =~ $PKG_RE ]]; then printf 'pkg %s\n' "$p" >> "$MANIFEST"; fi
    done
    chown root:root "$MANIFEST"
    chmod 600 "$MANIFEST"
}
manifest_migrate() {    # alte Liste im Datenordner (bis bef4405): der Dienstbenutzer konnte sie ändern
    [ -e "$OLD_MANIFEST" ] || [ -L "$OLD_MANIFEST" ] || return 0
    # Nicht übernehmen: ein Eintrag wie "sudo" würde später als root entfernt. Lieber nichts als etwas Falsches.
    note "Alte Paketliste $OLD_MANIFEST nicht übernommen (war für den Dienstbenutzer schreibbar): $(awk '$1 == "pkg" {printf "%s ", $2}' "$OLD_MANIFEST" 2>/dev/null)" \
         "old package list not taken over (was writable by the service user)"
    rm -f "$OLD_MANIFEST"
}

script_dir() {
    if [ -n "${BASH_SOURCE[0]:-}" ] && [ -f "${BASH_SOURCE[0]}" ]; then
        (cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)
    fi
}
script_version() {      # Stand des Skripts: VERSION daneben, sonst eingebaut; dazu git-Stand, wenn vorhanden
    local d v g=""
    d=$(script_dir)
    v=$SCRIPT_VERSION
    if [ -n "$d" ] && [ -f "$d/VERSION" ]; then v=$(head -n1 "$d/VERSION"); fi
    if [ -n "$d" ] && [ -e "$d/.git" ]; then g=$(git -c safe.directory="$d" -C "$d" log -1 --format=' %h %cs' 2>/dev/null || true); fi
    echo "$v$g"
}
usage() {
    cat <<'HELP'
sudo bash install.sh [Optionen / options]
  Ohne Optionen: Plan zeigen, dann ohne Rückfrage installieren, Vorhandenes überspringen.
  Without options: show the plan, then install without asking, skip what is present.
  --dry-run     nur Bestandsaufnahme und Plan, nichts ändern (geht auch ohne sudo)
                inventory and plan only, change nothing (works without sudo)
  --uart        zusätzlich: serielle Schnittstelle für MH-Z19C (config.txt, serielle Konsole aus)
                also: serial port for the MH-Z19C (config.txt, serial console off)
  --port N      fester Port / fixed port (sonst / otherwise: 80, 8000 ... 8005)
  --repo URL    Quelle statt GitHub / source instead of GitHub
  --branch NAME Zweig / branch (default main)
  --user NAME   Name des Dienstbenutzers / service user (default gpiodash)
  --disable-broken-sources
                kaputte Fremd-Paketquellen nach *.disabled umbenennen (nichts wird gelöscht)
                rename broken third-party package sources to *.disabled (nothing is deleted)
  --reboot      am Ende neu starten / restart at the end
  --uninstall   wie uninstall.sh: nur Eigenes entfernen, Daten und Pakete bleiben (Optionen: uninstall.sh --help)
                remove only what install.sh set up, data and all packages stay
  --version     Stand des Skripts / script version
  -h, --help    diese Hilfe / this help
Es wird nie etwas deinstalliert / nothing is ever uninstalled.
HELP
}

# ------------------------------------------------------------ Paketquellen auswerten
url_host() { local h=${1#*://}; h=${h%%/*}; h=${h##*@}; h=${h%%:*}; echo "${h,,}"; }
apt_sources() {     # Datei<TAB>URI aller eingeschalteten Quellen
    local f
    for f in "$APT_DIR"/sources.list "$APT_DIR"/sources.list.d/*.list; do
        [ -f "$f" ] || continue
        awk -v f="$f" '$1 == "deb" || $1 == "deb-src" { for (i = 2; i <= NF; i++) if ($i ~ /^[a-z0-9+]+:\/\//) { print f "\t" $i; break } }' "$f"
    done
    for f in "$APT_DIR"/sources.list.d/*.sources; do
        [ -f "$f" ] || continue
        awk -v f="$f" '
            /^[ \t]*$/ { if (!off) for (u in U) print f "\t" u; split("", U); off = 0; next }
            tolower($1) == "enabled:" && tolower($2) == "no" { off = 1 }
            tolower($1) == "uris:" { for (i = 2; i <= NF; i++) U[$i] = 1 }
            END { if (!off) for (u in U) print f "\t" u }' "$f"
    done
}
source_files() {    # Dateien, in denen eine Quelle zur URL passt
    local f u
    while IFS=$'\t' read -r f u; do
        u=${u%/}
        if [ -n "$u" ] && { [ "$1" = "$u" ] || [[ $1 == "$u"/* ]]; }; then echo "$f"; fi
    done < <(apt_sources) | sort -u
}
has_main_source() {
    local f u
    while IFS=$'\t' read -r f u; do
        if [[ $(url_host "$u") =~ $MAIN_RE ]]; then return 0; fi
    done < <(apt_sources)
    return 1
}
apt_classify() {    # liest die Ausgabe von apt-get update, schreibt art<TAB>url<TAB>grund (art: net oder source)
    awk -v q="'" '
    function norm(u) { sub(/\/dists\/.*/, "", u); sub(/\/+$/, "", u); return u }
    function kind(r) {
        if (r ~ /Could not resolve|Temporary failure resolving|Could not connect|Connection failed|Connection timed out|Connection refused|Network is unreachable|No route to host|Unable to connect|Failed to connect|timed out/) return "net"
        return "source"
    }
    function add(u, r,   k) {
        u = norm(u); if (u !~ /:\/\//) return
        gsub(/\t/, " ", r); k = kind(r)
        if (!(u in K)) { L[++n] = u; K[u] = k; R[u] = r }
        else if (k == "net" && K[u] != "net") { K[u] = k; R[u] = r }
    }
    function rest(s, p) { return (match(s, p) ? substr(s, RSTART + RLENGTH) : s) }
    pend && /^  / { r = $0; sub(/^ +/, "", r); add(cur, r); pend = 0; next }
    pend { add(cur, "?"); pend = 0 }
    /^Err:[0-9]+ / { cur = $2; pend = 1; next }
    /^[WE]: GPG error: / { add($4, rest($0, "Release: ")); next }
    $0 ~ ("^[WE]: (The r|R)epository " q) { s = $0; sub("^[^" q "]*" q, "", s); u = s; sub(/ .*/, "", u); add(u, rest(s, q " ")); next }
    /^[WE]: Failed to fetch / { add($5, rest($0, "Failed to fetch [^ ]+ +")); next }
    /^[WE]: Release file for / { add($5, rest($0, "Release file for [^ ]+ ")); next }
    END { if (pend) add(cur, "?"); for (i = 1; i <= n; i++) print K[L[i]] "\t" L[i] "\t" R[L[i]] }'
}
apt_check() {       # $1 Ausgabe, $2 Rückgabewert. 0 gut, 1 nur Fremdquellen kaputt, 2 Netzfehler Hauptquelle, 3 Abbruch
    local kind url reason main_fail=0 net_main=0
    APT_FAILS=$(apt_classify <<<"$1")
    if [ -z "$APT_FAILS" ]; then
        if [ "$2" = 0 ]; then return 0; fi
        return 3
    fi
    has_main_source || return 3        # ohne Hauptquelle lässt sich nichts sicher sagen
    while IFS=$'\t' read -r kind url reason; do
        if [[ $(url_host "$url") =~ $MAIN_RE ]]; then
            main_fail=1
            if [ "$kind" = net ]; then net_main=1; fi
        fi
    done <<<"$APT_FAILS"
    if [ $net_main = 1 ]; then return 2; fi
    if [ $main_fail = 1 ]; then return 3; fi
    return 1
}
apt_die() {         # $1 Ausgabe von apt, dann Abbruch mit Meldung
    echo "---- letzte Ausgabe von apt-get update | last output of apt-get update ----" >&2
    tail -n 25 <<<"$1" >&2
    echo "----" >&2
    die "$2" "$3"
}
disable_source() {  # benennt eine Quelldatei um (nur mit --disable-broken-sources), nie die Hauptdatei, nie eine Datei mit Hauptquelle
    local f=$1 u dst
    if [ "$f" = "$APT_DIR/sources.list" ]; then
        warn "$f wird nicht umbenannt, die Zeile bitte von Hand auskommentieren" "$f is not renamed, comment out the line yourself"
        return 1
    fi
    while IFS=$'\t' read -r _ u; do
        if [[ $(url_host "$u") =~ $MAIN_RE ]]; then
            warn "$f enthält auch eine Hauptquelle und bleibt" "$f also holds a main source and stays"
            return 1
        fi
    done < <(apt_sources | awk -F'\t' -v f="$f" '$1 == f')
    dst="$f.disabled"
    if [ -e "$dst" ]; then dst="$f.$STAMP.disabled"; fi
    step "Paketquelle $f nach $dst umbenennen (--disable-broken-sources)" "rename package source $f"
    mv "$f" "$dst"
    BACKUPS+=("$dst")
    did "Quelle abgeschaltet: $f -> $dst" "source disabled"
}
apt_update() {      # nur nach Rückfrage aufgerufen
    local out code rc=0 i kind url reason files f renamed=0 broken=0
    for i in 1 2 3; do
        code=0
        out=$(apt-get -o DPkg::Lock::Timeout=300 update 2>&1) || code=$?
        printf '%s\n' "$out"
        rc=0; apt_check "$out" "$code" || rc=$?
        [ $rc = 2 ] || break
        if [ $i -lt 3 ]; then echo "Netzfehler, neuer Versuch | network error, retrying"; sleep $((i * 10)); fi
    done
    case $rc in
        0) did "Paketlisten aktualisiert (apt-get update)" "package lists updated"; return 0 ;;
        2) apt_die "$out" "Hauptpaketquellen nicht erreichbar: Netzwerk, DNS und Uhrzeit prüfen" "main package sources not reachable: check network, DNS and time" ;;
        3) if [ -z "$APT_FAILS" ]; then
               apt_die "$out" "apt-get update gescheitert (Rückgabe $code)" "apt-get update failed (exit $code)"
           fi
           apt_die "$out" "Hauptpaketquelle fehlerhaft: $(cut -f2,3 <<<"$APT_FAILS" | tr '\t\n' ' ;')" "main package source broken" ;;
    esac
    # nur Fremdquellen betroffen: weiter mit Warnung
    while IFS=$'\t' read -r kind url reason; do
        files=$(source_files "$url")
        if [ "$kind" = net ]; then
            warn "Paketquelle nicht erreichbar: ${files//$'\n'/ } $url ($reason)" "package source not reachable"
            continue
        fi
        broken=1
        warn "Paketquelle kaputt: ${files:-?} $url ($reason)" "broken package source: ${files:-?} $url"
        if [ $DISABLE_BROKEN = 1 ] && [ -n "$files" ]; then
            while IFS= read -r f; do
                if disable_source "$f"; then renamed=1; fi
            done <<<"$files"
        fi
    done <<<"$APT_FAILS"
    if [ $renamed = 1 ]; then
        code=0
        out=$(apt-get -o DPkg::Lock::Timeout=300 update 2>&1) || code=$?
        printf '%s\n' "$out"
        rc=0; apt_check "$out" "$code" || rc=$?
        [ $rc -le 1 ] || apt_die "$out" "apt-get update nach dem Abschalten gescheitert" "apt-get update failed after disabling"
    elif [ $broken = 1 ] && [ $DISABLE_BROKEN = 0 ]; then
        note "Kaputte Quellen abschalten (umbenennen): sudo bash install.sh --disable-broken-sources" "to disable broken sources (rename): --disable-broken-sources"
    fi
    did "Paketlisten aktualisiert, Hauptquellen erreichbar, Fremdquellen mit Warnung" "package lists updated, main sources reachable"
}
apt_try() {     # wartet auf eine gesperrte Paketverwaltung, wiederholt bei Fehlern. Nie mit purge oder remove.
    local i
    for i in 1 2 3 4; do
        if apt-get -o DPkg::Lock::Timeout=300 "$@"; then return 0; fi
        echo "apt-get: Versuch $i fehlgeschlagen | attempt $i failed"
        sleep $((i * 10))
    done
    return 1
}
installed() { [[ $(dpkg-query -W -f '${db:Status-Abbrev}' "$1" 2>/dev/null) == ii* ]]; }
missing_packages() {
    local p list=$PACKAGES
    if ! command -v pinctrl >/dev/null; then
        # raspi-utils-core reicht, ältere Quellen kennen nur raspi-utils
        if apt-cache show raspi-utils-core >/dev/null 2>&1; then list+=" raspi-utils-core"; else list+=" raspi-utils"; fi
    fi
    for p in $list; do installed "$p" || echo "$p"; done | tr '\n' ' ' | sed 's/ $//'
}
simulate_install() {    # füllt SIM_NEW (neu) und SIM_UPGRADE (aktualisiert), ohne etwas zu ändern
    SIM_NEW=""; SIM_UPGRADE=""; SIM_OK=1; SIM_OUT=""
    [ -n "$MISSING" ] || return 0
    # shellcheck disable=SC2086
    if ! SIM_OUT=$(apt-get -s install --no-remove --no-install-recommends $MISSING 2>&1); then SIM_OK=0; return 0; fi
    SIM_NEW=$(awk '/^Inst / && $3 !~ /^\[/ {print $2}' <<<"$SIM_OUT" | tr '\n' ' ' | sed 's/ $//')
    SIM_UPGRADE=$(awk '/^Inst / && $3 ~ /^\[/ {print $2 " " $3 " -> " $4}' <<<"$SIM_OUT" | tr -d '[]()' | paste -sd ',' - | sed 's/,/, /g')
}

# ------------------------------------------------------------ Was gehört uns?
is_project() { [ -f "$1/app.py" ] && [ -f "$1/gpio_pins.py" ] && [ -f "$1/sensors.json" ]; }
own_user() {
    [ "$(getent passwd "$SVC_USER" | cut -d: -f5 | cut -d, -f1)" = "$MARK" ] && [ "$(id -u "$SVC_USER")" -lt 1000 ]
}
check_dir() {       # fehlt, leer oder von diesem Projekt; sonst Abbruch
    local d=$1
    if [ ! -e "$d" ] && [ ! -L "$d" ]; then return 0; fi
    [ -d "$d" ] && [ ! -L "$d" ] || die "$d gibt es schon und ist kein Ordner, bitte selbst prüfen" "$d exists and is not a folder, please check it yourself"
    if [ -z "$(ls -A "$d")" ] || [ -f "$d/.$NAME" ] || is_project "$d"; then return 0; fi
    die "Ordner $d gibt es schon und gehört nicht zu $NAME, bitte selbst prüfen" "folder $d exists and does not belong to $NAME, please check it yourself"
}
check_state() {     # Datenordner: fehlt, leer, gehört dem Dienstbenutzer oder enthält nur eigene Dateien
    local extra
    if [ ! -e "$STATE" ] && [ ! -L "$STATE" ]; then return 0; fi
    [ -d "$STATE" ] && [ ! -L "$STATE" ] || die "$STATE ist kein Ordner" "$STATE is not a folder"
    if [ "$(stat -c %U "$STATE")" = "$SVC_USER" ]; then return 0; fi
    extra=$(find "$STATE" -mindepth 1 -maxdepth 1 ! -name 'configuration.json*' ! -name .startwerte ! -name '.timer*' \
        ! -name 'messwerte.db*' ! -name ".$NAME" ! -name .install-manifest ! -name 'auth.json*'         ! -name .session-key ! -name setup-code ! -name 'settings.json*' ! -name 'mqtt-discovery.json*' | head -3 || true)
    [ -z "$extra" ] || die "Ordner $STATE enthält fremde Dateien (${extra//$'\n'/ }), bitte selbst prüfen" "folder $STATE holds other files, please check it yourself"
}
check_file() {      # fehlt oder von install.sh angelegt (enthält den Projektnamen)
    if [ -e "$1" ] || [ -L "$1" ]; then
        [ -f "$1" ] && [ ! -L "$1" ] && grep -qF "$OWN" "$1" || die "$1 gibt es schon und stammt nicht von install.sh, bitte selbst prüfen" "$1 exists and was not created by install.sh, please check it yourself"
    fi
}
check_targets() {
    local d f
    for d in "$APP" "$APP.new" "$APP.old" "$CLONE"; do check_dir "$d"; done
    check_state
    for f in "$UNIT" "$SUDOERS" "$HELPER" "$PWHELPER" "$PWALIAS" "$DEFAULTS"; do check_file "$f"; done
    if getent passwd "$SVC_USER" >/dev/null && ! own_user; then
        die "Benutzer $SVC_USER gibt es schon und gehört nicht zur App, bitte --user NAME" "user $SVC_USER exists and is not ours, use --user NAME"
    fi
}
state_word() { if [ -e "$1" ]; then echo "aktualisieren | update"; else echo "neu | new"; fi; }

# ------------------------------------------------------------ Frühere Fassung: nur lesen und kopieren
old_unit_value() {  # $1 Eigenschaft des alten Dienstes, leer wenn es ihn nicht gibt
    systemctl cat "$OLD_SVC" >/dev/null 2>&1 || return 0
    systemctl show -p "$1" --value "$OLD_SVC" 2>/dev/null || true
}
old_env() { old_unit_value Environment | tr ' ' '\n' | sed -n "s/^$1=//p" | tail -n1; }
migration_list() {  # "Quelle<TAB>Ziel" für alles, was kopiert würde (nur lesen)
    local dirs=() d f st wd db seen=" "
    st=$(old_env GPIO_APP_STATE)
    wd=$(old_unit_value WorkingDirectory)
    if [ -n "$st" ] && [ -d "$st" ]; then dirs+=("$st")
    elif [ -n "$wd" ] && is_project "$wd"; then dirs+=("$wd"); fi
    if [ -d "$OLD_STATE" ]; then dirs+=("$OLD_STATE"); fi
    if [ -n "$SRC" ] && [ "$SRC" != "$CLONE" ]; then dirs+=("$SRC"); fi      # früherer Checkout neben dem Skript
    for f in configuration.json .startwerte; do
        for d in "${dirs[@]}"; do
            if [ -f "$d/$f" ] && [ ! -L "$d/$f" ] && [ ! -e "$STATE/$f" ] && [[ $seen != *" $f "* ]]; then
                printf '%s\t%s\n' "$d/$f" "$STATE/$f"
                seen+="$f "
            fi
        done
    done
    db=$(old_env GPIO_APP_DB)
    db=${db:-$OLD_STATE/messwerte.db}
    if [ -f "$db" ] && [ ! -e "$STATE/messwerte.db" ]; then printf '%s\t%s\n' "$db" "$STATE/messwerte.db"; fi
}
copy_old() {        # kopiert die Liste aus migration_list, das Original bleibt
    local src dst
    while IFS=$'\t' read -r src dst; do
        [ -n "$src" ] || continue
        if [[ $dst == */messwerte.db ]]; then
            # Kopie über SQLite, damit auch Werte aus der WAL-Datei mitkommen. Die Quelle wird nur gelesen.
            if python3 - "$src" "$dst" <<'PY'
import sqlite3, sys, urllib.parse
src = sqlite3.connect("file:%s?mode=ro" % urllib.parse.quote(sys.argv[1]), uri=True)
dst = sqlite3.connect(sys.argv[2])
src.backup(dst)
dst.close()
src.close()
PY
            then MIGRATED+=("$src")
            else rm -f "$dst"; warn "Messwerte aus $src nicht übernommen" "measurements from $src not copied"; fi
        else
            cp -p "$src" "$dst"
            MIGRATED+=("$src")
        fi
    done <<<"$1"
}
foreign_services() {    # Dienste, die dieselben Pins, den Port oder alte Daten nutzen: nur melden, nie anfassen
    local s f
    for s in "$OLD_SVC" pigpiod pigpio; do
        if systemctl is-active -q "$s" 2>/dev/null || systemctl is-enabled -q "$s" 2>/dev/null; then
            note "Dienst $s läuft oder startet beim Hochfahren (gleiche Pins), bleibt unverändert. Selbst abschalten: sudo systemctl disable --now $s" \
                 "service $s is running or enabled (same pins), left unchanged. To switch it off yourself: sudo systemctl disable --now $s"
        fi
    done
    for s in $(web_server); do
        note "Webserver $s bleibt unverändert" "web server $s left unchanged"
    done
    if systemctl is-active -q mariadb 2>/dev/null || systemctl is-active -q mysql 2>/dev/null; then
        note "MariaDB läuft und bleibt unverändert. Alte Messwerte übernehmen: docs/installation.md (deploy/migrate_mariadb_to_sqlite.py)" "MariaDB is running and left unchanged"
    fi
    for f in $OLD_LEFTOVERS; do
        if [ -e "$f" ]; then note "Frühere Fassung, bleibt unverändert: $f" "earlier version, left unchanged: $f"; fi
    done
}

# ------------------------------------------------------------ Port
web_server() {  # fremder Webserver läuft oder startet beim Hochfahren
    local s
    for s in apache2 nginx lighttpd caddy; do
        if systemctl is-active -q "$s" 2>/dev/null || systemctl is-enabled -q "$s" 2>/dev/null; then echo "$s"; fi
    done
}
port_user() {
    local who
    who=$(ss -Hltnp "sport = :$1" 2>/dev/null | grep -o 'users:(("[^"]*"' | head -n1 | cut -d'"' -f2 || true)
    echo "${who:-anderes Programm | other program}"
}
port_free() {   # frei oder vom eigenen Dienst benutzt
    local users main
    users=$(ss -Hltnp "sport = :$1")
    [ -n "$users" ] || return 0
    main=$(systemctl show -p MainPID --value "$SVC" 2>/dev/null || echo 0)
    [ "${main:-0}" != 0 ] || return 1
    [ -z "$(grep -v "pid=$main," <<<"$users" || true)" ]
}
saved_port() { [ -f "$1" ] && sed -n 's/^GPIO_APP_PORT=\([0-9]\{1,5\}\)$/\1/p' "$1" | tail -n1 || true; }
PORT_REASON=""
choose_port() {     # nur ermitteln, nichts belegen. PORT_REASON: warum nicht 80
    local saved p
    if [ -n "$PORT" ]; then
        port_free "$PORT" || die "Port $PORT ist belegt ($(port_user "$PORT"))" "port $PORT is in use"
        return
    fi
    for saved in "$(saved_port "$DEFAULTS")" "$(saved_port "$OLD_DEFAULTS")"; do
        if [ -n "$saved" ] && port_free "$saved"; then PORT=$saved; return; fi
    done
    for p in $PORTS; do
        if [ "$p" = 80 ] && [ -n "$(web_server)" ]; then
            PORT_REASON="Webserver $(web_server | tr '\n' ' ')"
            continue
        fi
        if port_free "$p"; then PORT=$p; return; fi
        if [ "$p" = 80 ]; then PORT_REASON="belegt von | used by $(port_user 80)"; fi
    done
    die "Kein freier Port gefunden, bitte --port N" "no free port found, use --port N"
}

# Für Tests: PGD_SOURCE_ONLY=1 . install.sh lädt nur die Funktionen.
if [ "${PGD_SOURCE_ONLY:-0}" = 1 ]; then return 0 2>/dev/null || exit 0; fi

# ------------------------------------------------------------ Optionen
while [ $# -gt 0 ]; do
    case $1 in
        --uart) UART=1 ;;
        --reboot) REBOOT=1 ;;
        --uninstall) UNINSTALL=1 ;;
        --disable-broken-sources) DISABLE_BROKEN=1 ;;
        --yes) YES=1 ;;             # früher nötig, heute ohne Wirkung / no longer needed
        --dry-run) DRY=1 ;;
        --user) [ $# -ge 2 ] || { usage; exit 2; }; SVC_USER=$2; shift ;;
        --port) [ $# -ge 2 ] || { usage; exit 2; }; PORT=$2; PORT_GIVEN=1; shift ;;
        --repo) [ $# -ge 2 ] || { usage; exit 2; }; REPO=$2; shift ;;
        --branch) [ $# -ge 2 ] || { usage; exit 2; }; BRANCH=$2; shift ;;
        --version) echo "install.sh $(script_version)"; exit 0 ;;
        -h|--help) usage; exit 0 ;;
        --purge-old|--purge-old-packages|--old-dir)
            echo "[FEHLER] Option $1 gibt es nicht mehr: install.sh löscht keine bestehende Software. Alte Fassung von Hand entfernen, siehe docs/installation.md" >&2
            echo "         ERROR: option $1 was removed: install.sh deletes no existing software. Remove the old version by hand, see docs/installation.md (install.sh $(script_version))" >&2
            exit 2 ;;
        *)
            echo "[FEHLER] Unbekannte Option: $1 | ERROR: unknown option: $1 (install.sh $(script_version))" >&2
            usage >&2
            exit 2 ;;
    esac
    shift
done
[[ $SVC_USER =~ ^[a-z_][a-z0-9_-]{0,30}$ && $SVC_USER != root ]] || die "Ungültiger Benutzername" "invalid user name"
if [ -n "$PORT" ]; then
    [[ $PORT =~ ^[1-9][0-9]{0,4}$ ]] && [ "$PORT" -le 65535 ] || die "Ungültiger Port" "invalid port"
fi
[[ $REPO =~ ^(https://|ssh://|git@|/) ]] || die "Ungültige Quelle" "invalid --repo"
[[ $BRANCH =~ ^[A-Za-z0-9][A-Za-z0-9._/-]*$ ]] || die "Ungültiger Zweig" "invalid --branch"
if [ $UNINSTALL = 1 ]; then     # dasselbe wie uninstall.sh / same as uninstall.sh
    for u in "$(script_dir)/uninstall.sh" "$APP/uninstall.sh"; do
        if [ -f "$u" ]; then
            if [ $DRY = 1 ]; then exec bash "$u" --dry-run; fi
            exec bash "$u"
        fi
    done
    die "uninstall.sh nicht gefunden (liegt im Repo neben install.sh)" "uninstall.sh not found (next to install.sh in the repository)"
fi

# Läuft immer am Ende. Nach einem Fehler gilt wieder die vorige eigene Fassung.
finish() {
    local code=$? f
    trap - ERR EXIT
    set +e
    if [ $DONE = 0 ] && [ $SWITCHED = 1 ]; then
        echo "Zurück zur vorigen Fassung | rolling back"
        systemctl stop "$SVC" 2>/dev/null
        if [ -d "$APP.old" ]; then
            rm -rf --one-file-system "$APP"
            mv "$APP.old" "$APP"
        elif [ ! -d "$APP.new" ]; then
            rm -rf --one-file-system "$APP"
        fi
        for f in "$UNIT" "$DEFAULTS"; do
            rm -f "$f"
            if [ -f "$TMP/${f##*/}" ]; then cp -p "$TMP/${f##*/}" "$f"; fi
        done
        systemctl daemon-reload
        if [ -f "$UNIT" ] && [ "$WAS_ACTIVE" = 1 ]; then systemctl restart "$SVC"; fi
    fi
    if [ $EXECUTING = 1 ]; then rm -rf --one-file-system "$APP.new" "$SUDOERS~"; fi
    if [ -n "$TMP" ]; then rm -rf "$TMP"; fi
    exit $code
}
WAS_ACTIVE=0
trap finish EXIT

summary() {         # was gemacht wurde, was übersprungen wurde (mit Befehl), Warnungen
    local w suffix=""
    [ "${PORT:-80}" = 80 ] || suffix=":$PORT"
    echo
    echo "================ Zusammenfassung | summary ================"
    echo "install.sh $(script_version), Programm | program: ${VERSION:-?}"
    echo "Gemacht | done: ${#DONE_STEPS[@]}"
    for w in "${DONE_STEPS[@]}"; do echo "  + $w"; done
    echo "Übersprungen | skipped: ${#SKIPPED[@]}"
    for w in "${SKIPPED[@]}"; do echo "  - $w"; done
    if [ ${#MIGRATED[@]} -gt 0 ]; then echo "Kopiert (Original bleibt) | copied: ${MIGRATED[*]}"; fi
    if [ ${#BACKUPS[@]} -gt 0 ]; then echo "Gesichert | backups: ${BACKUPS[*]}"; fi
    if [ ${#NEW_PKGS[@]} -gt 0 ]; then echo "Neu installierte Pakete | newly installed packages: ${NEW_PKGS[*]} (vermerkt in | noted in $MANIFEST)"; fi
    echo "Entfernt oder deinstalliert | removed: nichts | nothing"
    echo "Warnungen | warnings: ${#WARNINGS[@]}"
    for w in "${WARNINGS[@]}"; do echo "  ! $w"; done
    if [ ${#NOTES[@]} -gt 0 ]; then
        echo "Hinweise | notes:"
        for w in "${NOTES[@]}"; do echo "  * $w"; done
    fi
    if systemctl is-active -q "$SVC" 2>/dev/null; then
        for ip in $(hostname -I 2>/dev/null); do
            case $ip in *:*|172.1[6-9].*) ;; *) echo "URL: http://$ip$suffix/" ;; esac
        done
        echo "URL: http://$(hostname).local$suffix/"
    fi
    if [ -n "$SETUP_CODE" ]; then
        echo "Einrichtungscode für das Passwort | setup code for the password: $SETUP_CODE"
        echo "  Passwort ist freiwillig: Seite öffnen, Einstellungen, Passwort festlegen | password is optional: Settings"
    fi
    if [ $NEED_REBOOT = 1 ]; then echo "Neustart nötig | restart needed: sudo reboot"; fi
    if [ $EXECUTING = 1 ]; then echo "Protokoll | log: $LOG"; fi
}

# ------------------------------------------------------------ Bestandsaufnahme (ändert nichts)
# In einer Unterschale lesen: os-release setzt NAME und VERSION, die hier anders belegt sind.
OS=$(. /etc/os-release && echo "${PRETTY_NAME:-?}")
OS_ID=$(. /etc/os-release && echo "${ID:-}")
OS_VERSION=$(. /etc/os-release && echo "${VERSION_ID:-0}")
[[ $OS_ID =~ ^(debian|raspbian)$ ]] && [ "${OS_VERSION%%.*}" -ge 12 ] || die "Raspberry Pi OS ab 12 (Bookworm) nötig, gefunden: $OS" "Raspberry Pi OS 12 (Bookworm) or newer needed"
MODEL=$(tr -d '\0' 2>/dev/null </proc/device-tree/model || true)
[[ $MODEL == *"Raspberry Pi"* ]] || die "Kein Raspberry Pi: ${MODEL:-?}" "not a Raspberry Pi"
ARCH=$(dpkg --print-architecture)
[[ $ARCH =~ ^(armhf|arm64)$ ]] || die "Architektur $ARCH wird nicht unterstützt" "architecture $ARCH not supported"
# Platz am nächsten vorhandenen Ordner messen: /opt kann fehlen (z. B. nach dem Entfernen eines Pakets, das /opt mitbrachte)
existing_parent() { local d=$1; while [ ! -d "$d" ] && [ "$d" != / ]; do d=$(dirname "$d"); done; echo "$d"; }
free_mb=$(df -Pm "$(existing_parent "$APP")" 2>/dev/null | awk 'NR==2 {print $4}' || true)
[[ $free_mb =~ ^[0-9]+$ ]] || die "Freien Platz nicht ermittelt (df $(existing_parent "$APP"))" "could not determine free space"
[ "$free_mb" -ge 400 ] || die "Nur $free_mb MB frei auf der Karte, 400 nötig" "only $free_mb MB free, 400 needed"
mem_mb=$(awk '/^MemAvailable/ {print int($2/1024)}' /proc/meminfo)
[ "$mem_mb" -ge 100 ] || warn "Nur $mem_mb MB Arbeitsspeicher frei" "only $mem_mb MB memory available"
[ "$(date +%Y)" -ge 2026 ] || die "Uhrzeit falsch: $(date)" "wrong system time"
CFG=/boot/firmware/config.txt
[ -f "$CFG" ] || CFG=/boot/config.txt
[ -f "$CFG" ] || die "config.txt fehlt" "config.txt missing"
check_targets

SRC=$(script_dir)      # Programmdateien neben dem Skript, bei curl | bash gibt es keine
if [ -n "$SRC" ] && { ! is_project "$SRC" || [ ! -f "$SRC/deploy/$NAME.service" ]; }; then SRC=""; fi
[ "$SRC" != "$APP" ] || die "Bitte nicht aus $APP starten" "do not run from $APP"
if [ -n "$SRC" ]; then
    VERSION=$(cat "$SRC/VERSION" 2>/dev/null || echo "?")
    VERSION+=$(git -c safe.directory="$SRC" -C "$SRC" log -1 --format=" (%h %cs)" 2>/dev/null || true)
fi
if systemctl is-active -q "$SVC" 2>/dev/null; then WAS_ACTIVE=1; fi

MISSING=$(missing_packages)
simulate_install
choose_port
SRC_PLAN=${SRC:-"klonen | clone: $REPO ($BRANCH) -> $CLONE"}
MIGRATE=$(migration_list)
foreign_services

echo "================ Plan (noch nichts geändert | nothing changed yet) ================"
echo "System:               $MODEL, $OS, $ARCH, $free_mb MB frei | free"
echo "Programm | program:   $SRC_PLAN"
if [ -z "$MISSING" ]; then
    echo "Pakete | packages:    alle vorhanden | all present"
else
    echo "Pakete | packages:    fehlen | missing: $MISSING"
    echo "  apt-get update:     läuft vorher | runs first"
    if [ $SIM_OK = 1 ]; then
        echo "  Simulation neu | new:         ${SIM_NEW:--}"
        echo "  Simulation Upgrade:           ${SIM_UPGRADE:--}"
    else
        echo "  Simulation gescheitert (Paketlisten veraltet?) | simulation failed:"
        tail -n 5 <<<"$SIM_OUT" | sed 's/^/    /'
    fi
fi
if getent passwd "$SVC_USER" >/dev/null; then echo "Dienstbenutzer | user: $SVC_USER (vorhanden | exists)"
else echo "Dienstbenutzer | user: $SVC_USER (neu, ohne Login, Gruppen gpio dialout | new, no login)"; fi
echo "Dateien | files:      $APP ($(state_word "$APP")), $STATE ($(state_word "$STATE"))"
echo "                      $UNIT ($(state_word "$UNIT")), $DEFAULTS ($(state_word "$DEFAULTS"))"
echo "                      $SUDOERS, $HELPER ($(state_word "$SUDOERS"))"
REQS="requirements.txt"
if [ -n "$SRC" ] && [ -f "$SRC/requirements.txt" ]; then REQS=$(grep -v '^#' "$SRC/requirements.txt" | tr '\n' ' '); fi
echo "Python:               venv in $APP, pip installiert nur, was fehlt | pip installs only what is missing: $REQS"
if [ -n "$MIGRATE" ]; then
    echo "Kopieren (Original bleibt) | copy (original stays):"
    sed 's/\t/ -> /; s/^/  /' <<<"$MIGRATE"
fi
echo "Port:                 $PORT${PORT_REASON:+ (80: $PORT_REASON)}"
if [ $WAS_ACTIVE = 1 ]; then echo "Dienst | service:     $SVC läuft, wird neu gestartet | running, will be restarted"
else echo "Dienst | service:     $SVC aktivieren und starten | enable and start"; fi
if [ $UART = 1 ]; then echo "config.txt:           enable_uart=1, serielle Konsole aus; danach Neustart nötig, automatisch nur mit --reboot | serial console off; restart needed, automatic only with --reboot"; fi
echo "Fremde Dienste | other services: werden nie gestoppt, gestartet oder deinstalliert | never stopped, started or removed"
for w in "${NOTES[@]}"; do echo "  * $w"; done
NOTES=()
echo "=================================================================================="

if [ "$(id -u)" != 0 ]; then echo "Ohne sudo ist nicht alles lesbar (z. B. Ordner anderer Benutzer), der Plan kann unvollständig sein | without sudo some folders are not readable"; fi
if [ $DRY = 1 ]; then echo "Probelauf (--dry-run), nichts geändert | dry run, nothing changed"; exit 0; fi
[ "$(id -u)" = 0 ] || die "Zum Installieren bitte mit sudo starten (Plan ohne sudo: --dry-run)" "please run with sudo to install (plan without sudo: --dry-run)"

# ------------------------------------------------------------ Ausführen, ohne Rückfrage, Vorhandenes überspringen
EXECUTING=1
touch "$LOG"; chmod 640 "$LOG"
exec > >(tee -a "$LOG") 2>&1
trap 'echo "[FEHLER] Zeile $LINENO, siehe $LOG | line $LINENO, see $LOG"' ERR
echo "== $(date -Is) install.sh $(script_version)"
TMP=$(mktemp -d)

# Übliche Systemordner, in die install.sh schreibt. Fehlt einer, wird er wie im Grundsystem angelegt (root, 755).
for d in /opt /var/lib /etc/default /usr/local/sbin /etc/sudoers.d /etc/systemd/system; do
    if [ -L "$d" ] || { [ -e "$d" ] && [ ! -d "$d" ]; }; then die "$d ist kein Ordner, bitte selbst prüfen" "$d is not a folder"; fi
    if [ ! -d "$d" ]; then
        install -d -m 755 -o root -g root "$d"
        did "Ordner $d fehlte, angelegt (root, 755)" "folder $d was missing, created"
    fi
done

# Paketquellen und Pakete. Quellen umbenennen nur mit --disable-broken-sources (in apt_update).
if [ -n "$MISSING" ] || [ $DISABLE_BROKEN = 1 ]; then
    step "Paketlisten aktualisieren (apt-get update)" "update package lists"
    apt_update
    MISSING=$(missing_packages)
    simulate_install
fi
if [ -z "$MISSING" ]; then
    present "Pakete: $PACKAGES" "packages"
else
    if [ $SIM_OK = 0 ]; then
        tail -n 15 <<<"$SIM_OUT"
        die "apt kann die Pakete nicht installieren (Simulation gescheitert): $MISSING" "apt cannot install the packages (simulation failed)"
    fi
    step "Pakete installieren (neu: ${SIM_NEW:--}; Upgrade: ${SIM_UPGRADE:--})" "install packages"
    # shellcheck disable=SC2086
    apt_try install -y --no-remove --no-install-recommends $MISSING
    read -r -a NEW_PKGS <<<"$SIM_NEW"
    did "Pakete installiert: $MISSING" "packages installed"
fi
command -v pinctrl >/dev/null || die "pinctrl fehlt, Raspberry Pi OS ab Bookworm nötig" "pinctrl missing, Raspberry Pi OS Bookworm or newer needed"
# Vermerk für eine spätere, gezielte Entfernung (uninstall.sh --pakete). Nur Pakete, die vorher fehlten.
manifest_migrate
manifest_add "${NEW_PKGS[@]}"

# Programm holen
if [ -z "$SRC" ]; then
    step "Programm holen: $REPO ($BRANCH) nach $CLONE" "fetch the program"
    export GIT_TERMINAL_PROMPT=0
    if [ -d "$CLONE/.git" ]; then
        git -C "$CLONE" remote set-url origin "$REPO"
        fetch() { git -C "$CLONE" fetch -q --depth 1 origin "$BRANCH" && git -C "$CLONE" reset -q --hard FETCH_HEAD; }
    elif [ -e "$CLONE" ] && [ -n "$(ls -A "$CLONE")" ]; then
        die "$CLONE ist kein git-Klon, bitte selbst prüfen" "$CLONE is not a git clone, please check it yourself"
    else
        fetch() { git clone -q --depth 1 --branch "$BRANCH" "$REPO" "$CLONE"; }
    fi
    fetch || die "Klonen gescheitert. Ist das Repo privat: Paket auspacken und install.sh daraus starten, oder Deploy-Key und --repo git@github.com:..." "cloning failed. If the repository is private, unpack the package and run its install.sh"
    touch "$CLONE/.$NAME"
    SRC=$CLONE
    did "Programm geholt nach $CLONE" "program fetched"
fi
is_project "$SRC" && [ -f "$SRC/deploy/$NAME.service" ] || die "Programmdateien fehlen" "program files missing"
VERSION=$(cat "$SRC/VERSION" 2>/dev/null || echo "?")
VERSION+=$(git -c safe.directory="$SRC" -C "$SRC" log -1 --format=" (%h %cs)" 2>/dev/null || true)

# Dienstbenutzer
if ! getent passwd "$SVC_USER" >/dev/null; then
    useradd --system --user-group --no-create-home --home-dir "$STATE" --shell /usr/sbin/nologin --comment "$MARK" "$SVC_USER"
    usermod -aG gpio,dialout "$SVC_USER"
    did "Benutzer $SVC_USER angelegt (ohne Login, Gruppen gpio und dialout)" "user created"
else
    usermod -aG gpio,dialout "$SVC_USER"      # eigener Benutzer (check_targets), Gruppen sicherstellen
    present "Dienstbenutzer $SVC_USER" "service user"
fi

# Programm vorbereiten (noch nicht umgeschaltet)
step "Programm vorbereiten in $APP.new (Dateien, Python-venv, pip)" "prepare the program"
rm -rf --one-file-system "$APP.new"       # eigener Rest eines abgebrochenen Laufs (check_dir)
install -d -m 755 "$APP.new"
tar -C "$SRC" --exclude=./.git --exclude=./venv --exclude='__pycache__' --exclude='./configuration.json*' \
    --exclude='./.startwerte' --exclude='./.timer*' --exclude='./db_config*' --exclude="./.$NAME" -cf - . | tar -C "$APP.new" --no-same-owner -xf -
touch "$APP.new/.$NAME"
chown -R root:root "$APP.new"
chmod -R u=rwX,go=rX "$APP.new"
python3 -m venv --system-site-packages "$APP.new/venv"
"$APP.new/venv/bin/python" -m pip install --no-cache-dir -q -r "$APP.new/requirements.txt"
"$APP.new/venv/bin/python" -m compileall -q -x '/venv/' "$APP.new"
did "Programm vorbereitet" "program prepared"

# Daten: anlegen, frühere Daten kopieren (nie überschreiben)
if [ ! -d "$STATE" ] || [ -n "$MIGRATE" ]; then
    install -d -m 750 "$STATE"
    copy_old "$MIGRATE"
    did "Datenordner $STATE${MIGRATE:+, frühere Daten kopiert}" "data folder ready"
else
    present "Datenordner $STATE" "data folder"
fi

# Port: automatisch gewählt (Plan), hier nur melden
if [ $PORT_GIVEN = 0 ] && [ "$PORT" != 80 ] && [ -n "$PORT_REASON" ]; then
    note "Port 80 ist nicht frei ($PORT_REASON), die App nutzt Port $PORT. Anderer Port: sudo bash install.sh --port N" \
         "port 80 is not free, the app uses port $PORT. Other port: --port N"
fi

# Umschalten: Programm, Dienstdatei, Portdatei
for f in "$UNIT" "$DEFAULTS"; do
    if [ -f "$f" ]; then cp -p "$f" "$TMP/${f##*/}"; fi
done
SWITCHED=1
# Eigene Ergänzung (weitere Hostnamen) bleibt erhalten
ALLOWED=$( [ -f "$DEFAULTS" ] && grep -E '^GPIO_APP_ALLOWED_HOSTS=[A-Za-z0-9.,:* _-]*$' "$DEFAULTS" | tail -n1 || true)
{
    printf '# %s: gesetzt von install.sh\nGPIO_APP_PORT=%s\n' "$NAME" "$PORT"
    printf '# weitere Namen oder Adressen, unter denen die Seite erreichbar ist (Komma), * für alle\n'
    printf '%s\n' "${ALLOWED:-#GPIO_APP_ALLOWED_HOSTS=}"
} > "$DEFAULTS"
chown -R "$SVC_USER:$SVC_USER" "$STATE"
rm -rf --one-file-system "$APP.old"
if [ -d "$APP" ]; then mv "$APP" "$APP.old"; fi
mv "$APP.new" "$APP"
sed -e "s#@USER@#$SVC_USER#g" -e "s#@APP@#$APP#g" "$APP/deploy/$NAME.service" > "$UNIT"
systemctl daemon-reload
did "Programm in $APP, Dienstdatei $UNIT, Port $PORT" "program installed, unit written"

# sudo-Regel und Hilfsskripte (DHT22 in config.txt, Neustart-Knopf, Portwechsel)
if [ -f "$SUDOERS" ] && [ -f "$HELPER" ] && cmp -s "$APP/deploy/$NAME-dht-overlay" "$HELPER" \
        && cmp -s "$APP/deploy/$NAME-port" "$PORTHELPER" \
        && cmp -s <(sed "s/@USER@/$SVC_USER/" "$APP/deploy/$NAME.sudoers") "$SUDOERS"; then
    present "sudo-Regel und Hilfsskripte" "sudo rule and helpers"
else
    install -m 755 -o root -g root "$APP/deploy/$NAME-dht-overlay" "$HELPER"
    install -m 755 -o root -g root "$APP/deploy/$NAME-port" "$PORTHELPER"
    sed "s/@USER@/$SVC_USER/" "$APP/deploy/$NAME.sudoers" > "$SUDOERS~"     # Namen mit ~ liest sudo nicht
    chmod 440 "$SUDOERS~"
    visudo -cqf "$SUDOERS~" || { rm -f "$SUDOERS~"; die "sudo-Regel ungültig" "invalid sudo rule"; }
    mv "$SUDOERS~" "$SUDOERS"
    did "sudo-Regel $SUDOERS, Hilfsskripte $HELPER und $PORTHELPER" "sudo rule and helpers"
fi

# Passwort-Hilfsskript (zurücksetzen, Einrichtungscode)
if [ -f "$PWHELPER" ] && cmp -s "$APP/deploy/$NAME-passwort" "$PWHELPER" && cmp -s "$APP/deploy/$NAME-passwort" "$PWALIAS"; then
    present "Hilfsskript $PWHELPER" "password helper"
else
    install -m 755 -o root -g root "$APP/deploy/$NAME-passwort" "$PWHELPER"
    install -m 755 -o root -g root "$APP/deploy/$NAME-passwort" "$PWALIAS"
    did "Hilfsskript $PWHELPER (und $PWALIAS)" "password helper"
fi
# Einrichtungscode für das erste Passwort. Ein Passwort ist freiwillig, ohne bleibt die Seite offen.
if [ -f "$STATE/auth.json" ] && grep -q '"password"' "$STATE/auth.json"; then
    present "Passwort gesetzt (vergessen: sudo $NAME-passwort --reset)" "password set"
else
    # Ein Fehler hier darf die Installation nicht kippen: das Passwort ist freiwillig
    SETUP_CODE=$(PGD_SERVICE_USER="$SVC_USER" "$PWHELPER" --code 2>&1 | sed -n 's/.*setup code: //p') || SETUP_CODE=""
    if [ -z "$SETUP_CODE" ]; then
        warn "Einrichtungscode nicht erzeugt, später: sudo $NAME-passwort --code" "setup code not created, later: sudo $NAME-passwort --code"
    fi
    note "Kein Passwort gesetzt, jeder im Netz kann alles steuern. Einrichtungscode: $SETUP_CODE (Einstellungen, Passwort festlegen)"          "no password set. Setup code: $SETUP_CODE (Settings, set password)"
fi

# Eigenen Dienst aktivieren und (neu) starten
if systemctl is-enabled -q "$SVC" 2>/dev/null; then
    present "Dienst $SVC beim Hochfahren aktiv" "service enabled"
else
    systemctl enable -q "$SVC"
    did "Dienst $SVC aktiviert" "service enabled"
fi
step "Dienst $SVC $([ $WAS_ACTIVE = 1 ] && echo 'neu starten' || echo 'starten')" "(re)start the service"
systemctl restart "$SVC"
healthy=0
for _ in $(seq 40); do
    sleep 4
    if [ "$(curl -s -m 10 -o /dev/null -w '%{http_code}' "http://127.0.0.1:$PORT/api/auth/status" || true)" = 200 ]; then healthy=1; break; fi
done
[ $healthy = 1 ] || { journalctl -u "$SVC" -n 30 --no-pager; die "Die Seite antwortet nicht" "page does not answer"; }
if journalctl --no-pager "_SYSTEMD_INVOCATION_ID=$(systemctl show -p InvocationID --value "$SVC")" | grep -q Traceback; then
    journalctl -u "$SVC" -n 30 --no-pager
    die "Fehler im Protokoll des Dienstes" "errors in the service log"
fi
did "Dienst läuft, Seite antwortet auf Port $PORT" "service running"
DONE=1      # ab hier kein Rückweg mehr
rm -rf --one-file-system "$APP.old"

# Serielle Schnittstelle: nur mit ausdrücklichem --uart
if [ $UART = 1 ]; then
    if grep -qE '^enable_uart=1[[:space:]]*$' "$CFG"; then
        present "enable_uart=1 in $CFG" "enable_uart=1"
    else
        cp -p "$CFG" "$CFG.$STAMP.bak"; BACKUPS+=("$CFG.$STAMP.bak")
        printf '\n[all]\n# gpio-app uart\nenable_uart=1\n' >> "$CFG"
        NEED_REBOOT=1
        did "enable_uart=1 in $CFG eingetragen (--uart)" "enable_uart=1 added"
    fi
    CMDLINE=${CFG%config.txt}cmdline.txt
    if grep -qE 'console=(serial0|ttyAMA0|ttyS0)' "$CMDLINE"; then
        cp -p "$CMDLINE" "$CMDLINE.$STAMP.bak"; BACKUPS+=("$CMDLINE.$STAMP.bak")
        if command -v raspi-config >/dev/null && raspi-config nonint do_serial_cons 1; then
            NEED_REBOOT=1
            did "Serielle Konsole aus (--uart)" "serial console off"
        else
            warn "Serielle Konsole bitte selbst ausschalten" "please turn off the serial console yourself"
        fi
    else
        present "Serielle Konsole ist aus" "serial console off"
    fi
    sync
fi

foreign_services
if [ $NEED_REBOOT = 1 ] && [ $REBOOT = 0 ]; then
    warn "Neustart nötig, damit die Änderungen an $CFG wirken: sudo reboot" "restart needed for the changes to $CFG: sudo reboot"
fi
summary
# Neustart nur mit ausdrücklichem --reboot
if [ $REBOOT = 1 ]; then
    say "Neustart (--reboot)" "restart (--reboot)"
    systemctl reboot
fi
exit 0
}
