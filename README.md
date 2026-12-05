**English** | [Deutsch](README.de.md)

# pi-gpio-dashboard

**Set up, measure and switch sensors and outputs of a Raspberry Pi – right in the browser.**
No build step, no cloud, no app store: install it once, then open `http://<hostname>/`.

[![Tests](https://github.com/thr-developer/pi-gpio-dashboard/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/thr-developer/pi-gpio-dashboard/actions/workflows/tests.yml)
[![License: GPL-3.0-only](https://img.shields.io/badge/license-GPL--3.0--only-blue)](LICENSE)
![Raspberry Pi OS](https://img.shields.io/badge/Raspberry%20Pi%20OS-Zero%20W%20to%20Pi%205-c51a4a)
![Python 3](https://img.shields.io/badge/Python-3-3776ab)
![Languages](https://img.shields.io/badge/UI-English%20%7C%20Deutsch-555)

## Quick start

On a Raspberry Pi with Raspberry Pi OS and network access, in the SSH session:

```bash
curl -fsSL https://raw.githubusercontent.com/thr-developer/pi-gpio-dashboard/main/install.sh | sudo bash
```

Then open `http://<hostname>/` in the browser. The summary at the end shows the exact address and a **setup code** for the
optional password.

- **MH-Z19C on pins 8/10?** Append `-s -- --uart`: `curl -fsSL … | sudo bash -s -- --uart`, then restart the Pi.
- **Prefer to read the script first?** Download, read, run: [Installation, step 5](docs/installation.md#5-set-up-the-program).
- **New Pi, empty SD card?** Follow the full guide: **[Installation in 8 steps](docs/installation.md)**.

The script only adds what is missing, never removes other software and restarts the Pi only with `--reboot`.
Run it again to update, remove it with `sudo bash uninstall.sh`.

## Screenshot

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/dashboard-dark.png">
  <img src="docs/dashboard-light.png" alt="Dashboard with pin layout, outputs and sensors (sample data)" width="550">
</picture>

Pin layout at the top, below it one card per device. The picture shows sample data and follows your GitHub theme
([light](docs/dashboard-light.png), [dark](docs/dashboard-dark.png)).

> [!IMPORTANT]
> Run the dashboard only on a **trusted local network**: never expose it to the internet and do not open ports in your router.
> Without a password anyone on the network can switch outputs and change the configuration, so set one under **Settings**.
> Forgot it? On the Pi: `sudo pi-gpio-dashboard-passwort --reset`. Details: [docs/security.md](docs/security.md).

## Features

- **Dashboard** in light and dark, works without internet (Bootstrap is included, see [THIRD-PARTY.md](THIRD-PARTY.md))
- **Two languages:** interface and documentation in English and German
- **Pin layout** of the 40-pin header with explanations; only free and suitable pins can be chosen
- **Sensors:** DHT22 (temperature, humidity), MH-Z19C (CO₂ via UART, PWM or USB, with self-test), DS18B20 (temperature, 1-Wire)
- **Inputs (GPIO In):** buttons, switches, reed contacts, PIR, water sensors, limit switches; optionally toggle an output
- **Outputs** with a timer (10 ms to 24 h) and a start value after boot
- **JSON interfaces** per device for reading, measuring and operating ([docs/api.md](docs/api.md))
- **Optional password**, API keys and **Home Assistant via MQTT** with discovery ([docs/home-assistant.md](docs/home-assistant.md))
- **History** in SQLite, older values are condensed automatically
- **Extensible:** a new device type needs only one script and one entry in `sensors.json`
- **Models:** Raspberry Pi Zero W to Pi 4, Pi 5 untested ([models](docs/models.md))

## Documentation

| Topic | Guide |
|---|---|
| 🚀 Installation, update, uninstall | [docs/installation.md](docs/installation.md) |
| 🧩 Supported models | [docs/models.md](docs/models.md) |
| 🔌 Hardware and wiring | [docs/hardware.md](docs/hardware.md) |
| ⚙️ Configuration | [docs/configuration.md](docs/configuration.md) |
| 🔗 Interfaces (API) | [docs/api.md](docs/api.md) |
| 🏠 Home Assistant (MQTT) | [docs/home-assistant.md](docs/home-assistant.md) |
| 🔒 Security, password, API keys | [docs/security.md](docs/security.md) |
| 🛠️ Operation and backups | [docs/operation.md](docs/operation.md) |
| ❓ Troubleshooting | [docs/troubleshooting.md](docs/troubleshooting.md) |
| 📐 Design decisions | [docs/design-decisions.md](docs/design-decisions.md) |
| 🤝 Contributing, changes, reporting vulnerabilities | [CONTRIBUTING.md](CONTRIBUTING.md), [CHANGELOG.md](CHANGELOG.md), [SECURITY.md](SECURITY.md) |

## Technology

Python 3 with Flask, pinctrl, libgpiod, pyserial and SQLite. HTML, CSS and JavaScript without a framework, Bootstrap for dialogs.
Served by waitress, run by systemd, on Raspberry Pi OS.

## Structure

| File | Purpose |
|---|---|
| `sensors.json` | Catalog of device types |
| `sensors/` | One Python script per device type |
| `configuration.json` | Which device is on which pin. Written by the dashboard, not in Git |
| `app.py` | Flask application, page and general endpoints |
| `devices.py` | Device API of the dashboard |
| `sensors.py`, `runner.py` | Reads the catalog; checks input and runs the scripts |
| `gpio_pins.py`, `serial_ports.py`, `overlays.py` | Pin numbers, model and UARTs, DHT22 and UART entries in `config.txt` |
| `gpio_inputs.py` | Watches inputs (edges via libgpiod) |
| `startup.py` | Sets outputs to their start value after boot |
| `timers.py` | Switches outputs and switches them off again after a duration |
| `db.py`, `poller.py` | Measurements in SQLite; measures all sensors every minute |
| `auth.py`, `settings.py` | Password, API keys, protection; Settings page |
| `mqtt_bridge.py` | MQTT and Home Assistant discovery |
| `i18n.py`, `static/i18n/` | Translations |
| `templates/`, `static/` | Dashboard, Settings and login page |
| `install.sh`, `uninstall.sh` | Installation, update, removal |
| `deploy/` | Service unit, sudo rule, helpers (DHT overlay, port, password), migration from MariaDB |
| `tests/` | Automated tests (pytest), run without a Raspberry Pi, see [CONTRIBUTING.md](CONTRIBUTING.md#tests) |

## Adding a device type

1. Put a script into `sensors/`. It receives the attributes in the order of `sensors.json` as arguments (pins as BCM numbers,
   omitted optional values as empty text) and prints exactly one JSON object, in case of an error `{"error": "..."}`:

   ```python
   #!/usr/bin/env python3
   import json, subprocess, sys

   try:
       gpio = sys.argv[1]
       subprocess.run(["pinctrl", "set", gpio, "ip", "pu"], check=True)
       level = subprocess.run(["pinctrl", "lev", gpio], capture_output=True, text=True, check=True).stdout.strip()
       print(json.dumps({"pressed": "no" if level == "1" else "yes"}))
   except Exception as e:
       print(json.dumps({"error": str(e)}))
   ```

2. Entry in `sensors.json`:

   ```json
   "button": {
     "name": "Button",
     "type": "sensor",
     "script": "sensors/button.py",
     "sensorId": "button",
     "attributes": {
       "pin": { "type": "integer", "gpio": true, "static": true, "label": "Pin" }
     },
     "return": {
       "pressed": { "type": "string", "label": "Pressed" }
     }
   }
   ```

3. Reload the dashboard. No restart needed.

<details>
<summary><strong>Fields in <code>sensors.json</code></strong> (reference)</summary>

| Field | Meaning |
|---|---|
| `short`, `summary`, `icon` | Tile in the dashboard: short name, description, symbol |
| `type` | `sensor` is measured automatically, everything else (e.g. `out`) only on request |
| `script` | Path relative to the project |
| `max` | Maximum number per Pi |
| `diagnose` | `true`: the script also understands `--diagnose` and returns every step in `checks` (self-test on the card) |
| `uarts` | MH-Z19C: UART per connection and model (`pi4`, `pi5`, `other`) with `config` and `device` |
| `timeout` | Seconds, default 15 |
| `inprocess` | `true`: the app calls `run(args, quick)` in the script directly instead of starting it |
| `startup` | Start value after boot: `{"attribute": "start", "control": "state", "values": {"0": "off", "1": "on"}, "read": "status"}` |
| `retries`, `retry_delay` | Repetitions after an error and pause in seconds |
| `thresholds` | Limits per value: `{"co2": {"warning": 1000, "critical": 2000}}` |
| `attributes` | Inputs, see below |
| `return` | Result fields with `type`, `unit`, `label`, optionally `labels` per value |

| Attribute field | Meaning |
|---|---|
| `type` | `integer`, `float`, `string` or `array` (choice from `values`) |
| `gpio` | `true`: physical pin, checked for double use |
| `static` | `true`: set during setup. `false`: control. The first choice becomes buttons |
| `argument` | `false`: setting only, not passed to the script |
| `pins` | Allowed pins. If missing, all usable pins are allowed |
| `overlay` | Overlay for this pin (e.g. `dht11`), the app adds it to `config.txt` |
| `widget` | `switch` (with `on`, `off`, `read`) or `timer` (duration in ms, `aliases`: earlier names) |
| `label`, `labels` | Display names of the field and its values |
| `default`, `min`, `max`, `optional` | Default, limits, may stay empty |
| `example` | Sample value of a control for the interfaces in the dashboard |
| `when` | Field applies only for these values of an earlier field, e.g. `{"connection": ["pwm"]}` |
| `pinsBy`, `labelBy` | Allowed pins or label depending on an earlier field: `{"connection": {"pwm": [...]}}` |
| `boards` | Choice values only on these models: `{"uart_7_29": ["pi4", "pi5"]}` |
| `history` | `false`: does not count for the history, it stays when the value changes |
| `suggest` | `serial-usb`: offers connected USB serial adapters |

</details>

## How it was made

Concept, requirements and testing by thr-developer, implemented with AI assistance (Claude). Decisions and reasons are listed in
[docs/design-decisions.md](docs/design-decisions.md).

## Author & contact

Developed by thr-developer – https://github.com/thr-developer. Questions, ideas and bugs: please open an issue.

If you use or extend this project, we would be happy about a link back to
<https://github.com/thr-developer/pi-gpio-dashboard>. This is a request, not an obligation.

## License

Copyright (C) 2026 thr-developer – GPL-3.0-only, see [LICENSE](LICENSE).
