[English](models.md) | **Deutsch** · [← Übersicht](../README.de.md)

# Unterstützte Modelle

„getestet“ heißt: am echten Gerät mit dieser Fassung geprüft. „ungetestet“ heißt: sollte gehen, ist aber nicht geprüft.

| Modell | Ausgänge (pinctrl) | MH-Z19C (UART, PWM, USB) | DHT22 (Kernel-Treiber) | DS18B20 (1-Wire) |
|---|---|---|---|---|
| Pi Zero W 1.1 | ungetestet | ungetestet | ungetestet | ungetestet |
| Pi Zero 2 W | ungetestet | ungetestet | ungetestet | ungetestet |
| Pi 3 | ungetestet | ungetestet | ungetestet | ungetestet |
| Pi 4 | ungetestet | ungetestet | ungetestet | ungetestet |
| Pi 5 | ungetestet | ungetestet | ungetestet | ungetestet |

- Getestet ist bisher nur mit simulierten Pins und Sensoren, dazu Dienst, Datenbank und Dashboard auf einem Pi Zero W 1.1 und
  einem Pi Zero 2 W (mit der Vorgängerfassung auch die Sensoren am Zero 2 W).
- DHT22 am Pi 5: Das bisherige Verfahren war dort unsicher, deshalb der Kernel-Treiber. Auf dem Pi 5 ist auch der noch nicht
  geprüft.

## MH-Z19C: Anschlussart je Modell

Die Anschlussart wird im Formular gewählt. Angeboten wird nur, was das Modell hat, die App erkennt das Modell selbst.

| Anschluss | Zero W, Zero 2 W, Pi 3 | Pi 4 | Pi 5 | Eintrag in `config.txt` (trägt die App ein) |
|---|---|---|---|---|
| UART an Pin 8/10 | ja | ja | ja | `enable_uart=1`, beim Pi 5 `dtparam=uart0=on` |
| Zusatz-UART an Pin 7/29 | – | ja | ja | Pi 4 `dtoverlay=uart3`, Pi 5 `dtoverlay=uart2-pi5` |
| Zusatz-UART an Pin 24/21 | – | ja | ja | Pi 4 `dtoverlay=uart4`, Pi 5 `dtoverlay=uart3-pi5` |
| Zusatz-UART an Pin 32/33 | – | ja | ja | Pi 4 `dtoverlay=uart5`, Pi 5 `dtoverlay=uart4-pi5` |
| PWM an einem freien GPIO | ja | ja | ja | keiner |
| USB-Seriell-Adapter | ja | ja | ja | keiner |

- Zero W, Zero 2 W und Pi 3 haben am Stecker nur eine UART (Pin 8/10), die zweite nutzt Bluetooth. Mehr als ein MH-Z19C geht dort per
  PWM oder USB.
- Nicht angeboten: die UART an Pin 27/28 (Pi 4 `uart2`, Pi 5 `uart1`), diese Pins gehören zum ID-EEPROM.
- Pin 24/21 sind auch SPI (CE0, MISO): SPI muss aus sein. Pin 32/33 sind auch Hardware-PWM, Pin 7 ist auch 1-Wire nach Vorgabe.
- Nach einem neuen Eintrag in `config.txt` zeigt die Karte „Wird nach dem nächsten Neustart aktiv“ mit einem Knopf.
- An Pin 8/10 muss die serielle Konsole aus sein (`sudo raspi-config nonint do_serial_cons 1` oder `install.sh --uart`). Der
  Selbsttest meldet das.
- **Genauigkeit:** UART und USB liefern den Wert des Sensors mit Prüfsumme. PWM misst die High-Zeit des 1004-ms-Zyklus mit
  Kernel-Zeitstempeln (libgpiod) und mittelt zwei Zyklen. Eine Millisekunde sind 5 ppm im Bereich 0–5000 ppm (2 ppm bei 2000). Der
  Bereich im Formular muss zum Bereich im Sensor passen. Eine PWM-Messung dauert etwa 2–3 Sekunden.
