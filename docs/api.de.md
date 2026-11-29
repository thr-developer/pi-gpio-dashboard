[English](api.md) | **Deutsch** · [← Übersicht](../README.de.md)

# Schnittstellen (API)

Pins sind physische Pinnummern (1 bis 40). Fehler kommen als `{"error": "..."}`, in der Sprache aus
`?lang=de|en` oder dem Header `Accept-Language` (ohne beides Deutsch).
Die Anmeldung ist freiwillig, siehe [Anmeldung und API-Schlüssel](#anmeldung-und-api-schlüssel). CORS gilt nur für die
Lese-Schnittstellen.

## Werte lesen (für andere Geräte)

Liefert den zuletzt gemessenen Wert (die App misst jede Minute) und fragt den Sensor **nicht** zusätzlich ab.
`<id>` steht im Dashboard beim Gerät unter „JSON-Schnittstellen“ und in `/api/apis`. Sie bleibt beim Bearbeiten gleich.
Das Dashboard zeigt eine kurze Auswahl, hier stehen alle.

| Methode | Pfad | Zweck |
|---|---|---|
| GET | `/api/values` | Letzte Werte aller Geräte |
| GET | `/api/devices/<id>/value` | Letzter Wert eines Geräts |
| GET | `/api/devices/<id>/value/<feld>` | Ein Feld, z. B. `temperature`, `humidity`, `co2` |
| GET | `/api/devices/<id>/value/<feld>?format=text` | Nur der Wert als Text |
| GET | `/api/devices/<id>/history?hours=24` | Verlauf, höchstens 300 Punkte, bis 17520 Stunden |
| GET | `/api/devices/<id>/apis` | Schnittstellen dieses Geräts |
| GET | `/api/apis` | Schnittstellen aller Geräte |

`timestamp` ist Unix-Zeit in Millisekunden, `age_s` das Alter in Sekunden. Ist `error` gesetzt, schlug der letzte
Versuch fehl und `values` ist der letzte gültige Stand. Nach einem Neustart kommt bis zur ersten Messung 503.

Beispiel `/api/devices/mhz19c-10-8/value`:

```json
{"id": "mhz19c-10-8", "name": "MH-Z19C (CO2)", "sensorId": "mhz19c", "values": {"co2": 1150},
 "units": {"co2": "ppm"}, "timestamp": 1795557000000, "age_s": 12.4, "warning": null, "error": null}
```

## Geräte

| Methode | Pfad | Zweck |
|---|---|---|
| GET | `/api/types` | Gerätetypen, nutzbare Pins mit GPIO-Nummer, Pinplan (`header`), Fehler in `sensors.json` |
| GET | `/api/devices` | Eingerichtete Geräte mit letztem Ergebnis |
| POST | `/api/devices` | Hinzufügen: `sensorId`, `values`, optional `label` (201) |
| PUT | `/api/devices/<id>` | Ändern: `values`, `label`. `values` beim Ausgang: `pin` und `start` (`"0"` oder `"1"`, als Text, fehlt es: `"0"`) |
| PUT | `/api/devices/<id>/duration` | Dauer für das Dashboard speichern: `{"ms": 1500}`, `null` heißt dauerhaft. Schaltet nichts |
| DELETE | `/api/devices/<id>` | Entfernen |
| GET, POST | `/api/devices/<id>/run` | Messen oder bedienen, siehe Beispiele. **Schalten nur per POST**, GET misst nur oder liest (`?state=status`) |
| GET, POST | `/api/devices/<id>/diagnose` | Selbsttest eines Sensors mit `"diagnose": true` (MH-Z19C): `ok`, `message`, `checks` (jeder Schritt mit `ok` und `message`), `data`, `needsReboot`. Fragt den Sensor ab, schaltet nichts. Das letzte Ergebnis steht in `/api/devices` als `diagnosis` |

POST und PUT erwarten JSON. Fehler: 400 (ungültige Eingabe), 404 (nicht gefunden), 409 (Pin belegt),
415 (kein JSON), 500 (Skriptfehler), 502 (Messung fehlgeschlagen), 503 (Verlauf nicht verfügbar),
504 (Zeitüberschreitung).

## Beispiele

`<pi>` ist der Hostname des eigenen Pi. Fertige Adressen mit der richtigen ID stehen im Dashboard beim Gerät.

**Lesen**

```
curl http://<pi>/api/devices/dht22-7/value
curl "http://<pi>/api/devices/dht22-7/value/temperature?format=text"
```

**Neu messen** (fragt den Sensor ab, der Wert steht danach auch unter `/value`)

```
http://<pi>/api/devices/dht22-7/run
http://<pi>/api/devices/mhz19c-10-8/run
```

**Zustand lesen per GET**

```
http://<pi>/api/devices/<id>/run?state=status
```

**Bedienen per POST** (Schalten per GET antwortet mit 405)

```
curl -X POST -H "Content-Type: application/json" -d "{\"state\": \"on\"}" http://<pi>/api/devices/<id>/run
curl -X POST -H "Content-Type: application/json" -d "{\"state\": \"on\", \"ms\": 1000}" http://<pi>/api/devices/<id>/run
curl -X POST -H "Authorization: Bearer <Schlüssel>" -H "Content-Type: application/json" -d "{\"state\": \"off\"}" http://<pi>/api/devices/<id>/run
```

Antwort: `{"data": {"state": "on"}, "warning": null}`

**Dauer** `ms` (10 bis 86400000, also 10 ms bis 24 h) gilt für `on`. Die Antwort kommt sofort und enthält `remaining_ms`, der Server
schaltet den Ausgang selbst wieder aus. Ohne `ms` (oder mit `0`) bleibt er an; die im Dashboard gespeicherte Dauer gilt nicht für andere
Aufrufe. `off` bricht den Timer sofort ab, erneutes `on` mit `ms` startet ihn neu, `on` ohne `ms` schaltet dauerhaft ein, `status` ändert
nichts. Der frühere Name `switchback` (ebenfalls Millisekunden) gilt weiter. `/value` und `/api/values` enthalten `remaining_ms` (`null`
ohne Timer).

Sehr kurze Zeiten sind nicht genau: Jedes Schalten startet `pinctrl`, auf kleinen Modellen kann der Impuls länger sein als verlangt.

**Geändert:** Frühere Fassungen schalteten auch per GET (`?state=on`). Seitdem geht Schalten nur per POST, damit Link-Vorschauen und
fremde Seiten nicht schalten können. Alte Skripte und Lesezeichen anpassen.

**Python**

```python
import requests
wert = requests.get("http://<pi>/api/devices/mhz19c-10-8/value", timeout=5).json()
print(wert["values"]["co2"], wert["units"]["co2"], wert["age_s"])
requests.post("http://<pi>/api/devices/<id>/run", json={"state": "on"}, timeout=20)
```

**Home Assistant** (`configuration.yaml`)

```yaml
rest:
  - resource: http://<pi>/api/devices/dht22-7/value
    scan_interval: 60
    sensor:
      - name: "Temperatur Pi"
        value_template: "{{ value_json['values']['temperature'] }}"
        unit_of_measurement: "°C"
rest_command:
  ausgang_ein:
    url: http://<pi>/api/devices/<id>/run
    method: POST
    headers:
      Authorization: "Bearer <Schlüssel>"     # nur mit Passwort nötig
    content_type: application/json
    payload: '{"state": "on"}'
```

## Anmeldung und API-Schlüssel

Ohne Passwort ist die API offen. Die Lese-Schnittstellen oben (`/api/values`, `/value`, `/history`, `/apis`) bleiben auch mit
Passwort ohne Anmeldung lesbar. Sonst braucht mit Passwort jede Anfrage die Sitzung des Dashboards oder einen API-Schlüssel im Header
`Authorization: Bearer <Schlüssel>` (auf der Seite Einstellungen erzeugen). Ändernde Anfragen aus einem Browser brauchen das
CSRF-Token der Seite und müssen von der eigenen Seite kommen; mit API-Schlüssel ist das nicht nötig. Unbekannte Hostnamen werden
abgelehnt (400). Siehe [security.de.md](security.de.md).

| Methode | Pfad | Zweck |
|---|---|---|
| GET | `/api/auth/status` | `passwordSet`, `loggedIn`, `csrf`, Liste der API-Schlüssel (ohne den Schlüssel) |
| POST | `/api/auth/login` | `{"password": "..."}` (auch die Seite `/login`) |
| POST | `/api/auth/logout` | Abmelden |
| POST | `/api/auth/password` | Festlegen `{"setupCode": "...", "new": "..."}`, ändern `{"old": "...", "new": "..."}`, entfernen `{"old": "...", "new": ""}` |
| POST | `/api/auth/keys` | Schlüssel erzeugen `{"label": "..."}`, die Antwort enthält ihn einmal |
| DELETE | `/api/auth/keys/<id>` | Schlüssel löschen |
| GET, PUT | `/api/settings/mqtt` | MQTT-Einstellungen (ohne Passwort, nur `passwordSet`) und Status |
| POST | `/api/settings/mqtt/test` | Verbindung einmal testen |
| GET | `/api/settings/mqtt/status` | MQTT-Status |

## Sensoren direkt (früheres Format)

| Methode | Pfad | Zweck |
|---|---|---|
| GET | `/sensors` | Inhalt der `sensors.json` |
| GET | `/sensor/<id>/<pin>[/<pin2>]` | Messen, z. B. `/sensor/dht22/7`. Header `X-Warning` bei Grenzwerten |
| GET | `/sensor/gpioout/<pin>?state=status` | Zustand eines eingerichteten Ausgangs lesen |
| POST | `/sensor/gpioout/<pin>?state=on&ms=5000` | Eingerichteten Ausgang schalten (`ms` oder früher `switchback`, antwortet sofort) |

## System, Konfiguration, Verlauf

| Methode | Pfad | Zweck |
|---|---|---|
| GET | `/` | Dashboard |
| GET | `/system/status` | CPU-Temperatur und Status |
| GET | `/system/time` | Uhrzeit (UTC) |
| GET | `/configuration/load` | Konfiguration lesen |
| POST | `/configuration/save` | Konfiguration ersetzen, Liste `tasks` ist Pflicht |
| GET | `/history/load?sensor_id=...&since=...` | Verlauf nach Typ; `since` als Unix-ms oder ISO-8601. Höchstens 20 000 Werte, sonst 400 |
| POST | `/api/system/reboot` | Pi neu starten, JSON `{"confirm": true}` |
