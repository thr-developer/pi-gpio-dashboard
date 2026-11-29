[English](README.md) | **Deutsch**

# pi-gpio-dashboard

von **thr-developer**

Sensoren und Ausgänge am Raspberry Pi im Browser einrichten, messen und schalten: `http://<hostname>/`

**→ [Installation in 8 Schritten](docs/installation.de.md)** mit `install.sh`

![Dashboard mit Pinplan, Ausgängen und Sensoren (Beispieldaten)](docs/dashboard-light-de.png)

Dunkle Ansicht: [docs/dashboard-dark-de.png](docs/dashboard-dark-de.png). Die Bilder zeigen Beispieldaten.

> **Warnung:** Es gibt keine Anmeldung. Jeder im selben Netz kann Ausgänge schalten und die Konfiguration ändern.
> Nur in einem vertrauten lokalen Netz betreiben, nie ins Internet stellen und keine Ports im Router freigeben.

## Funktionen

- Dashboard hell und dunkel, läuft auch ohne Internet (Bootstrap liegt bei, siehe [THIRD-PARTY.md](THIRD-PARTY.md))
- Oberfläche auf Deutsch und Englisch
- Pinplan der Stiftleiste (40 Pins), belegte Pins werden angezeigt, zur Auswahl stehen nur freie
- Sensoren: DHT22 (Temperatur, Luftfeuchte), MH-Z19C (CO₂), DS18B20 (Temperatur, 1-Wire)
- Eingänge (GPIO In): Taster, Schalter, Reedkontakte, PIR, Wassersensoren, Endschalter; optional einen Ausgang umschalten
- Ausgänge mit Timer (10 ms bis 24 h) und Startwert nach dem Hochfahren
- JSON-Schnittstellen je Gerät zum Lesen, Messen und Bedienen ([docs/api.de.md](docs/api.de.md))
- Freiwilliges Passwort (unter Einstellungen; vergessen: `sudo pi-gpio-dashboard-passwort --reset`), API-Schlüssel, Home Assistant
  per MQTT mit Discovery ([docs/home-assistant.de.md](docs/home-assistant.de.md))
- Verlauf in SQLite, ältere Werte werden verdichtet
- Neue Gerätetypen nur mit einem Skript und einem Eintrag in `sensors.json`
- Für Raspberry Pi Zero W bis Pi 4, Pi 5 ungetestet: [Modelle](docs/models.de.md)

## Technik

Python 3 mit Flask, pinctrl, pyserial und SQLite. HTML, CSS und JavaScript ohne Framework, Bootstrap für Dialoge. Ausgeliefert mit waitress,
systemd als Dienst. Raspberry Pi OS.

## Aufbau

| Datei | Aufgabe |
|---|---|
| `sensors.json` | Katalog: welche Gerätetypen es gibt |
| `sensors/` | Ein Python-Skript je Gerätetyp |
| `configuration.json` | Welches Gerät an welchem Pin hängt. Schreibt das Dashboard, liegt nicht in Git |
| `app.py` | Flask-Anwendung, Seite und allgemeine Endpunkte |
| `devices.py` | Geräte-API des Dashboards |
| `runner.py` | Prüft Eingaben und startet die Skripte |
| `startup.py` | Setzt die Ausgänge nach dem Hochfahren auf ihren Startwert |
| `timers.py` | Schaltet Ausgänge und schaltet sie nach einer Dauer wieder aus |
| `db.py` | Messwerte in SQLite |
| `poller.py` | Misst alle Sensoren jede Minute, speichert in SQLite |
| `templates/`, `static/` | Dashboard |
| `deploy/` | Vorlagen für Dienst und Datenbank |

Design-Entscheidungen: [docs/design-decisions.de.md](docs/design-decisions.de.md).

## Neuen Gerätetyp hinzufügen

1. Skript in `sensors/` ablegen. Es bekommt die Attribute in der Reihenfolge aus `sensors.json`
   als Argumente (Pins als BCM-Nummer, ausgelassene optionale Werte als leeren Text) und gibt
   genau ein JSON-Objekt aus, im Fehlerfall `{"error": "..."}`:

   ```python
   #!/usr/bin/env python3
   import json, subprocess, sys

   try:
       gpio = sys.argv[1]
       subprocess.run(["pinctrl", "set", gpio, "ip", "pu"], check=True)
       level = subprocess.run(["pinctrl", "lev", gpio], capture_output=True, text=True, check=True).stdout.strip()
       print(json.dumps({"pressed": "nein" if level == "1" else "ja"}))
   except Exception as e:
       print(json.dumps({"error": str(e)}))
   ```

2. Eintrag in `sensors.json`:

   ```json
   "taster": {
     "name": "Taster",
     "type": "sensor",
     "script": "sensors/taster.py",
     "sensorId": "taster",
     "attributes": {
       "pin": { "type": "integer", "gpio": true, "static": true, "label": "Pin" }
     },
     "return": {
       "pressed": { "type": "string", "label": "Gedrückt" }
     }
   }
   ```

3. Dashboard neu laden. Ein Neustart ist nicht nötig.

