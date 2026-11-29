[English](installation.md) | **Deutsch** · [← Übersicht](../README.de.md)

# Installation in 8 Schritten

Befehle mit „PC“ im Titel gehören in die PowerShell unter Windows, alle anderen in die SSH-Verbindung zum Pi. Einzeln
kopieren und warten, bis der vorige fertig ist. `<hostname>` steht für den Namen des eigenen Pi. Der Benutzer auf dem Pi
darf beliebig heißen, unten steht `pi` als Beispiel.

Welche Modelle getestet sind, steht in [models.de.md](models.de.md).

> **Stand:** Die Schritte sind noch nicht auf einem frischen Gerät durchgespielt. Stimmt etwas nicht, bitte als Issue melden.

> [!TIP]
> **Schnellstart:** Raspberry Pi OS läuft schon und die SSH-Verbindung steht? Dann genügt ein Befehl
> (Einzelheiten in [Schritt 5](#5-programm-einrichten)):
>
> ```bash
> curl -fsSL https://raw.githubusercontent.com/thr-developer/pi-gpio-dashboard/main/install.sh | sudo bash
> ```

**Inhalt:** [1. Was man braucht](#1-was-man-braucht) · [2. SD-Karte](#2-sd-karte-vorbereiten-pc) · [3. Erster Start](#3-erster-start) ·
[4. config.txt](#4-schnittstellen-in-configtxt) · [5. Programm](#5-programm-einrichten) · [6. Browser](#6-im-browser-einrichten) ·
[7. Prüfen](#7-prüfen-und-häufige-fehler) · [8. Updates](#8-updates) · [Ältere Fassung](#umstieg-von-einer-älteren-fassung) ·
[Deinstallieren](#deinstallieren)

## 1. Was man braucht

- Raspberry Pi Zero W, Zero 2 W, 3 oder 4 (Pi 5 ungetestet)
- microSD-Karte mit mindestens 16 GB und passendes Netzteil
- PC mit [Raspberry Pi Imager](https://www.raspberrypi.com/software/)
- WLAN (beim Zero W nur 2,4 GHz)
- Sensoren nach Bedarf: DHT22, MH-Z19C, DS18B20 (dazu ein Widerstand 4,7 kΩ)

## 2. SD-Karte vorbereiten (PC)

SSH-Schlüssel anzeigen:

```powershell
Get-Content "$env:USERPROFILE\.ssh\id_ed25519.pub"
```

Kommt ein Fehler, erst einen Schlüssel erzeugen (alle Fragen mit Enter) und den Befehl wiederholen:

```powershell
ssh-keygen -t ed25519
```

Die Zeile, die mit `ssh-ed25519` beginnt, kopieren. Nur die Datei mit `.pub` weitergeben.

Im Raspberry Pi Imager das eigene Modell wählen und als System **Raspberry Pi OS Lite**:

| Modell | System |
|---|---|
| Zero W, Zero, Pi 1 | Lite **32-bit**, 64 Bit läuft dort nicht |
| Zero 2 W, Pi 3, Pi 4, Pi 5 | Lite **64-bit** |

Bei „Betriebssystem anpassen“:

| Einstellung | Wert |
|---|---|
| Hostname | frei wählbar, im Netz nur einmal |
| Benutzername | **`pi`** (Beispiel) |
| Passwort | selbst wählen, für `sudo` |
| WLAN und Land | eigenes Netz, eigenes Land |
| SSH | nur mit öffentlichem Schlüssel, kopierte Zeile einfügen |

Schreiben, Karte auswerfen, in den Pi stecken.

## 3. Erster Start

Pi einschalten und einige Minuten warten. Dann verbinden (PC):

```powershell
ssh pi@<hostname>.local
```

Die Frage beim ersten Mal mit `yes` bestätigen. Geht der Name nicht, die IP-Adresse aus dem Router verwenden.

System aktualisieren. Auf kleinen Geräten dauert das lange:

```bash
sudo apt update
```

```bash
sudo systemd-run --unit=aktualisieren -E DEBIAN_FRONTEND=noninteractive apt-get -y upgrade
```

Warten, bis dieser Befehl `inactive` meldet (`failed` heißt Fehler, siehe `journalctl -u aktualisieren`):

```bash
systemctl is-active aktualisieren
```

## 4. Schnittstellen in config.txt

Nur für MH-Z19C und DS18B20. Den DHT22 trägt die App später selbst ein. Nur, was man braucht. Öffnen:

```bash
sudo nano /boot/firmware/config.txt
```

Am Ende unter `[all]` eintragen:

```
[all]
# DS18B20 (1-Wire) an GPIO17 (Pin 11), nicht an einem Pin eines DHT22
dtoverlay=w1-gpio,gpiopin=17
# MH-Z19C an Pin 8 und 10
enable_uart=1
```

Für den MH-Z19C zusätzlich die serielle Konsole ausschalten:

```bash
sudo raspi-config nonint do_serial_cons 1
```

Auf Modellen mit Bluetooth hilft bei Aussetzern `dtoverlay=disable-bt`. Das schaltet Bluetooth ab.

Neu starten und wieder verbinden:

```bash
sudo reboot
```

Prüfen, welche Pins das System kennt:

```bash
ls -d /proc/device-tree/dht11@* /sys/bus/iio/devices/iio:device* /sys/bus/w1/devices/28-* /dev/serial0 2>/dev/null
```

## 5. Programm einrichten

**Weg A – erst lesen (empfohlen):** herunterladen, ansehen, dann ausführen (für den MH-Z19C mit `--uart`). Das Skript holt das Programm selbst:

```bash
curl -fsSLO https://raw.githubusercontent.com/thr-developer/pi-gpio-dashboard/main/install.sh
```

```bash
less install.sh
```

```bash
sudo bash install.sh
```

**Weg B – ein Befehl** (geht auch ohne Terminal):

```bash
curl -fsSL https://raw.githubusercontent.com/thr-developer/pi-gpio-dashboard/main/install.sh | sudo bash
```

Mit einem MH-Z19C an Pin 8/10:

```bash
curl -fsSL https://raw.githubusercontent.com/thr-developer/pi-gpio-dashboard/main/install.sh | sudo bash -s -- --uart
```

**Weg C – offline oder mit eigenen Änderungen:** einen Checkout oder ein ausgepacktes Paket auf den Pi legen und dort
`sudo bash install.sh` starten. Liegen Programmdateien neben dem Skript, nimmt es diese, sonst klont es nach
`/opt/pi-gpio-dashboard-src`.

> [!NOTE]
> Am Ende zeigt das Skript eine Zusammenfassung mit der Adresse der Seite und dem **Einrichtungscode** für das Passwort (Schritt 6).

Das Skript geht von einem bestehenden System aus, dessen Aufbau es nicht kennt. Es installiert die App mit allen Dateien **ohne
Rückfrage** und überspringt, was schon vorhanden ist:

1. **Bestandsaufnahme und Plan:** System, fehlende Pakete mit apt-Simulation (`apt-get -s install --no-remove`, zeigt auch Upgrades
   und Abhängigkeiten), Dienstbenutzer, Pfade, systemd-Unit, sudo-Regel, zu kopierende Daten, Port, fremde Dienste.
2. **Installation:** `apt-get update` und fehlende Pakete (`apt-get install --no-remove`, vorhandene werden übersprungen), Programm und
   Python-Umgebung (venv, pip), Dienstbenutzer `gpiodash`, Datenordner mit Kopie früherer Daten (nie überschrieben), Unit, Portdatei,
   sudo-Regel und Hilfsskript, `systemctl enable` und Start des eigenen Dienstes, Prüfung, dass die Seite antwortet.
3. **Zusammenfassung:** was gemacht wurde, was als vorhanden übersprungen wurde, Warnungen und Hinweise mit Befehlen.

Ohne Terminal (`curl | sudo bash`) läuft es genauso. `--dry-run` zeigt nur den Plan und geht auch ohne `sudo` (Ordner anderer
Benutzer sind dann nicht lesbar).

**Nie angefasst:** Fremde Dienste (`gpioapp` einer älteren Fassung, `pigpiod`, Webserver, Datenbanken) werden nie gestoppt, gestartet,
deaktiviert oder deinstalliert. Sie stehen in der Zusammenfassung mit dem Befehl zum Selbst-Ausführen. Pakete werden nur dazu
installiert, nie entfernt. Pakete, die das Skript neu installiert hat, stehen in `/var/lib/pi-gpio-dashboard-install/manifest` (nur root darf schreiben), damit
`uninstall.sh --pakete` genau diese entfernen kann. `config.txt` und die serielle Konsole ändert es nur mit `--uart`, Paketquellen nur
mit `--disable-broken-sources`, neu gestartet wird nur mit `--reboot`. Gibt es einen seiner Zielpfade schon und stammt er nicht von
ihm, bricht es mit einer Meldung ab. Eine alte Fassung entfernt man von Hand: [Alte Fassung entfernen](#alte-fassung-entfernen).

Angelegt werden: Dienstbenutzer `gpiodash` (ohne Login, Gruppen `gpio` und `dialout`), Programm `/opt/pi-gpio-dashboard`, Dienst
`pi-gpio-dashboard`, Datenordner `/var/lib/pi-gpio-dashboard`, Portdatei `/etc/default/pi-gpio-dashboard`, sudo-Regel
`/etc/sudoers.d/092-pi-gpio-dashboard` mit dem Hilfsskript `/usr/local/sbin/pi-gpio-dashboard-dht-overlay`
([security.de.md](security.de.md)), Protokoll `/var/log/pi-gpio-dashboard-install.log`. Der Login-Benutzer, SSH und das Netzwerk
bleiben unverändert. Erneut ausführen heißt aktualisieren, der eigene Dienst wird dabei neu gestartet. Antwortet er danach nicht, läuft
wieder die vorige Fassung.

**Paketquellen:** `apt-get update` wird ausgewertet. Sind die Hauptquellen (debian.org, raspbian.org, raspberrypi.com/.org) nicht
erreichbar, bricht das Skript ab und zeigt die letzte apt-Ausgabe (Netz, DNS, Uhrzeit prüfen). Eine einzelne kaputte Fremdquelle
(ungültige oder abgelaufene Signatur, fehlender Schlüssel, 404) wird mit Datei und URL gemeldet, das Skript macht mit einer Warnung
weiter. Mit `--disable-broken-sources` wird so eine Datei nach `*.disabled` umbenannt (Sicherung, nichts wird gelöscht). Die
Hauptdatei `/etc/apt/sources.list` und Dateien, die auch eine Hauptquelle enthalten, werden nie umbenannt.

| Option | Wirkung |
|---|---|
| `--dry-run` | Nur Bestandsaufnahme und Plan, nichts ändern |
| `--uart` | Zusätzlich: serielle Schnittstelle für den MH-Z19C, `enable_uart=1` und serielle Konsole aus. Danach neu starten |
| `--port N` | Fester Port. Fehler, wenn er belegt ist |
| `--repo URL`, `--branch NAME` | Andere Quelle oder anderer Zweig, wenn das Skript das Programm selbst holt |
| `--user NAME` | Name des Dienstbenutzers, Vorgabe `gpiodash` |
| `--disable-broken-sources` | Kaputte Fremd-Paketquellen nach `*.disabled` umbenennen |
| `--reboot` | Am Ende neu starten |
| `--uninstall` | Wie `uninstall.sh`, siehe [Deinstallieren](#deinstallieren) |
| `--version` | Zeigt den Stand des Skripts (Datei `VERSION`) |

Eine unbekannte Option beendet das Skript mit Meldung und Stand. `--yes` wird angenommen, hat aber keine Wirkung mehr. Die Optionen
`--purge-old`, `--purge-old-packages` und `--old-dir` gibt es nicht mehr.

**Port:** 80, wenn er frei ist und kein anderer Webserver läuft (apache2, nginx, lighttpd, caddy), sonst automatisch der erste freie
von 8000 bis 8005. Ein früher gespeicherter Port bleibt. `--port N` legt ihn fest. Der Port steht in `/etc/default/pi-gpio-dashboard` und
am Ende in der Adresse.

**Port später wechseln:** Seite **Einstellungen** → **Port der Seite**. Zur Wahl stehen nur 80 und 8000 bis 8005, belegte Ports sind
gesperrt. Mit Passwort nur nach der Anmeldung, nicht mit API-Schlüssel. Nach der Bestätigung (zeigt die neue Adresse) trägt das
Hilfsskript `/usr/local/sbin/pi-gpio-dashboard-port` den Port ein und startet nur den eigenen Dienst neu. Es läuft dafür als eigene
systemd-Unit `pi-gpio-dashboard-port` und wartet bis zu 30 Sekunden, ob die Seite auf dem neuen Port antwortet. Sonst stellt es den alten
Port wieder her und startet erneut. Die Seite wechselt von selbst auf die neue Adresse oder kehrt zur alten zurück. Protokoll:
`journalctl -t pi-gpio-dashboard-port`. Von Hand geht es genauso: `sudo pi-gpio-dashboard-port 8001`.

## 6. Im Browser einrichten

`http://<hostname>/` öffnen, oder `http://<IP-Adresse>/`. Unter „Gerät hinzufügen“ Typ und Pin wählen. Zur Wahl stehen nur
zulässige, freie Pins. Bei einem neuen DHT22-Pin zeigt die Karte „Wird nach dem nächsten Neustart aktiv“ mit einem Knopf. Ein
Ausgang hat einen Startwert (0 oder 1), er wird nach jedem Hochfahren gesetzt. Verkabelung:
[hardware.de.md](hardware.de.md). Einstellungen: [configuration.de.md](configuration.de.md).

**Passwort (freiwillig):** Ohne Passwort ist die Seite offen, ein Warnband weist darauf hin. Zum Festlegen **Einstellungen** öffnen (Link
oben) und den **Einrichtungscode** eingeben, den `install.sh` in der Zusammenfassung zeigt (erneut anzeigen mit
`sudo pi-gpio-dashboard-passwort --code`). Passwort vergessen? Auf dem Pi:

```bash
sudo pi-gpio-dashboard-passwort --reset
```

Das entfernt das Passwort und zeigt einen neuen Einrichtungscode. Home Assistant und MQTT richtet man ebenfalls unter Einstellungen ein:
[home-assistant.de.md](home-assistant.de.md).

> **Warnung:** Nur im eigenen Netz betreiben, keine Freigabe im Router. Mehr: [security.de.md](security.de.md).

## 7. Prüfen und häufige Fehler

Siehe [operation.de.md](operation.de.md) und [troubleshooting.de.md](troubleshooting.de.md).

```bash
systemctl is-active pi-gpio-dashboard
```

```bash
curl -s http://127.0.0.1/api/values
```

## 8. Updates

Das Skript erneut ausführen, es holt den neuen Stand selbst. In einem eigenen Checkout vorher `git pull --ff-only`.

```bash
sudo bash install.sh
```

Eigene Daten (`configuration.json`, `.startwerte`, Messwerte) bleiben.

## Umstieg von einer älteren Fassung

Einrichtungen mit früheren Namen dieses Projekts werden durch **Kopieren** übernommen, die Originale bleiben unverändert:

- Geräteliste `configuration.json` und `.startwerte` aus dem Ordner des alten Dienstes `gpioapp` (sein `GPIO_APP_STATE` oder
  Arbeitsordner), aus `/var/lib/gpio-app` und aus einem Checkout neben `install.sh`
- Messwerte `/var/lib/gpio-app/messwerte.db` (Kopie über SQLite, samt WAL-Datei)
- der Port aus `/etc/default/gpio-app`, wenn er frei ist

Vorhandene Dateien in `/var/lib/pi-gpio-dashboard` werden nie überschrieben. install.sh fasst den alten Dienst nie an. Ihn vorher selbst abschalten,
sonst nutzen beide dieselben Pins und der neue bekommt einen anderen Port:

```bash
sudo systemctl disable --now gpioapp
```

```bash
sudo bash install.sh
```

Messwerte aus MariaDB (sehr alte Fassung) überträgt `deploy/migrate_mariadb_to_sqlite.py` mit
`GPIO_APP_DB=/var/lib/pi-gpio-dashboard/messwerte.db`.

## Alte Fassung entfernen

`install.sh` löscht nichts. Läuft die neue Fassung und sind die Daten geprüft, kann man die alte von Hand entfernen. Jeden Befehl
vorher lesen, Gelöschtes ist weg.

1. Alte Dienste abschalten (hält sie an, löscht nichts):

   ```bash
   sudo systemctl disable --now gpioapp pigpiod
   ```

2. Prüfen, welche Pakete gehen würden. Nur weitermachen, wenn die Liste nichts enthält, was noch gebraucht wird:

   ```bash
   apt-get -s purge pigpio pigpiod python3-pigpio
   ```

   Apache und MariaDB nur, wenn sonst nichts sie nutzt (`ls /etc/apache2/sites-enabled /var/www`, `sudo mariadb -e 'SHOW DATABASES'`):

   ```bash
   apt-get -s purge apache2 mariadb-server
   ```

3. Pakete entfernen (dieselbe Liste wie geprüft):

   ```bash
   sudo apt-get purge pigpio pigpiod python3-pigpio
   ```

4. Reste früherer Fassungen, erst nach Ansehen (`ls -la`, `cat`):

   ```bash
   sudo rm /etc/systemd/system/gpioapp.service /etc/default/gpio-app /etc/sudoers.d/092-gpio-app /etc/sudoers.d/091-gpio-update /usr/local/sbin/gpio-app-dht-overlay
   ```

   ```bash
   sudo systemctl daemon-reload
   ```

   Der alte Programmordner der älteren Fassung, `/var/lib/gpio-app`, die MariaDB-Datenbank `sensors`
   und der alte Benutzer bleiben, bis sicher ist, dass die Daten übernommen sind.

## Deinstallieren

`uninstall.sh` (neben `install.sh`, auch `install.sh --uninstall`) entfernt ohne Rückfrage nur, was `install.sh` angelegt hat: Dienst
`pi-gpio-dashboard` (anhalten, abschalten, Unit), `/opt/pi-gpio-dashboard`, `/opt/pi-gpio-dashboard-src`,
`/etc/default/pi-gpio-dashboard`, sudo-Regel, Hilfsskript, Install-Protokoll und den Dienstbenutzer `gpiodash` (nur, wenn das Skript ihn
angelegt hat). Dateien, die nicht von `install.sh` stammen, bleiben und werden gemeldet. Fremde Software wird nie angefasst.

```bash
sudo bash uninstall.sh
```

| Option | Wirkung |
|---|---|
| `--daten` | Auch die Daten in `/var/lib/pi-gpio-dashboard` löschen (Geräteliste, Messwerte). Ohne bleiben sie |
| `--pakete` | Auch die Pakete entfernen, die `install.sh` neu installiert hat (Manifest), nur wenn apt sonst nichts mitnimmt |
| `--config` | Auch eigene Zeilen in `config.txt` entfernen (DHT22, `--uart`), Sicherung vorher. Danach neu starten |
| `--dry-run` | Nur anzeigen, nichts ändern |
