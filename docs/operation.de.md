[English](operation.md) | **Deutsch** · [← Übersicht](../README.de.md)

# Betrieb und Updates

## Prüfen

Nach einem Neustart:

```bash
sudo reboot
```

Dienste, erwartet `active`:

```bash
systemctl is-active pi-gpio-dashboard
```

Fehlgeschlagene Dienste, erwartet leer:

```bash
systemctl --failed
```

Webserver, erwartet `200`:

```bash
curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1/
```

Gerätetypen, erwartet `"error": null` (in der Datei `sensors.json`) und der richtige Name unter `board`:

```bash
curl -s http://127.0.0.1/api/types
```

Werte nach zwei Minuten, erwartet aktuelle `values` je Sensor:

```bash
curl -s http://127.0.0.1/api/values
```

1-Wire (wenn vorhanden), erwartet ein Eintrag `28-…`:

```bash
ls /sys/bus/w1/devices/
```

Fehler im Protokoll, erwartet keine Ausgabe:

```bash
journalctl -u pi-gpio-dashboard --since -10min | grep Traceback
```

Auslastung, erwartet über 50 MB verfügbar und `throttled=0x0`:

```bash
free -m; uptime; vcgencmd get_throttled
```

Im Browser `http://<hostname>/`: Dashboard mit Pinplan (40 Pins), je Sensor „Jetzt messen“. Nach fünf Minuten zeigt „Verlauf“ eine Kurve.

## Aktualisieren

Das Skript holt den neuen Stand selbst, in einem eigenen Checkout vorher `git pull --ff-only`:

```bash
sudo bash install.sh
```

Eigene Daten (`configuration.json`,
`.startwerte`, `/var/lib/pi-gpio-dashboard/messwerte.db`) liegen nicht in Git und bleiben.

## Protokolle

`journalctl -u pi-gpio-dashboard -f` zeigt die laufende App. Lange Befehle auf kleinen Geräten vom SSH entkoppeln (`systemd-run`),
damit ein Verbindungsabbruch nicht schadet, und nicht mehrere Installationen gleichzeitig laufen lassen. Auf einem Zero 2 W
ist das System einmal während `apt` neu gestartet, die Ursache ist ungeklärt (vermutlich der Hardware-Watchdog bei wenig
Arbeitsspeicher).

## Sicherung der Messwerte

Die Datei im laufenden Betrieb nicht einfach kopieren. Mit `sqlite3` (Paket `sqlite3`) entsteht eine saubere Kopie:

```bash
sudo -u gpiodash sqlite3 /var/lib/pi-gpio-dashboard/messwerte.db ".backup '/var/lib/pi-gpio-dashboard/sicherung.db'"
```

## Deinstallieren

`sudo bash uninstall.sh` entfernt nur, was `install.sh` angelegt hat, die Daten bleiben ohne `--daten`. Einzelheiten:
[installation.de.md](installation.de.md#deinstallieren).

## Passwort vergessen

```bash
sudo pi-gpio-dashboard-passwort --reset
```

Entfernt das Passwort und zeigt einen neuen Einrichtungscode; unter Einstellungen ein neues festlegen. API-Schlüssel und
MQTT-Einstellungen bleiben.
