[English](design-decisions.md) | **Deutsch** · [← Übersicht](../README.de.md)

# Design-Entscheidungen

Jede Entscheidung lässt sich über Git zurücknehmen.

| Nr. | Entscheidung | Grund |
|---|---|---|
| 1 | `sensors.json` ist die einzige Quelle für Gerätetypen. Backend und Dashboard enthalten keinen Code für einzelne Typen. | Die Zahl der Sensoren wächst. Ein neuer Typ braucht nur ein Skript und einen Eintrag. |
| 2 | Das vorhandene Format wird erweitert, nicht ersetzt: `static: true` heißt „beim Einrichten festgelegt“, `static: false` heißt „Bedienelement“. | Bestehende Einträge in `configuration.json` gelten weiter. |
| 3 | `sensors.json` wird bei jeder Änderung neu gelesen. Ist sie fehlerhaft, gilt der letzte gültige Stand, und das Dashboard zeigt den Fehler. | Kein Neustart für neue Sensoren. |
| 4 | Frontend als eine HTML-Seite mit eigenem CSS und JavaScript, ausgeliefert von Flask. Kein Bootstrap, kein jQuery. | Läuft ohne Internet, wenig Last für den Pi Zero 2 W, keine fremden Skripte. |
| 5 | Die alten Oberflächen sind entfernt, die Adressen `/console`, `/mb` und `/mg` entfallen. | Sie überschrieben `configuration.json` ohne die neuen Felder (Name, ID). |
| 6 | Kein CORS mehr. Geschaltet und gespeichert wird von der eigenen Seite aus. | Sonst könnte jede fremde Webseite im Browser eines Nutzers Daten lesen und die Konfiguration ersetzen. |
| 7 | Messfehler sind Fehler (HTTP 502) und kommen nicht in den Verlauf. | Vorher kamen sie mit HTTP 200 zurück. |
| 8 | Der Poller ruft die Messung direkt auf und misst nur Typen mit `type: sensor`. | Ausgänge dürfen nie von selbst schalten. |
| 9 | Ausgänge laufen über dasselbe Skript-Prinzip wie Sensoren. Timer siehe Nr. 42. Den Zustand liest die Schaltfläche „Zustand lesen“. | Ein Weg für alle Typen. Nach einem Neustart ist der Zustand bis zum ersten Lesen unbekannt. |
| 10 | Neue Messwerte stehen in der Tabelle `history_ms` (Zeit als Unix-ms). Die alte Tabelle `history` bleibt unverändert. Geräte ohne Pin werden mit `pin1 = 0` geführt. Wer den Pin ändert, beginnt einen neuen Verlauf. | In `history` ist die Spalte `DATETIME`, der Code schrieb Millisekunden. Das ergab falsche Zeiten (Jahr 178) oder Fehler. Eine Reparatur dort hätte mit der 60-Tage-Bereinigung alle Altdaten gelöscht. |
| 11 | Aufruf mit `http://<hostname>/` auf Port 80. Früher leitete Apache auf Port 5001 weiter, ersetzt durch Nr. 31. | Kurze Adresse. |
| 12 | Messwerte bleiben 730 statt 60 Tage. | Sonst würden die übernommenen Werte sofort gelöscht. Bei zwei Sensoren sind das rund 1 Mio. Zeilen im Jahr. |
| 13 | Alte Werte aus `history` sind als Kopie in `history_ms`, ohne 1.317 gespeicherte Messfehler. Werte vom Mai gelten als UTC, spätere sind aus der verstümmelten Zahl zurückgerechnet. `history` bleibt unverändert. | Der damalige Code schrieb UTC. |
| 14 | Keine Anmeldung. Ersetzt durch Nr. 43. | Gedacht für ein Gerät im eigenen Netz. Jeder im Netz kann schalten und die Konfiguration ändern. `GET /sensor/gpioout/...` schaltet per einfachem Link. |
| 15 | Geräte werden je Pi eingestellt (`configuration.json`, nicht in Git). Die Oberfläche zeigt immer Pin und GPIO, z. B. „Pin 11 · GPIO17“. Gespeichert wird der physische Pin. | |
| 16 | Zur Auswahl stehen nur freie Pins. Beim Bearbeiten bleibt der eigene Pin wählbar. Offene Seiten laden nach einem Update selbst neu, außer während einer Eingabe. | Eine alte offene Seite zeigte sonst den alten Stand. |
| 17 | Pinplan im Dashboard, selbst gebaut (HTML und CSS) statt einer fremden Grafik. | Die App rechnet mit BCM (Pin 11 = GPIO17). Belegte Pins kommen live aus `configuration.json`. |
| 18 | Pinplan liegend als ruhige Tabelle (2 Reihen mit 20 Pins, gerade Pins oben). Farbe nur als Streifen, belegte Pins hinterlegt. Zusätze in Klammern entfallen im Plan. | Ruhiges Bild, passt ohne Scrollen. |
| 19 | Im Pinplan haben Strom, Masse und Pins mit Sonderfunktion einen zarten Hintergrund in ihrer Farbe. Gewöhnliche GPIOs bleiben ohne, damit belegte (grün) auffallen. | |
| 20 | Werte, die älter als 30 Tage sind, werden zu einem Mittelwert je 10 Minuten verdichtet (stündlich, in Abschnitten). Kurze Spitzen gehen dabei verloren. | Sonst wird der Verlauf auf dem Zero mit der Zeit zu langsam. |
| 21 | Feste Texte wie die Legende bleiben im Frontend. Den Namen des Pi liefert das Backend. | Was sich nicht ändert, darf im Frontend stehen. |
| 22 | Der MH-Z19C wird bei einem Aussetzer bis zu zweimal wiederholt (2 s Pause) und die Prüfsumme der Antwort kontrolliert. | Der Sensor setzt immer wieder aus. Verfälschte Antworten werden so nicht gespeichert. |
| 23 | `docs/` und `deploy/` beschreiben die Einrichtung weiterer Pis. Früher mit Datenbank-Anmeldung über den Linux-Benutzer, ersetzt durch Nr. 40. | Ein Gerät soll ohne Passwort im Repo einrichtbar sein. |
| 24 | Lese-Schnittstellen je Gerät (`/api/devices/<id>/value` u. a.), im Dashboard als Links. Sie liefern nur den letzten Wert und sind mit CORS freigegeben. Schalten und Ändern bleibt ohne CORS. | Andere Geräte sollen den Sensor nicht zusätzlich belasten (MH-Z19C). |
| 25 | Das Dashboard zeigt je Gerät nur „Letzter Wert“, die Felder als reinen Text, den Verlauf und das Messen oder Bedienen. Einzelne Felder als JSON und die Liste je Gerät gibt es weiter, sie stehen in `/api/apis` und `api.de.md`. | Sie wiederholen, was `/value` schon liefert. |
| 26 | Bedienen und Neu messen gehen auch per GET (`/api/devices/<id>/run?state=on`). Das Dashboard zeigt fertige Beispiele zum Kopieren, aber nicht als Links. HEAD und erkennbares Vorabladen werden abgelehnt. Ersetzt durch Nr. 44. | Risiko: Link-Vorschauen, Vorabladen oder fremde Webseiten können schalten. Ohne Anmeldung nicht ganz zu verhindern. |
| 27 | Die Pinbelegung steht immer ganz oben auf der Seite. | |
| 28 | Früher: `pigpiod` nur lokal. Entfällt seit Nr. 32. | Vorher ließen sich Pins aus dem ganzen Netz an der App vorbei schalten. |
| 29 | Jeder Ausgang hat einen Startwert (0 oder 1, Vorgabe 0), einstellbar beim Anlegen und Bearbeiten. Die App setzt ihn einmal je Hochfahren des Pi, bevor der Webserver läuft. Ein Neustart nur der App lässt die Ausgänge, wie sie sind (Kennung des Hochfahrens in `.startwerte`, dazu höchstens 15 Minuten seit dem Hochfahren). Nr. 9 gilt weiter: „Zustand unbekannt“ nur noch nach einem Neustart der App ohne Hochfahren. | Der Poller schaltet weiterhin nie. Bis die App läuft, ist der Pin Eingang. |
| 30 | Keine Zugangsdaten im Repo. Seit Nr. 40 gibt es keine Datenbank-Anmeldung mehr. | Keine Zugangsdaten im Repo. |
| 31 | Die App liefert sich selbst mit `waitress` auf Port 80 aus, ohne Apache. Der Dienst darf Port 80 ohne root öffnen (`CAP_NET_BIND_SERVICE`). Ein Port 5001 ist nicht mehr offen. | Weniger Speicher und weniger Teile auf dem Zero W. Der Server von Flask ist nur für die Entwicklung gedacht. |
| 32 | Ausgänge schaltet `pinctrl` statt pigpio. Wert und Ausgang werden in einem Aufruf gesetzt, der Zustand bleibt nach dem Skript erhalten. | Läuft ohne eigenen Dienst und auch auf dem Pi 5. `lgpio` gibt den Pin am Skriptende frei. pigpio entfällt damit auf allen Geräten. |
| 33 | Der MH-Z19C nutzt je Gerät eine echte UART, PWM über libgpiod oder einen USB-Seriell-Adapter. Welche UART es auf welchem Modell gibt, steht im Katalog. | Läuft ohne pigpio und auf jedem Modell samt Pi 5. Nur Pin 8/10 erlaubte nur einen Sensor. |
| 34 | Zulässige Pins je Feld stehen in `sensors.json` (`pins`). Vorhandene Geräte mit anderem Pin bleiben und werden markiert. | Falsche Pins fallen beim Einrichten auf, nichts wird still gelöscht. |
| 35 | Der DHT22 läuft über den Kernel-Treiber `dht11`. Welche Pins schon aktiv sind, steht im Device Tree. | Zuverlässiger als das bisherige Verfahren und unabhängig vom Modell. |
| 36 | Mehrere MH-Z19C je Pi, eine UART nur einmal (ihre Pins sind dann belegt). | PWM und USB brauchen keine UART. |
| 37 | Die App trägt den DHT22-Pin selbst in `config.txt` ein und bietet einen Neustart-Knopf. Ein Hilfsskript mit enger `sudo`-Regel erledigt das, nur eigene Zeilen. | Kein Konsolenwissen nötig. Der Neustart ohne Anmeldung ist bewusst in Kauf genommen. |
| 38 | Dialoge, Meldungen und Erklärungen nutzen Bootstrap 5 (Modal, Toast, Tooltip, Popover), lokal ausgeliefert, nur ein CSS-Auszug. | Einheitlich, ohne Internet, ohne Eingriff ins übrige Design. Ersetzt Nr. 4 in diesem Punkt. |
| 39 | Bedienelemente stehen im Katalog (`widget`: `switch`, `timer`), die Erklärungen zu Pins liefert das Backend. | Das Frontend kennt weiterhin keinen einzelnen Typ. |
| 40 | Messwerte in SQLite statt MariaDB (WAL, eine Verbindung je Thread). | Kein eigener Dienst, spart auf dem Zero W viel Arbeitsspeicher, keine Anmeldung. |
| 41 | Oberfläche und Meldungen auf Deutsch und Englisch. Grundsprache im Code ist Deutsch, `static/i18n/en.json` enthält die Übersetzung. | Auch für Leser ohne Deutsch nutzbar, ohne Zusatzpaket. |
| 42 | Der Timer eines Ausgangs läuft im Server statt im Skript, 10 ms bis 24 h, und ist abbrechbar. Das Schaltskript wird in der App aufgerufen. Laufende Timer werden gespeichert, ein Neustart nur der App setzt sie fort. Wird ein Gerät entfernt oder auf einen anderen Pin gelegt, wird sein Ausgang ausgeschaltet. | Manuelle Klicks warten nicht mehr. Ein Python-Start je Schaltvorgang wäre für kurze Zeiten viel zu langsam. |
| 43 | Anmeldung nur mit Passwort, ohne Benutzernamen. Freiwillig: ohne Passwort bleibt die App offen und zeigt ein Warnband. Das erste Passwort braucht einen einmaligen Einrichtungscode aus `install.sh`; zurücksetzen auf dem Pi mit `sudo pi-gpio-dashboard-passwort --reset`. | Ein gemeinsames Gerät im Heimnetz, ein Benutzername bringt nichts. Wer sich am Pi anmelden kann, kann es ohnehin zurücksetzen. |
| 44 | Immer aktiv, mit oder ohne Passwort: Schalten nur per POST, Host-Prüfung, Herkunftsprüfung und CSRF-Token für Änderungen aus dem Browser, kein Einbetten in fremde Seiten. Ersetzt Nr. 26 (Schalten per GET). | Sonst könnten Link-Vorschauen, fremde Seiten und DNS-Rebinding schalten. |
| 45 | API-Schlüssel für Home Assistant & Co. (Bearer-Header, nur Hash gespeichert) und MQTT mit Home-Assistant-Discovery, eingerichtet auf der Seite Einstellungen. | Home Assistant kann ohne Browser-Sitzung schalten und lesen; mit Discovery erscheinen die Geräte von selbst. |
| 46 | Sitzungs-Cookie `SameSite=Lax`, nicht `Strict`. | Mit `Strict` kommt ein Link aus einer anderen Seite (z. B. dem Home-Assistant-Dashboard) ohne Cookie an und zeigt die Login-Seite, obwohl man angemeldet ist. Den CSRF-Schutz leisten Token und Herkunftsprüfung, Lax schwächt ihn nicht. |
| 47 | Lesen bleibt ohne Anmeldung möglich, auch mit Passwort (`/api/values`, `/value`, `/history`, `/apis`, nur GET, CORS wie bisher). Alles Ändernde braucht die Anmeldung oder einen API-Schlüssel. | Einfache Anzeigen und andere Geräte im Netz lesen weiter ohne Schlüssel. Messwerte sind im Heimnetz nicht geheim, schützen muss man das Schalten. |

## Bewusst offen

- **Ausgänge über pinctrl sind an echten Pins noch nicht getestet**, nur simuliert.
- **DHT22 und MH-Z19C sind mit dem neuen Verfahren nicht an echten Sensoren getestet**, nur simuliert.
- **MH-Z19C über Zusatz-UARTs, PWM und USB** nur simuliert, nicht mit echtem Sensor getestet.
- **1-Wire ist standardmäßig aus.** Der DS18B20 ist im Katalog, misst aber erst nach dem Einschalten.
- **Stromausfall während eines Timers.** Der Ausgang wird dann nicht sicher abgeschaltet.
