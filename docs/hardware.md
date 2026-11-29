**English** | [Deutsch](hardware.de.md) · [← Overview](../README.md)

# Hardware and wiring

Pin numbers are always the physical pins of the header (1 to 40). The pin layout in the dashboard shows used and free pins.

## Wiring

Switch the Pi off first:

```bash
sudo poweroff
```

Wait until the LED is off, then unplug the power supply.

| Device | Wire | Pin on the Pi |
|---|---|---|
| DHT22 | DATA | 7 (GPIO4) |
| DHT22 | + | 1 (3.3 V) |
| DHT22 | − | 9 (GND) |
| MH-Z19C | TX of the sensor | 10 (GPIO15, RX of the Pi) |
| MH-Z19C | RX of the sensor | 8 (GPIO14, TX of the Pi) |
| MH-Z19C | Vin | 2 (5 V) |
| MH-Z19C | GND | 6 |
| MH-Z19C via PWM (instead of TX/RX) | PWM of the sensor | free GPIO, e.g. 37 (GPIO26) |
| MH-Z19C via USB | serial adapter (3.3 V levels) | USB port, sensor TX/RX to RX/TX of the adapter, 5 V and GND from the adapter or the Pi |
| DS18B20 (if present) | DATA | 11 (GPIO17) |
| DS18B20 (if present) | + | 17 (3.3 V) |
| DS18B20 (if present) | − | 14 (GND) |
| Resistor 4.7 kΩ | between DATA and + of the DS18B20 | 11 and 17 |
| Output | signal | free GPIO, e.g. 13 (GPIO27) |
| Output | GND | 20 |

Other 3.3 V, 5 V and GND pins work as well. The pin of the output can be chosen freely (13, GPIO27 in the example). Outputs supply
3.3 V and little current. Use a suitable module for relays and loads. Compare the labels on the MH-Z19C with the data sheet.

## Sensors

- **DHT22:** uses the kernel driver. The app adds the pin to `config.txt` and shows a button to restart. Sometimes returns nothing, the
  app tries several times.
- **MH-Z19C:** UART (pins 8/10, on Pi 4 and Pi 5 also extra UARTs), PWM on any free GPIO or a USB serial adapter. Which connection
  works on which model, accuracy and `config.txt` entries: [models.md](models.md#mh-z19c-connection-by-model). The app adds the UART to
  `config.txt` itself. The self-test on the card checks setting, interface and sensor step by step. Dropouts are normal, the app
  measures again.
- **MH-Z19C via PWM:** only the PWM pin of the sensor to a GPIO, plus Vin (5 V) and GND. The PWM output has 3.3 V levels, no
  resistor needed. TX/RX stay free.
- **DS18B20:** 1-Wire via `dtoverlay=w1-gpio,gpiopin=17` (pin 11), **not** on a pin already used by a DHT22. A 4.7 kΩ resistor belongs
  between DATA and 3.3 V.

## Outputs

Switching is done with `pinctrl` from Raspberry Pi OS. The state remains after switching until the Pi restarts.

The app sets an output only when it is running. Before that the pin is an input. After boot every output gets its start value (0 or 1,
default 0).

- At boot GPIO0 to 8 have an internal pull-up (HIGH), GPIO9 to 27 a pull-down (LOW). So prefer GPIO9 to 27 for outputs and, if needed, an
  external pull-down.
- "On" is always HIGH, "Off" always LOW. Modules that switch on at LOW need the start value 1.
- If power fails during a timer, the output is not switched off reliably.

## Inputs (GPIO In)

For buttons, switches, reed contacts, motion sensors (PIR), water sensors and limit switches. The pin is only read, never set as an
output. The app watches it continuously through libgpiod (edges); without libgpiod it reads it every 0.1 s with `pinctrl`.

| Setting | Meaning |
|---|---|
| Mode | **Button (pulse):** pressed/released, counts presses since the app started. **Switch (state):** closed/open |
| Pull resistor | pull-up (default), pull-down or none (for modules with their own output, e.g. PIR) |
| Inverted (active on LOW) | Yes (default): active when the pin is LOW. Fits a contact between pin and GND with pull-up |
| Debounce (ms) | 0 to 1000, default 30. After an edge the app waits this long, then reads the level |
| Switch an output (optional) | An output that is set up: a button toggles it on every press, a switch follows it (closed = on) |

- Contact between pin and **GND**, pull-up, inverted: the usual, safe wiring. Never 5 V on a GPIO.
- PIR and water sensor modules with their own 3.3 V output: pull resistor "none", inverted "No" (active on HIGH).
- Long wires pick up noise: raise the debounce time or add an external pull-up (e.g. 4.7 kΩ).
- Earlier devices of the type "Button" (example from the README, `taster` or `button`) keep working unchanged as GPIO In in button
  mode (pull-up, active on LOW), as long as `sensors.json` has no own type with that name. History and Home Assistant IDs stay.