### Felder in `sensors.json`

| Feld | Bedeutung |
|---|---|
| `short`, `summary`, `icon` | Kachel im Dashboard: Kurzname, Beschreibung, Symbol |
| `type` | `sensor` wird automatisch gemessen, alles andere (z. B. `out`) nur auf Knopfdruck |
| `script` | Pfad relativ zum Projekt |
| `max` | Höchstzahl je Pi |
| `diagnose` | `true`: Das Skript versteht auch `--diagnose` und liefert jeden Schritt in `checks` (Selbsttest auf der Karte) |
| `uarts` | MH-Z19C: UART je Anschluss und Modell (`pi4`, `pi5`, `other`) mit `config` und `device` |
| `timeout` | Sekunden, Vorgabe 15 |
| `inprocess` | `true`: Die App ruft `run(args, quick)` im Skript direkt auf, statt es zu starten |
| `startup` | Startwert nach dem Hochfahren: `{"attribute": "start", "control": "state", "values": {"0": "off", "1": "on"}}` |
| `retries`, `retry_delay` | Wiederholungen nach einem Fehler und Pause in Sekunden |
| `thresholds` | Grenzwerte je Messwert: `{"co2": {"warning": 1000, "critical": 2000}}` |
| `attributes` | Eingaben, siehe unten |
| `return` | Ergebnisfelder mit `type`, `unit`, `label`, optional `labels` je Wert |

| Feld eines Attributs | Bedeutung |
|---|---|
| `type` | `integer`, `float`, `string` oder `array` (Auswahl aus `values`) |
| `gpio` | `true`: physischer Pin, wird auf Doppelbelegung geprüft |
| `static` | `true`: beim Einrichten festgelegt. `false`: Bedienelement. Die erste Auswahl wird zu Schaltflächen |
| `argument` | `false`: nur Einstellung, wird dem Skript nicht übergeben |
| `pins` | Liste der zulässigen Pins. Fehlt sie, sind alle nutzbaren erlaubt. |
| `overlay` | Overlay für diesen Pin (z. B. `dht11`), die App trägt ihn in `config.txt` ein |
| `widget` | `switch` (mit `on`, `off`, `read`) oder `timer` (Dauer in ms, `aliases`: frühere Namen) |
| `label`, `labels` | Anzeigenamen des Feldes und seiner Werte |
| `default`, `min`, `max`, `optional` | Vorgabe, Grenzen, darf leer bleiben |
| `example` | Beispielwert eines Bedienelements für die Schnittstellen im Dashboard |
| `when` | Feld gilt nur bei diesen Werten eines früheren Feldes, z. B. `{"connection": ["pwm"]}` |
| `pinsBy`, `labelBy` | Zulässige Pins oder Beschriftung abhängig von einem früheren Feld: `{"connection": {"pwm": [...]}}` |
| `boards` | Auswahlwerte nur auf diesen Modellen: `{"uart_7_29": ["pi4", "pi5"]}` |
| `history` | `false`: zählt nicht für den Verlauf, er bleibt bei einer Änderung erhalten |
| `suggest` | `serial-usb`: bietet angeschlossene USB-Seriell-Adapter an |

## Dokumentation

| Thema | Datei |
|---|---|
| Installation | [docs/installation.de.md](docs/installation.de.md) |
| Unterstützte Modelle | [docs/models.de.md](docs/models.de.md) |
| Hardware und Verkabelung | [docs/hardware.de.md](docs/hardware.de.md) |
| Konfiguration | [docs/configuration.de.md](docs/configuration.de.md) |
| Schnittstellen (API) | [docs/api.de.md](docs/api.de.md) |
| Home Assistant (MQTT) | [docs/home-assistant.de.md](docs/home-assistant.de.md) |
| Betrieb und Updates | [docs/operation.de.md](docs/operation.de.md) |
| Fehlersuche | [docs/troubleshooting.de.md](docs/troubleshooting.de.md) |
| Sicherheit | [docs/security.de.md](docs/security.de.md), [SECURITY.de.md](SECURITY.de.md) |
| Mitmachen, Änderungen | [CONTRIBUTING.de.md](CONTRIBUTING.de.md), [CHANGELOG.de.md](CHANGELOG.de.md) |

## Installation

Schritt für Schritt: **[Installation in 8 Schritten](docs/installation.de.md)**. Das Skript `install.sh` richtet alles ein.

## Entstehung

Konzept, Anforderungen und Tests von thr-developer, umgesetzt mit KI-Unterstützung (Claude). Entscheidungen und Gründe stehen in
[docs/design-decisions.de.md](docs/design-decisions.de.md).

## Autor & Kontakt

Entwickelt von thr-developer – https://github.com/thr-developer. Fragen, Ideen und Fehler bitte als Issue im Repo.

Wer das Projekt nutzt oder weiterentwickelt: Über einen Link zurück auf
<https://github.com/thr-developer/pi-gpio-dashboard> freuen wir uns. Das ist eine Bitte, keine Pflicht.

## Lizenz

Copyright (C) 2026 thr-developer – GPL-3.0-only, siehe [LICENSE](LICENSE).
