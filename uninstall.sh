#!/bin/bash
# Copyright (C) 2026 thr-developer
# SPDX-License-Identifier: GPL-3.0-only
# Entfernt pi-gpio-dashboard / removes pi-gpio-dashboard.
# Aufruf / usage: sudo bash uninstall.sh [--dry-run] [--daten] [--pakete] [--config] [--help]
#
# Entfernt ohne Rückfrage nur, was install.sh angelegt hat: Dienst pi-gpio-dashboard, /opt/pi-gpio-dashboard, Passwort-Hilfsskript,
# /opt/pi-gpio-dashboard-src, /etc/default/pi-gpio-dashboard, sudo-Regel, Hilfsskript, Install-Log, Dienstbenutzer.
# Fremde Software (Webserver, Datenbanken, Docker, ältere Fassungen wie gpioapp) wird nie angefasst.
# Removes without asking only what install.sh created. Other software is never touched.
{   # ganz einlesen, bevor etwas läuft (curl | bash)
set -uo pipefail
export PATH=/usr/sbin:/usr/bin:/sbin:/bin LC_ALL=C.UTF-8 DEBIAN_FRONTEND=noninteractive

NAME=pi-gpio-dashboard
APP=/opt/$NAME
CLONE=/opt/$NAME-src
STATE=/var/lib/$NAME
DEFAULTS=/etc/default/$NAME
SVC=$NAME
UNIT=/etc/systemd/system/$SVC.service
SUDOERS=/etc/sudoers.d/092-$NAME
HELPER=/usr/local/sbin/$NAME-dht-overlay
PWHELPER=/usr/local/sbin/$NAME-passwort
PORTHELPER=/usr/local/sbin/$NAME-port
PWALIAS=/usr/local/sbin/$NAME-password
LOG=/var/log/$NAME-install.log
MANIFEST_DIR=/var/lib/$NAME-install
MANIFEST=$MANIFEST_DIR/manifest
PKG_RE='^[a-z0-9][a-z0-9.+-]{0,99}$'
MARK="$NAME service"
SVC_USER=gpiodash
DRY=0; DATA=0; PKGS=0; CONFIG=0
DONE=(); KEPT=(); ERRORS=()

usage() {
    cat <<'HELP'
sudo bash uninstall.sh [Optionen / options]
  Ohne Optionen: Dienst, Programm, eigener Klon, Portdatei, sudo-Regel, Hilfsskript, Install-Log und
  Dienstbenutzer entfernen. Daten in /var/lib/pi-gpio-dashboard bleiben.
  Without options: remove service, program, own clone, port file, sudo rule, helper, install log and
  service user. Data in /var/lib/pi-gpio-dashboard stays.
  --daten       auch die Daten (Geräteliste, Messwerte) / also the data (device list, measurements)
  --pakete      auch Pakete, die install.sh neu installiert hat (laut Manifest)
                also packages install.sh newly installed (from its manifest)
  --config      auch eigene Zeilen in config.txt (DHT22, --uart), Sicherung vorher
                also own lines in config.txt (DHT22, --uart), backup first
  --dry-run     nur anzeigen, nichts ändern / show only, change nothing
  -h, --help    diese Hilfe / this help
Fremde Software wird nie angefasst / other software is never touched.
HELP
}
for arg in "$@"; do
    case $arg in
        --daten|--data) DATA=1 ;;
        --pakete|--packages) PKGS=1 ;;
        --config) CONFIG=1 ;;
        --dry-run) DRY=1 ;;
        --yes) ;;                       # wie bei install.sh ohne Wirkung / no effect
        -h|--help) usage; exit 0 ;;
        *) echo "[FEHLER] Unbekannte Option: $arg | ERROR: unknown option" >&2; usage >&2; exit 2 ;;
    esac
done
if [ $DRY = 0 ] && [ "$(id -u)" != 0 ]; then echo "[FEHLER] Bitte mit sudo starten (oder --dry-run) | ERROR: please run with sudo" >&2; exit 1; fi

