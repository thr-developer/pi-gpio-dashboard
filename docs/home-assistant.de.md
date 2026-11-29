[English](home-assistant.md) | **Deutsch** · [← Übersicht](../README.de.md)

# Home Assistant (MQTT)

Der Pi schickt seine Geräte per MQTT an Home Assistant. Mit Discovery erscheinen sie von selbst: ein Home-Assistant-Gerät je Pi (Name =
Hostname), darunter jeder Ausgang als Schalter, jeder Messwert als Sensor (Temperatur, Luftfeuchte, CO₂) und der Selbsttest als
Diagnose-Sensor. Ausgänge lassen sich aus Home Assistant schalten.

## 1. Home Assistant (z. B. Home Assistant Green)

1. **Mosquitto-Broker:** Einstellungen → Add-ons → Add-on-Store → „Mosquitto broker“ → Installieren → Starten, „Beim Booten starten“
   einschalten.
2. **Benutzer für den Pi:** Einstellungen → Personen → Benutzer (erweiterter Modus an) → Benutzer hinzufügen, z. B. `pi-gpio`, mit
   Passwort. Mosquitto akzeptiert Home-Assistant-Benutzer.
3. **MQTT-Integration:** Einstellungen → Geräte & Dienste. Meist schlägt Home Assistant „MQTT“ selbst vor → Konfigurieren. Sonst
   „Integration hinzufügen“ → MQTT → Broker `core-mosquitto`.

## 2. In der App

Seite **Einstellungen** → **MQTT / Home Assistant**. Die Einrichtung geht in zwei Schritten, jeder zeigt nur, was gerade nötig ist:

1. **Broker finden:** Adresse von Home Assistant, Vorgabe `homeassistant.local` (sonst seine IP-Adresse). „Weiter“ prüft, ob dort ein
   Broker antwortet.
2. **Anmelden:** der Benutzer aus Schritt 2 oben (Vorgabe `pi-gpio`) und sein Passwort. „Verbinden“ testet die Anmeldung, speichert
   und schaltet MQTT ein. Das Passwort wird nie wieder angezeigt, nur „gesetzt“.

Danach zeigt der Bereich nur noch den Zustand (auch im eingeklappten Kopf): Status (verbunden, getrennt oder der Fehler), die letzte Nachricht, „Ausschalten“ und „Einrichtung ändern“.

Alles Übrige steht unter **Erweiterte Einstellungen** und muss meist nicht geändert werden:

| Feld | Vorgabe |
|---|---|
| Port | `1883` (mit TLS meist `8883`) |
| TLS | im Heimnetz aus; an mit eigenem Zertifikat: CA-Datei auf dem Pi, „nicht prüfen“ nur zum Testen |
| Client-ID | `pi-gpio-dashboard-<Hostname>` |
| Topic-Präfix | `pi-gpio-dashboard/<Hostname>` |
| Home-Assistant-Discovery | an, Discovery-Präfix `homeassistant` |
| Retain | an (Home Assistant sieht nach einem Neustart den letzten Wert) |
| QoS, Intervall | 1, 60 Sekunden |

## Topics

| Topic | Inhalt |
|---|---|
| `<Präfix>/availability` | `online` / `offline` (Last Will) |
| `<Präfix>/<Gerät>/state` | letzte Werte als JSON, z. B. `{"temperature": 21.4, "humidity": 48}` oder `{"state": "on"}` |
| `<Präfix>/<Gerät>/set` | Befehl für Ausgänge: `ON`, `OFF` oder JSON `{"state": "ON", "ms": 1000}` (1 s an) |
| `<Präfix>/<Gerät>/diagnosis` | Selbsttest `{"ok": true, "message": "..."}` |
| `<Präfix>/<Gerät>/event` | Eingang im Modus Taster: `{"event_type": "press"}` je Tastendruck, nicht gehalten |
| `homeassistant/.../config` | Discovery-Einträge; beim Löschen eines Geräts wieder entfernt |

Eingänge (GPIO In) erscheinen als `binary_sensor` (an = gedrückt bzw. geschlossen). Im Modus Taster kommen eine `event`-Entität
„Tastendruck“ und ein Geräteauslöser (für Automationen) dazu. Frühere Taster-Geräte behalten ihre `unique_id`.

Befehle schalten nur eingerichtete Ausgänge, über dieselbe Logik wie das Dashboard (auch der Timer). Werte gehen im Intervall und gleich
nach Änderungen raus.

## Ohne MQTT: REST mit API-Schlüssel

Auf der Seite Einstellungen einen Schlüssel erzeugen (nur einmal sichtbar). Die Seite zeigt ein fertiges Beispiel für `rest_command` und
einen REST-Sensor. Schalten nur per POST, Header `Authorization: Bearer <Schlüssel>`. Siehe auch [api.de.md](api.de.md).

## Probleme

| Status | Ursache |
|---|---|
| „Keine Antwort vom Broker“ | Adresse oder Port falsch, Add-on nicht gestartet, Firewall, TLS auf einem Port ohne TLS |
| „Broker lehnt ab“ | Benutzer oder Passwort falsch |
| „python3-paho-mqtt fehlt“ | `install.sh` erneut ausführen |
| Geräte erscheinen nicht | Discovery aus, oder der Discovery-Präfix ist nicht `homeassistant` |
