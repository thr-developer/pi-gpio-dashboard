**English** | [Deutsch](configuration.de.md) · [← Overview](../README.md)

# Configuration

| File | Content | In Git |
|---|---|---|
| `sensors.json` | Catalog of device types. Re-read on every change | yes |
| `configuration.json` | Devices and pins. Created by the dashboard | no |
| `/var/lib/pi-gpio-dashboard/messwerte.db` | Measurements (SQLite) | no |
| `/var/lib/pi-gpio-dashboard/auth.json` | Password hash and API key hashes | no |
| `/var/lib/pi-gpio-dashboard/settings.json` | MQTT settings (incl. MQTT password, 0600) | no |
| `.startwerte` | Remembers the last boot | no |
| `.timer` | Running timers, so that a restart of only the app continues them | no |

## Devices

In the dashboard under "Add device". Only free pins can be chosen. An output has a start value (0 or 1), it is set after every boot, not
when only the app restarts. Example for the pins: [hardware.md](hardware.md).

The duration of an output is entered in its card under "Timer" in milliseconds (empty: permanent) and stored in `configuration.json`.

Do not copy `configuration.json` from another Pi if something else is connected there.

## Allowed pins

`sensors.json` lists the allowed pins per pin field under `pins`. The interface offers only these, the API rejects others with 400. A
device already set up on another pin stays, but shows "Pin … not allowed" until it is edited. Defaults:

| Type | Pins |
|---|---|
| MH-Z19C | depends on the connection (`pinsBy`): UART RX 10/TX 8, extra UARTs 29/7, 21/24, 33/32 (Pi 4, Pi 5), PWM all GPIO pins except 27 and 28, USB none |
| DHT22 | all GPIO pins except 27 and 28. The app adds the pin to `config.txt` itself, active after a restart |
| GPIO out | all GPIO pins except 27 and 28 |
| GPIO in | all GPIO pins except 27 and 28 |
| DS18B20 | no input, the pin is in `config.txt` |

A pin used by 1-Wire is not offered. Which UART exists on which model is in `sensors.json` under `uarts` of the MH-Z19C: entry in
`config.txt` and the address of the UART block, from which the app finds the device file.

## Database

SQLite, no server and no password. The service creates the folder (`StateDirectory`).

Measurements are kept for 730 days. Values older than 30 days are condensed to one mean per 10 minutes. The app creates the tables and
does this work itself.

## Environment variables (in the service `pi-gpio-dashboard`)

| Variable | Default | Meaning |
|---|---|---|
| `GPIO_APP_HOST` | `*` | Address to listen on. `*` means IPv4 and IPv6 |
| `GPIO_APP_ALLOWED_HOSTS` | empty | More host names or addresses for the host check (comma), `*` for all. In `/etc/default/pi-gpio-dashboard` |
| `GPIO_APP_DB` | `/var/lib/gpio-app/messwerte.db`, in the service `/var/lib/pi-gpio-dashboard/messwerte.db` | File with the measurements |
| `GPIO_APP_OVERLAY_HELPER` | `/usr/local/sbin/gpio-app-dht-overlay`, in the service `/usr/local/sbin/pi-gpio-dashboard-dht-overlay` | Helper for DHT22 entries in `config.txt` |
| `GPIO_APP_PORT` | `80` | Port. Below 1024 only with `CAP_NET_BIND_SERVICE` (in the service template) |
| `GPIO_APP_STATE` | program folder, in the service `/var/lib/pi-gpio-dashboard` | Folder for `configuration.json`, `.startwerte`, `.timer` |

## Language

The interface follows the browser language, the switch at the top changes it. The API answers in the language of `?lang=de|en` or the
header `Accept-Language`, without both in German.

## New device type

Script in `sensors/` and entry in `sensors.json`, see [README, "Adding a device type"](../README.md#adding-a-device-type).