act() {         # $1 Beschreibung, Rest: Befehl
    local text=$1; shift
    if [ $DRY = 1 ]; then echo "[würde | would] $text"; DONE+=("$text"); return 0; fi
    if "$@" >/dev/null 2>&1; then echo "[weg | removed] $text"; DONE+=("$text")
    else echo "[FEHLER | ERROR] $text"; ERRORS+=("$text"); fi
}
keep() { echo "[bleibt | kept] $1"; KEPT+=("$1"); }
own_file() { [ -f "$1" ] && [ ! -L "$1" ] && grep -qF "$NAME" "$1"; }
own_dir() { [ -d "$1" ] && [ ! -L "$1" ] && { [ -f "$1/.$NAME" ] || { [ -f "$1/app.py" ] && [ -f "$1/gpio_pins.py" ]; }; }; }
own_user() {
    [ "$(getent passwd "$SVC_USER" | cut -d: -f5 | cut -d, -f1)" = "$MARK" ] && [ "$(id -u "$SVC_USER")" -lt 1000 ]
}

echo "== uninstall.sh $( [ $DRY = 1 ] && echo '(Probelauf | dry run)' ) $(hostname) $(date -Is)"

# Pakete laut Manifest vor dem Löschen der Daten lesen
MANIFEST_PKGS=""
manifest_trusted() {    # nur root darf die Liste geschrieben haben: Ordner und Datei root-eigen, für andere nicht schreibbar
    local x
    for x in "$MANIFEST_DIR" "$MANIFEST"; do
        [ -e "$x" ] && [ ! -L "$x" ] || return 1
        [ "$(stat -c %u "$x")" = 0 ] || return 1
        [ $(( 0$(stat -c %a "$x") & 022 )) = 0 ] || return 1
    done
}
if [ -f "$MANIFEST" ]; then
    if manifest_trusted; then
        MANIFEST_PKGS=$(awk '$1 == "pkg" {print $2}' "$MANIFEST" | grep -E "$PKG_RE" | sort -u | tr '\n' ' ')
    else
        echo "[WARN] $MANIFEST ist nicht root-eigen oder für andere schreibbar, wird nicht benutzt | not trusted, ignored"
        MANIFEST=""
    fi
fi

# Dienst
if systemctl cat "$SVC" >/dev/null 2>&1; then
    act "Dienst $SVC anhalten und abschalten | stop and disable" systemctl disable --now "$SVC"
fi
if [ -e "$UNIT" ]; then
    if own_file "$UNIT"; then act "$UNIT" rm -f "$UNIT"; else keep "$UNIT (stammt nicht von install.sh | not created by install.sh)"; fi
fi
[ $DRY = 1 ] || systemctl daemon-reload

# Dateien und Ordner
for f in "$DEFAULTS" "$SUDOERS" "$HELPER" "$PORTHELPER" "$PWHELPER" "$PWALIAS"; do
    [ -e "$f" ] || continue
    if own_file "$f"; then act "$f" rm -f "$f"; else keep "$f (stammt nicht von install.sh | not created by install.sh)"; fi
done
for d in "$APP" "$APP.new" "$APP.old" "$CLONE"; do
    [ -e "$d" ] || continue
    if own_dir "$d"; then act "$d" rm -rf --one-file-system "$d"; else keep "$d (gehört nicht zu $NAME | not ours)"; fi
done
[ ! -f "$LOG" ] || act "$LOG" rm -f "$LOG"

# Dienstbenutzer, nur den von install.sh angelegten
if getent passwd "$SVC_USER" >/dev/null; then
    if own_user; then act "Benutzer | user $SVC_USER" userdel "$SVC_USER"; else keep "Benutzer | user $SVC_USER (nicht von install.sh | not created by install.sh)"; fi
fi

