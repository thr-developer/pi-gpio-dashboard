[English](configuration.md) | **Deutsch** · [← Übersicht](../README.de.md)

# Konfiguration

| Datei | Inhalt | In Git |
|---|---|---|
| `sensors.json` | Katalog der Gerätetypen. Wird bei jeder Änderung neu gelesen | ja |
| `configuration.json` | Eingerichtete Geräte und Pins. Legt das Dashboard an | nein |
| `/var/lib/pi-gpio-dashboard/messwerte.db` | Messwerte (SQLite) | nein |
| `/var/lib/pi-gpio-dashboard/auth.json` | Passwort-Hash und Hashes der API-Schlüssel | nein |
| `/var/lib/pi-gpio-dashboard/settings.json` | MQTT-Einstellungen (samt MQTT-Passwort, 0600) | nein |
| `.startwerte` | Merkt sich das letzte Hochfahren | nein |
| `.timer` | Laufende Timer, damit ein Neustart nur der App sie fortsetzt | nein |

## Geräte

Im Dashboard unter „Gerät hinzufügen“. Zur Wahl stehen nur freie Pins. Ein Ausgang hat einen Startwert (0 oder 1), er wird
nach jedem Hochfahren gesetzt, nicht bei einem Neustart nur der App. Beispiel für die Pins: [hardware.de.md](hardware.de.md).

Die Dauer eines Ausgangs steht auf seiner Karte unter „Timer“ in Millisekunden (leer: dauerhaft) und in `configuration.json`.

`configuration.json` nicht von einem anderen Pi kopieren, wenn dort etwas anderes angeschlossen ist.

## Zulässige Pins

In `sensors.json` steht je Pin-Feld unter `pins`, welche Pins erlaubt sind. Die Oberfläche bietet nur diese an, die
Schnittstelle lehnt andere mit 400 ab. Ein bereits eingetragenes Gerät mit einem anderen Pin bleibt erhalten, zeigt aber
„Pin … nicht zulässig“, bis man es bearbeitet. Ab Werk:

| Typ | Pins |
|---|---|
| MH-Z19C | je nach Anschluss (`pinsBy`): UART RX 10/TX 8, Zusatz-UARTs 29/7, 21/24, 33/32 (Pi 4, Pi 5), PWM alle GPIO-Pins außer 27 und 28, USB keiner |
| DHT22 | alle GPIO-Pins außer 27 und 28. Die App trägt den Pin selbst in `config.txt` ein, aktiv nach einem Neustart |
| GPIO Out | alle GPIO-Pins außer 27 und 28 |
| GPIO In | alle GPIO-Pins außer 27 und 28 |
| DS18B20 | keine Eingabe, der Pin steht in `config.txt` |

Ein Pin, den 1-Wire belegt, wird nicht angeboten. Welche UART es auf welchem Modell gibt, steht in `sensors.json` unter `uarts` des
MH-Z19C: Eintrag in `config.txt` und Adresse des UART-Bausteins, über die die App die Gerätedatei findet.

## Datenbank

SQLite, kein Server und kein Passwort. Den Ordner legt der Dienst an (`StateDirectory`).

Messwerte bleiben 730 Tage. Werte, die älter als 30 Tage sind, werden zu einem Mittelwert je 10 Minuten verdichtet. Die
Tabellen und diese Aufgaben legt und erledigt die App selbst.

## Umgebungsvariablen (im Dienst `pi-gpio-dashboard`)

| Variable | Vorgabe | Bedeutung |
|---|---|---|
| `GPIO_APP_HOST` | `*` | Adresse, auf der die App lauscht. `*` ist IPv4 und IPv6 |
| `GPIO_APP_ALLOWED_HOSTS` | leer | Weitere Hostnamen oder Adressen für die Host-Prüfung (Komma), `*` für alle. In `/etc/default/pi-gpio-dashboard` |
| `GPIO_APP_DB` | `/var/lib/gpio-app/messwerte.db`, im Dienst `/var/lib/pi-gpio-dashboard/messwerte.db` | Datei mit den Messwerten |
| `GPIO_APP_OVERLAY_HELPER` | `/usr/local/sbin/gpio-app-dht-overlay`, im Dienst `/usr/local/sbin/pi-gpio-dashboard-dht-overlay` | Hilfsskript für DHT22-Einträge in `config.txt` |
| `GPIO_APP_PORT` | `80` | Port. Unter 1024 nur mit `CAP_NET_BIND_SERVICE` (steht in der Dienst-Vorlage) |
| `GPIO_APP_STATE` | Programmordner, im Dienst `/var/lib/pi-gpio-dashboard` | Ordner für `configuration.json`, `.startwerte`, `.timer` |

## Sprache

Die Oberfläche folgt der Sprache des Browsers, der Umschalter oben ändert sie. Die Schnittstelle antwortet in der Sprache aus
`?lang=de|en` oder dem Header `Accept-Language`, ohne beides auf Deutsch.

## Neuer Gerätetyp

Skript in `sensors/` und Eintrag in `sensors.json`, siehe [README, „Neuen Gerätetyp hinzufügen“](../README.de.md#neuen-gerätetyp-hinzufügen).
