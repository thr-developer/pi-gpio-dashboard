[English](CHANGELOG.md) | **Deutsch**

# Änderungen

## Unveröffentlicht

- Oberfläche, Meldungen und Doku auf Deutsch und Englisch
- Messwerte in SQLite statt MariaDB, mit Umstiegsskript
- Ausgänge über pinctrl statt pigpio
- MH-Z19C über UART an Pin 8/10, Zusatz-UARTs bei Pi 4 und Pi 5 (Pin 7/29, 24/21, 32/33), PWM an jedem freien GPIO (libgpiod) oder einen USB-Seriell-Adapter. Angeboten wird nur, was das Modell hat, die UART trägt die App in `config.txt` ein
- Selbsttest für den MH-Z19C auf der Karte und als `/api/devices/<id>/diagnose`: nennt den Schritt, der scheitert, statt still zu scheitern
- DHT22 über den Kernel-Treiber
- MQTT / Home Assistant als geführte Einrichtung in zwei Schritten (Broker finden, Anmelden), danach nur der Zustand; „Verbinden“ testet, speichert und schaltet ein. Port, TLS, Präfixe, QoS, Intervall, Retain und Discovery unter „Erweiterte Einstellungen“
- Zustand im Kopf jedes Bereichs: Port mit Adresse, API-Schlüssel und MQTT eingerichtet (grün) oder nicht (rot); Erklärung, wofür der API-Schlüssel da ist
- Passwort: Zustand im Kopf des Bereichs und darunter, grüner Haken „Passwort gesetzt“ oder roter Hinweis ohne Passwort
- Einstellungen: alle Bereiche eingeklappt (ein Link wie `/settings#port` öffnet den Bereich), Port-Auswahl zeigt immer den aktuellen Port, Auswahl und Knopf auf einer Linie
- Befehle in der Oberfläche (z. B. `sudo pi-gpio-dashboard-passwort --reset`, Hinweise im Selbsttest, Fehlermeldungen) stehen in einem grauen Feld; ein Klick auf das Feld oder das Kopier-Symbol kopiert den Befehl, auch über http
- `install.sh` richtet alles ein und aktualisiert, eigener Dienstbenutzer, Programm in `/opt`
- `install.sh` löscht keine bestehende Software: nichts deinstallieren, `apt-get install --no-remove`, Abbruch bei fremden Dateien an den Zielpfaden, `--uninstall` entfernt nur Eigenes. `--purge-old`, `--purge-old-packages`, `--old-dir` und `--yes` entfernt, Handarbeit in `docs/installation.de.md`
- Eigene Namen: Dienst `pi-gpio-dashboard`, Daten `/var/lib/pi-gpio-dashboard`, Portdatei `/etc/default/pi-gpio-dashboard`, sudo-Regel `092-pi-gpio-dashboard`, Hilfsskript `pi-gpio-dashboard-dht-overlay`. Ältere Einrichtungen (`gpioapp`, `/var/lib/gpio-app`) werden durch Kopieren übernommen, die Originale bleiben. Dienste an denselben Pins werden gemeldet, nicht angehalten
- `install.sh` wertet `apt-get update` aus: Netzfehler und kaputte Hauptquellen brechen ab, eine kaputte Fremdquelle gibt nur eine Warnung (Datei und URL), `--disable-broken-sources` benennt sie nach `*.disabled` um
- Datei `VERSION`, `install.sh --version`, unbekannte Optionen werden mit dem Stand des Skripts gemeldet
- `install.sh` installiert ohne Rückfrage: Bestandsaufnahme und Plan (apt-Simulation samt Upgrades), dann Installation, Vorhandenes wird übersprungen; Zusammenfassung mit Gemachtem, Übersprungenem und Hinweisen. Port 80 oder automatisch der erste freie von 8000 bis 8005. Läuft genauso mit `curl | sudo bash`, `--dry-run` nur Plan, `--yes` ohne Wirkung. Fremde Dienste werden nie gestoppt, gestartet oder deaktiviert, Pakete nie entfernt. Neu installierte Pakete stehen in `/var/lib/pi-gpio-dashboard-install/manifest` (nur root, 0700/0600; `uninstall.sh` vertraut nur einer root-eigenen Liste mit gültigen Paketnamen; die frühere Liste im Datenordner wird nicht übernommen)
- Behoben: `install.sh` brach beim Erzeugen des Einrichtungscodes ab und rollte zurück (SIGPIPE unter `pipefail` im Hilfsskript); ein Fehler beim Code warnt jetzt nur
- Behoben: `install.sh` bricht nicht mehr mit „df: /opt: No such file or directory“ ab, wenn /opt fehlt; fehlende Systemordner werden angelegt (root, 755)
- Behoben: `install.sh` startet den Pi ohne `--reboot` nicht mehr neu (mit `--uart` nur Hinweis „Neustart nötig“)
- `uninstall.sh` (auch `install.sh --uninstall`): entfernt ohne Rückfrage nur, was `install.sh` angelegt hat; `--daten`, `--pakete` (Manifest), `--config`, `--dry-run`
- Behoben: `install.sh` überschreibt seine eigenen Variablen nicht mehr mit `/etc/os-release`
- Neue Oberfläche: Kacheln, Schalter, Timer, Dialoge und Meldungen mit Bootstrap, Erklärungen im Pinplan
- DHT22-Pin wird von der App eingetragen, Knopf zum Neustart
- `/history/load` begrenzt auf 20 000 Werte, `/history/save` entfernt, Meldungen vereinheitlicht
- Zulässige Pins je Gerätetyp, falsche Pins werden abgelehnt oder markiert
- pigpio und pigpiod werden nicht mehr gebraucht
- Ausgeliefert mit waitress auf Port 80, ohne Apache, Gzip in der App
- Startwert für Ausgänge nach dem Hochfahren
- Timer für Ausgänge in Millisekunden (10 ms bis 24 h), abbrechbar, Restzeit auf der Karte. `on` mit `ms` antwortet sofort
- Datenbank-Anmeldung über den Linux-Benutzer, kein Passwort im Repo
- Lese-Schnittstellen je Gerät, Pinplan, Verlauf mit Verdichtung
- Dokumentation in `docs/`, Lizenz GPL-3.0

