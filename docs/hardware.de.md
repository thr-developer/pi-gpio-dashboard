[English](hardware.md) | **Deutsch** · [← Übersicht](../README.de.md)

# Hardware und Verkabelung

Pinnummern sind immer die physischen Pins der Stiftleiste (1 bis 40). Der Pinplan im Dashboard zeigt belegte und freie Pins.

## Verkabelung

Pi vorher ausschalten:

```bash
sudo poweroff
```

Warten, bis die LED aus ist, dann Netzteil ziehen. Pinnummern sind physische Pins der Stiftleiste.

| Gerät | Leitung | Pin am Pi |
|---|---|---|
| DHT22 | DATA | 7 (GPIO4) |
| DHT22 | + | 1 (3,3 V) |
| DHT22 | − | 9 (GND) |
| MH-Z19C | TX des Sensors | 10 (GPIO15, RX des Pi) |
| MH-Z19C | RX des Sensors | 8 (GPIO14, TX des Pi) |
| MH-Z19C | Vin | 2 (5 V) |
| MH-Z19C | GND | 6 |
| MH-Z19C per PWM (statt TX/RX) | PWM des Sensors | freier GPIO, z. B. 37 (GPIO26) |
| MH-Z19C per USB | Seriell-Adapter (3,3-V-Pegel) | USB-Buchse, TX/RX des Sensors an RX/TX des Adapters, 5 V und GND vom Adapter oder vom Pi |
| DS18B20 (wenn vorhanden) | DATA | 11 (GPIO17) |
| DS18B20 (wenn vorhanden) | + | 17 (3,3 V) |
| DS18B20 (wenn vorhanden) | − | 14 (GND) |
| Widerstand 4,7 kΩ | zwischen DATA und + des DS18B20 | 11 und 17 |
| Ausgang | Signal | freier GPIO, z. B. 13 (GPIO27) |
| Ausgang | GND | 20 |

Andere 3,3-V-, 5-V- und GND-Pins gehen genauso. Der Pin des Ausgangs ist frei wählbar (im Beispiel 13, GPIO27).
Ausgänge liefern 3,3 V und wenig Strom. Für Relais und Lasten ein passendes Modul verwenden. Beschriftung am MH-Z19C im
Datenblatt des Sensors vergleichen.

## Sensoren

- **DHT22:** läuft über den Kernel-Treiber, die App trägt den Pin in `config.txt` ein und zeigt
  einen Knopf zum Neustart. Liefert
  manchmal nichts, die App versucht es mehrmals.
- **MH-Z19C:** UART (Pin 8/10, beim Pi 4 und Pi 5 auch Zusatz-UARTs), PWM an jedem freien GPIO oder ein USB-Seriell-Adapter.
  Welche Anschlussart auf welchem Modell geht, Genauigkeit und Einträge in `config.txt`:
  [models.de.md](models.de.md#mh-z19c-anschlussart-je-modell). Die UART trägt die App selbst in `config.txt` ein. Der Selbsttest auf der
  Karte prüft Einstellung, Schnittstelle und Sensor Schritt für Schritt. Aussetzer sind normal, die App misst nach.
- **MH-Z19C per PWM:** nur der PWM-Pin des Sensors an einen GPIO, dazu Vin (5 V) und GND. Der PWM-Ausgang hat 3,3-V-Pegel, kein
  Widerstand nötig. TX/RX bleiben frei.
- **DS18B20:** 1-Wire über `dtoverlay=w1-gpio,gpiopin=17` (Pin 11), **nicht** an einem Pin, den schon ein DHT22 belegt.
  Zwischen DATA und 3,3 V gehört ein Widerstand von 4,7 kΩ. Die App kennt den Pin nicht, Pin 11 also nicht doppelt belegen.

## Ausgänge

Geschaltet wird mit `pinctrl` aus Raspberry Pi OS. Der Zustand bleibt nach dem Schalten stehen, bis der Pi neu startet.

Die App setzt einen Ausgang erst, wenn sie läuft. Vorher ist der Pin Eingang. Nach dem Hochfahren bekommt jeder Ausgang
seinen Startwert (0 oder 1, Vorgabe 0).

- Beim Hochfahren haben GPIO0 bis 8 einen internen Pull-up (HIGH), GPIO9 bis 27 einen Pull-down (LOW). Für Ausgänge daher
  lieber GPIO9 bis 27 und bei Bedarf einen externen Pull-down verwenden.
- „Ein“ ist immer HIGH, „Aus“ immer LOW. Module, die bei LOW einschalten, brauchen den Startwert 1.
- Fällt der Strom während eines Timers aus, wird der Ausgang nicht sicher abgeschaltet.

## Eingänge (GPIO In)

Für Taster, Schalter, Reedkontakte, Bewegungsmelder (PIR), Wassersensoren und Endschalter. Der Pin wird nur gelesen, nie als
Ausgang gesetzt. Die App überwacht ihn ständig über libgpiod (Flanken), ohne libgpiod liest sie ihn alle 0,1 s mit `pinctrl`.

| Einstellung | Bedeutung |
|---|---|
| Modus | **Taster (Impuls):** gedrückt/losgelassen, zählt Tastendrücke seit dem Start der App. **Schalter (Zustand):** geschlossen/offen |
| Pull-Widerstand | Pull-up (Vorgabe), Pull-down oder keiner (bei Modulen mit eigenem Ausgang, z. B. PIR) |
| Invertiert (aktiv bei LOW) | Ja (Vorgabe): aktiv, wenn der Pin LOW ist. Passt zu einem Kontakt zwischen Pin und GND mit Pull-up |
| Entprellzeit (ms) | 0 bis 1000, Vorgabe 30. Nach einer Flanke wartet die App so lange und liest dann den Pegel |
| Ausgang schalten (optional) | Ein eingerichteter Ausgang: Taster schaltet ihn bei jedem Druck um, Schalter schaltet ihn mit (geschlossen = an) |

- Kontakt zwischen Pin und **GND**, Pull-up, invertiert: Das ist die übliche, sichere Verkabelung. Nie 5 V an einen GPIO.
- PIR- und Wassersensor-Module mit eigenem 3,3-V-Ausgang: Pull-Widerstand „keiner“, invertiert „Nein“ (aktiv bei HIGH).
- Lange Leitungen fangen Störungen ein: Entprellzeit erhöhen oder einen externen Pull-up (z. B. 4,7 kΩ) setzen.
- Frühere Geräte vom Typ „Taster“ (Beispiel aus der README, `taster` oder `button`) laufen ohne Änderung als GPIO In im Modus
  Taster weiter (Pull-up, aktiv bei LOW), solange `sensors.json` keinen eigenen Typ mit diesem Namen enthält. Verlauf und
  Home-Assistant-Kennungen bleiben.
