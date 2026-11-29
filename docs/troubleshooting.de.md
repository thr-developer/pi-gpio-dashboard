[English](troubleshooting.md) | **Deutsch** · [← Übersicht](../README.de.md)

# Fehlersuche

| Anzeichen | Ursache und Abhilfe |
|---|---|
| Alles dauert lange | Normal, der Zero W hat einen Kern. Nicht unterbrechen. Ein Skript darf 15 Sekunden brauchen. Reicht das nicht, in `sensors.json` beim Typ `"timeout"` erhöhen (kein Neustart nötig) |
| Seite lädt über `….local` langsam (Windows, rund 11 s) | Namensauflösung am PC, nicht der Pi. Die IP-Adresse des Pi verwenden |
| SSH findet den Namen nicht | Ein paar Minuten warten, IP-Adresse aus dem Router nehmen, WLAN muss 2,4 GHz sein |
| DHT22 liefert manchmal nichts | Normal, die App versucht es bis zu dreimal. Dauerhaft: Verkabelung prüfen, siehe [hardware.de.md](hardware.de.md) |
| DHT22: „Kein DHT22 an GPIO…“ | Pi noch nicht neu gestartet oder der Pin ließ sich nicht in `config.txt` eintragen |
| MH-Z19C setzt aus | Normal, die App misst bis zu zweimal nach. Sonst auf der Karte „Selbsttest“ drücken: Er nennt den Schritt, der scheitert (UART nicht in `config.txt`, Neustart nötig, serielle Konsole, Zugriff, keine Antwort, Prüfsumme, keine PWM-Flanken, PWM-Periode, Wert außerhalb des Bereichs) |
| 1-Wire: kein `28-…`, Einträge `00-…` | Die Datenleitung liegt auf LOW: Widerstand fehlt oder Verdrahtung falsch. Vor dem Umstecken Pi ausschalten |
| `pinctrl fehlt` | Paket `raspi-utils-core` installieren |
| `Kein Zugriff auf /dev/serial0` | Benutzer in die Gruppe `dialout`, oder Dienst-Vorlage nicht aktuell |
| `Pin … nicht zulässig` | Gerät bearbeiten und einen erlaubten Pin wählen |
| `unable to open database file` | Ordner `/var/lib/pi-gpio-dashboard` fehlt oder gehört nicht `gpiodash`, Dienst-Vorlage prüfen |
| `database is locked` | Ein anderes Programm hält die Datei offen, z. B. eine Kopie mit einem Werkzeug. Beenden und neu versuchen |
| Passwort vergessen | Auf dem Pi: `sudo pi-gpio-dashboard-passwort --reset`, danach unter Einstellungen mit dem angezeigten Einrichtungscode ein neues festlegen |
| „Unbekannter Hostname“ (400) | Die Seite wurde unter einem Namen geöffnet, den der Pi nicht kennt. In `/etc/default/pi-gpio-dashboard` als `GPIO_APP_ALLOWED_HOSTS=name` eintragen, dann `sudo systemctl restart pi-gpio-dashboard` |
| „Sicherheitsprüfung fehlgeschlagen“ (403) | Seite neu laden (neues CSRF-Token). Skripte: POST ohne Browser oder mit API-Schlüssel |
| Alte GET-Links schalten nicht mehr (405) | Schalten geht nur per POST, siehe [api.de.md](api.de.md) |
| `Address already in use` im Protokoll | Ein anderer Webserver (z. B. Apache) belegt Port 80 |
