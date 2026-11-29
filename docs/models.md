**English** | [Deutsch](models.de.md) · [← Overview](../README.md)

# Supported models

"tested" means: checked on the real device with this version. "untested" means: should work, but has not been checked.

| Model | Outputs (pinctrl) | MH-Z19C (UART, PWM, USB) | DHT22 (kernel driver) | DS18B20 (1-Wire) |
|---|---|---|---|---|
| Pi Zero W 1.1 | untested | untested | untested | untested |
| Pi Zero 2 W | untested | untested | untested | untested |
| Pi 3 | untested | untested | untested | untested |
| Pi 4 | untested | untested | untested | untested |
| Pi 5 | untested | untested | untested | untested |

- So far only tested with simulated pins and sensors, plus service, database and dashboard on a Pi Zero W 1.1 and a Pi Zero 2 W (with
  the previous version also the sensors on the Zero 2 W).
- DHT22 on the Pi 5: the previous method was unreliable there, hence the kernel driver. It has not been checked on the Pi 5 either.

## MH-Z19C: connection by model

The connection is chosen in the form. Only what the model has is offered; the app detects the model itself.

| Connection | Zero W, Zero 2 W, Pi 3 | Pi 4 | Pi 5 | Entry in `config.txt` (the app adds it) |
|---|---|---|---|---|
| UART on pins 8/10 | yes | yes | yes | `enable_uart=1`, on the Pi 5 `dtparam=uart0=on` |
| Extra UART on pins 7/29 | – | yes | yes | Pi 4 `dtoverlay=uart3`, Pi 5 `dtoverlay=uart2-pi5` |
| Extra UART on pins 24/21 | – | yes | yes | Pi 4 `dtoverlay=uart4`, Pi 5 `dtoverlay=uart3-pi5` |
| Extra UART on pins 32/33 | – | yes | yes | Pi 4 `dtoverlay=uart5`, Pi 5 `dtoverlay=uart4-pi5` |
| PWM on a free GPIO | yes | yes | yes | none |
| USB serial adapter | yes | yes | yes | none |

- Zero W, Zero 2 W and Pi 3 have only one UART on the header (pins 8/10); the second one is used by Bluetooth. More than one MH-Z19C
  works there via PWM or USB.
- Not offered: the UART on pins 27/28 (Pi 4 `uart2`, Pi 5 `uart1`), those pins belong to the ID EEPROM.
- Pins 24/21 are also SPI (CE0, MISO): SPI must be off. Pins 32/33 are also hardware PWM, 7 is also 1-Wire by default.
- After a new entry in `config.txt` the card shows "Becomes active after the next restart" with a button.
- On pins 8/10 the serial console must be off (`sudo raspi-config nonint do_serial_cons 1` or `install.sh --uart`). The self-test
  reports it.
- **Accuracy:** UART and USB return the value of the sensor with a checksum. PWM measures the high time of the 1004 ms cycle with
  kernel time stamps (libgpiod) and averages two cycles; one millisecond is 5 ppm in the 0–5000 ppm range (2 ppm at 2000). The range in
  the form must match the range set in the sensor. A PWM measurement takes about 2–3 seconds.
