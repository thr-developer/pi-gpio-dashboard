[English](security.md) | **Deutsch** · [← Übersicht](../README.de.md)

# Sicherheit

Die App ist für ein **vertrautes lokales Netz** gedacht. Nicht ins Internet stellen, keine Ports im Router freigeben; ein Zugang von
außen gehört hinter ein VPN.

## Passwort (freiwillig)

- **Nur Passwort, kein Benutzername.** Festlegen auf der Seite **Einstellungen** (Link oben). Ohne Passwort bleibt alles offen, das
  Dashboard zeigt dann ein Warnband: „Kein Passwort gesetzt – jeder im Netz kann alles steuern“. „Verbergen“ blendet es nur in diesem
  Browser aus; zurück über die Seite Einstellungen („Warnband wieder anzeigen“) und wenn ein Passwort später wieder entfernt wird.
- **Erstes Passwort:** braucht den einmaligen **Einrichtungscode**, den `install.sh` in der Zusammenfassung zeigt. Nach Benutzung ist er
  ungültig.
- **Ändern oder entfernen** (auf leer setzen) auf der Seite Einstellungen, dafür ist das aktuelle Passwort nötig.
- **Passwort vergessen?** Auf dem Pi:

  ```bash
  sudo pi-gpio-dashboard-passwort --reset
  ```

  Das entfernt das Passwort und zeigt einen neuen Einrichtungscode. API-Schlüssel und Einstellungen bleiben.
- Gespeichert wird nur ein Hash (scrypt, sonst PBKDF2) in `/var/lib/pi-gpio-dashboard/auth.json` (0600, Dienstbenutzer). Fehlversuche
  werden je Adresse gebremst (ab dem dritten exponentiell, höchstens 5 Minuten).
- Das Sitzungs-Cookie ist `HttpOnly` und `SameSite=Lax` (`Secure` bei HTTPS). Das Geheimnis ist zufällig, in
  `/var/lib/pi-gpio-dashboard/.session-key` (0600).

**Lesen bleibt immer offen,** auch mit Passwort: `GET /api/values`, `/api/devices/<id>/value[/<feld>]`, `/history`, `/apis` und
`GET /sensor/gpioout/<pin>?state=status`. Jeder im Netz kann Messwerte und Geräte-IDs lesen. Alles Ändernde (Schalten, Geräte,
Einstellungen, Neustart, Selbsttest) braucht die Anmeldung oder einen API-Schlüssel.

## API-Schlüssel (Home Assistant & Co.)

Auf der Seite Einstellungen erzeugen und löschen, im Klartext **nur einmal** sichtbar (Kopierknopf), gespeichert nur als Hash. Ohne
Namen heißt ein Schlüssel `homeassistant - TT.MM.JJJJ HH:MM` (Ortszeit des Pi). Benutzen im
Header `Authorization: Bearer <Schlüssel>`. Mit Schlüssel sind kein CSRF-Token und keine Herkunftsprüfung nötig. Ohne Passwort ist die API
wie bisher offen (Schalten nur per POST).

## Immer aktiv, mit oder ohne Passwort

- **Schalten nur per POST.** `GET /api/devices/<id>/run` misst nur oder liest einen Zustand (`?state=status`). Die früheren
  Schalt-Adressen per GET antworten mit 405 und einem Hinweis. `/sensor/gpioout/<pin>` geht nur für eingerichtete Ausgänge, Schalten per
  POST.
- **Host-Prüfung:** nur die eigenen Namen und Adressen des Pi (Hostname, `<Hostname>.local`, seine IP-Adressen, `localhost`). Weitere
  Namen in `/etc/default/pi-gpio-dashboard`: `GPIO_APP_ALLOWED_HOSTS=name1,name2` (`*` für alle), danach
  `sudo systemctl restart pi-gpio-dashboard`. Das schützt vor DNS-Rebinding. Verglichen wird nur der Name, ein Eintrag mit Port
  (`name:8080`) gilt für jeden Port, auch nach einem Portwechsel.
- **Änderungen aus dem Browser** (POST, PUT, DELETE) nur von der eigenen Seite (`Origin`/`Referer`) und mit CSRF-Token.
- **Nicht einbettbar** in fremde Seiten (`X-Frame-Options: DENY`, `frame-ancestors 'none'`).
- **Fehlermeldungen** enthalten keine internen Einzelheiten, die stehen nur im Protokoll des Dienstes.
- **MQTT**-Befehle schalten nur eingerichtete Ausgänge, über dieselben Prüfungen wie das Dashboard. Das MQTT-Passwort geht nie zurück an
  den Browser.

## System

- **Ausgänge** schaltet `pinctrl` mit Rechten der Gruppe `gpio`, es gibt keinen Dienst im Netz dafür. Läuft von einer früheren
  Installation noch `pigpiod`, ihn abschalten (`sudo systemctl disable --now pigpiod`).
- **Messwerte** liegen in einer lokalen Datei, es gibt keinen Datenbankdienst.
- **Neustart** des Pi über die Oberfläche: nur POST mit Bestätigung (mit Passwort nur nach der Anmeldung).
- Der Dienst läuft als `gpiodash` (ohne Login) ohne root. Ohne Passwort darf er per `sudo` nur: einen DHT22-Pin oder eine UART für den
  MH-Z19C in `config.txt` ein- oder austragen (nur die festen Einträge aus der Regel; `/usr/local/sbin/pi-gpio-dashboard-dht-overlay`
  prüft die Eingabe, ändert nur eigene Zeilen, sichert vorher), `systemctl reboot` und den Port wechseln: nur
  `/usr/local/sbin/pi-gpio-dashboard-port` mit genau einem der Werte 80, 8000, 8001, 8002, 8003, 8004, 8005, jeder einzeln in der Regel,
  ohne Platzhalter. Das Skript prüft die Liste selbst noch einmal, ändert nur `GPIO_APP_PORT` und startet nur den eigenen Dienst neu.
  Den Port ändert die App nur nach Anmeldung (mit Passwort), mit Bestätigung, nie mit API-Schlüssel. Die Regel steht in
  `deploy/pi-gpio-dashboard.sudoers`.

Lücken bitte melden: [SECURITY.de.md](../SECURITY.de.md).