### Anmeldung, Einstellungen, Home Assistant

- Freiwilliges Passwort ohne Benutzernamen; das erste Passwort mit einmaligem Einrichtungscode aus `install.sh`, zurücksetzen mit `sudo pi-gpio-dashboard-passwort --reset`. Warnband ohne Passwort
- Neue Seite Einstellungen: Passwort, API-Schlüssel (Bearer, nur Hash gespeichert), MQTT / Home Assistant mit Discovery, Verbindungstest und Status
- API-Schlüssel ohne Namen heißen `homeassistant - TT.MM.JJJJ HH:MM`; ältere Schlüssel ohne Namen werden so angezeigt
- Sichtbarer Name überall „pi-gpio-dashboard“ (Seitentitel, Überschriften, README) statt „GPIO-App“
- Einstellungen in der Kopfzeile als Drei-Punkte-Symbol (⋮) statt Textlink; Zurück-Link auf der Seite Einstellungen „← pi-gpio-dashboard“
- Das Warnband ohne Passwort lässt sich pro Browser verbergen („Verbergen“); „Warnband wieder anzeigen“ auf der Seite Einstellungen. Wird ein Passwort später wieder entfernt, erscheint es erneut
- Das Warnband ohne Passwort steht jetzt unten bei „Gerät hinzufügen“ statt oben unter der Kopfzeile
- Port auf der Seite Einstellungen anzeigen und wechseln: nur 80 oder 8000 bis 8005 (Auswahl, keine freie Eingabe, Backend prüft dieselbe Liste), belegte Ports gesperrt, Bestätigung mit neuer Adresse, mit Passwort nur nach Anmeldung, nie mit API-Schlüssel. Hilfsskript `pi-gpio-dashboard-port` (sudo-Regel mit genau diesen sieben Werten) wechselt als eigene systemd-Unit, wartet bis 30 s auf Antwort und stellt sonst den alten Port wieder her; die Seite folgt auf die neue Adresse oder zurück. `install.sh` wählt selbst nur noch 80 oder 8000 bis 8005, installiert Hilfsskript und Regel, `uninstall.sh` entfernt sie. `GPIO_APP_ALLOWED_HOSTS` mit Port gilt für jeden Port
- Neuer Gerätetyp **GPIO In** (neben GPIO Out) für Taster, Schalter, Reedkontakte, PIR, Wassersensoren und Endschalter: Pull-up/Pull-down/keiner, invertiert, Entprellzeit, Modus Taster (zählt Drücke) oder Schalter, optional einen Ausgang umschalten bzw. mitschalten. Die App überwacht den Pin ständig (libgpiod, sonst pinctrl). Home Assistant: `binary_sensor`, im Modus Taster dazu `event` und Geräteauslöser. Frühere Taster-Geräte (`taster`/`button` aus dem README-Beispiel) laufen als GPIO In im Modus Taster weiter, Verlauf und `unique_id` bleiben
- Lesen (`/api/values`, `/value`, `/history`, `/apis`) bleibt ohne Anmeldung möglich, auch mit Passwort
- **Achtung, geändert:** Schalten nur per POST. `GET /api/devices/<id>/run?state=on` und `GET /sensor/gpioout/<pin>?state=on` antworten mit 405; GET misst nur oder liest (`?state=status`). `/sensor/gpioout/<pin>` nur für eingerichtete Ausgänge
- Immer aktiv: Host-Prüfung (`GPIO_APP_ALLOWED_HOSTS`), Herkunftsprüfung und CSRF-Token für Änderungen aus dem Browser, kein Einbetten, keine internen Einzelheiten in Fehlermeldungen
- `install.sh` installiert auch `python3-paho-mqtt` und das Hilfsskript `pi-gpio-dashboard-passwort`, zeigt den Einrichtungscode; `uninstall.sh` entfernt das Hilfsskript

### Tests und CI

- Automatische Tests mit pytest in `tests/`, ohne Raspberry Pi: pinctrl und die sudo-Hilfsskripte sind nachgebildet, MQTT ist ersetzt, libgpiod und serielle Ports werden nie geöffnet, Systemdateien wie `config.txt` werden nie angefasst. Geprüft werden `sensors.json`, die Eingabeprüfung samt belegter Pins, Anmeldung und API-Schlüssel, Messwerte und Verdichtung in SQLite sowie die Übersetzungen
- GitHub Actions führt die Tests bei jedem Push und Pull Request mit Python 3.11 (Bookworm) und 3.13 (Trixie) aus; Test-Badge in der README
- `requirements-dev.txt` für Entwicklung und CI, `requirements.txt` für den Pi bleibt unverändert
- `CLAUDE.md` mit den Regeln für KI-Agenten
- Das Verhalten der App ändert sich nicht

## Offen

- Ausgänge über pinctrl an echten Pins testen
- MH-Z19C und DHT22 mit echten Sensoren testen
- MH-Z19C über Zusatz-UART, PWM und USB mit echten Sensoren testen