# Pakete aus dem Manifest, nur mit --pakete, nur wenn apt nichts anderes mitnehmen würde
if [ $PKGS = 1 ]; then
    if [ -z "${MANIFEST_PKGS// /}" ]; then
        keep "Pakete: kein Manifest $MANIFEST | packages: no manifest"
    else
        list=$(for p in $MANIFEST_PKGS; do dpkg-query -W -f '${db:Status-Abbrev}' "$p" 2>/dev/null | grep -q '^ii' && echo "$p"; done | tr '\n' ' ')
        if [ -n "${list// /}" ]; then
            # shellcheck disable=SC2086
            sim=$(apt-get -s purge $list 2>&1) || sim=""
            others=$(awk '/^(Remv|Purg) / {print $2}' <<<"$sim" | grep -vxF -f <(tr ' ' '\n' <<<"$list" | sed '/^$/d') || true)
            if [ -z "$sim" ]; then keep "Pakete: apt-Simulation gescheitert | apt simulation failed"
            elif [ -n "$others" ]; then keep "Pakete $list: apt würde auch entfernen | apt would also remove: $(tr '\n' ' ' <<<"$others")"
            else
                # shellcheck disable=SC2086
                act "Pakete | packages: $list" apt-get -o DPkg::Lock::Timeout=120 purge -y $list
            fi
        fi
        act "$MANIFEST_DIR (Paketliste | package list)" rm -rf --one-file-system "$MANIFEST_DIR"
    fi
elif [ -d "$MANIFEST_DIR" ]; then
    keep "$MANIFEST_DIR (Paketliste für --pakete | package list for --pakete)"
fi

# Daten
if [ -d "$STATE" ]; then
    if [ $DATA = 1 ]; then act "$STATE (Daten | data)" rm -rf --one-file-system "$STATE"
    else keep "$STATE (Geräteliste, Messwerte; löschen mit --daten | device list, measurements; delete with --daten)"; fi
fi

# config.txt: nur eigene Zeilen, nur mit --config
CFG=/boot/firmware/config.txt; [ -f "$CFG" ] || CFG=/boot/config.txt
if [ $CONFIG = 1 ] && [ -f "$CFG" ]; then
    # Eigene Blöcke: "[all]" / "# gpio-app..." / Eintrag, so schreiben sie install.sh und das Hilfsskript.
    new=$(awk '
        { l[NR] = $0 }
        END {
            for (i = 1; i <= NR; i++) {
                if (l[i] == "[all]" && l[i+1] ~ /^# gpio-app/ && l[i+2] != "") { i += 2; continue }
                print l[i]
            }
        }' "$CFG")
    if [ "$new" != "$(cat "$CFG")" ]; then
        diff <(cat "$CFG") <(printf '%s\n' "$new") | sed -n 's/^< /    - /p'
        if [ $DRY = 1 ]; then echo "[würde | would] eigene Zeilen aus $CFG"; DONE+=("$CFG")
        else
            cp -p "$CFG" "$CFG.$(date +%Y%m%d-%H%M%S).uninstall.bak"
            printf '%s\n' "$new" > "$CFG"
            echo "[weg | removed] eigene Zeilen aus $CFG (Sicherung | backup .uninstall.bak, Neustart nötig | restart needed)"
            DONE+=("$CFG")
        fi
    fi
elif [ -f "$CFG" ] && grep -q '^# gpio-app' "$CFG"; then
    keep "eigene Zeilen in $CFG (entfernen mit --config | remove with --config)"
fi

echo
echo "================ Zusammenfassung | summary $( [ $DRY = 1 ] && echo '(Probelauf, nichts geändert | dry run, nothing changed)' ) ================"
echo "Entfernt | removed: ${#DONE[@]}"
for x in "${DONE[@]}"; do echo "  - $x"; done
echo "Bleibt | kept: ${#KEPT[@]}"
for x in "${KEPT[@]}"; do echo "  ! $x"; done
if [ ${#ERRORS[@]} -gt 0 ]; then
    echo "Fehler | errors: ${#ERRORS[@]}"
    for x in "${ERRORS[@]}"; do echo "  x $x"; done
fi
echo "Fremde Software unverändert | other software unchanged (Webserver, Datenbanken, Docker, gpioapp ...)"
[ ${#ERRORS[@]} = 0 ]
exit
}
