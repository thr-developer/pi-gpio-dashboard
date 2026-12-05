**English** | [Deutsch](CHANGELOG.de.md)

# Changes

## Unreleased

- Interface, messages and documentation in English and German
- Measurements in SQLite instead of MariaDB, with a migration script
- Outputs via pinctrl instead of pigpio
- MH-Z19C via UART on pins 8/10, extra UARTs on Pi 4 and Pi 5 (pins 7/29, 24/21, 32/33), PWM on any free GPIO (libgpiod) or a USB serial adapter. Only what the model has is offered, the app adds the UART to `config.txt`
- Self-test for the MH-Z19C on the card and as `/api/devices/<id>/diagnose`: names the failing step instead of failing silently
- DHT22 via the kernel driver
- MQTT / Home Assistant as a guided setup in two steps (find broker, log in), then only the state; "Connect" tests, saves and turns it on. Port, TLS, prefixes, QoS, interval, retain and discovery under "Advanced settings"
- State in every section header: port with address, API key and MQTT set up (green) or not (red); explanation of what the API key is for
- Password: state in the section header and below it, green check "Password set" or a red notice without a password
- Settings: all sections collapsed (a link like `/settings#port` opens the section), the port choice always shows the current port, choice and button on one line
- Commands in the interface (e.g. `sudo pi-gpio-dashboard-passwort --reset`, self-test hints, error messages) are shown in a grey box; clicking the box or the copy icon copies the command, also over http
- `install.sh` installs and updates everything, own service user, program in `/opt`
- `install.sh` deletes no existing software: no uninstalling, `apt-get install --no-remove`, stops on foreign files at its target paths, `--uninstall` removes only its own parts. `--purge-old`, `--purge-old-packages`, `--old-dir` and `--yes` removed, manual steps in `docs/installation.md`
- Own names: service `pi-gpio-dashboard`, data `/var/lib/pi-gpio-dashboard`, port file `/etc/default/pi-gpio-dashboard`, sudo rule `092-pi-gpio-dashboard`, helper `pi-gpio-dashboard-dht-overlay`. Older installations (`gpioapp`, `/var/lib/gpio-app`) are taken over by copying, the originals stay; services on the same pins are reported, not stopped
- `install.sh` evaluates `apt-get update`: network errors and broken main sources stop it, a broken third-party source only warns (file and URL), `--disable-broken-sources` renames it to `*.disabled`
- File `VERSION`, `install.sh --version`, unknown options are reported with the script version
- `install.sh` installs without asking: inventory and plan (apt simulation incl. upgrades), then it installs and skips what is present; summary with done, skipped and notes. Port 80 or automatically the first free one from 8000 to 8005. Works the same with `curl | sudo bash`, `--dry-run` for the plan only, `--yes` has no effect any more. Other services are never stopped, started or disabled, packages never removed. Newly installed packages are noted in `/var/lib/pi-gpio-dashboard-install/manifest` (root only, 0700/0600; `uninstall.sh` trusts only a root-owned list with valid package names; the earlier list in the data folder is not taken over)
- Fix: `install.sh` stopped and rolled back while creating the setup code (SIGPIPE under `pipefail` in the helper); a failing setup code now only warns
- Fix: `install.sh` no longer stops with "df: /opt: No such file or directory" when /opt is missing; missing system folders are created (root, 755)
- Fix: `install.sh` no longer restarts the Pi without `--reboot` (with `--uart` only a note "restart needed")
- `uninstall.sh` (also `install.sh --uninstall`): removes only what `install.sh` created, without asking; `--daten`, `--pakete` (manifest), `--config`, `--dry-run`
- Fix: `install.sh` no longer overwrites its own variables with `/etc/os-release`
- New interface: tiles, switch, timer, dialogs and messages with Bootstrap, explanations in the pin layout
- The app adds the DHT22 pin itself, button to restart
- `/history/load` limited to 20,000 values, `/history/save` removed
- Allowed pins per device type, wrong pins are rejected or marked
- pigpio and pigpiod are no longer needed
- Served by waitress on port 80, without Apache, gzip in the app
- Start value for outputs after boot
- Timer for outputs in milliseconds (10 ms to 24 h), cancellable, remaining time on the card. `on` with `ms` answers at once
- Reading interfaces per device, pin layout, condensed history
- Documentation in `docs/`, license GPL-3.0

### Login, settings, Home Assistant

- Optional password without user name; first password with a one-time setup code from `install.sh`, reset with `sudo pi-gpio-dashboard-passwort --reset`. Warning band without a password
- New page Settings: password, API keys (Bearer, only a hash stored), MQTT / Home Assistant with discovery, connection test and status
- API keys without a name are called `homeassistant - DD.MM.YYYY HH:MM`; older keys without a name are shown that way
- The visible name is "pi-gpio-dashboard" everywhere (page titles, headings, README) instead of "GPIO-App"
- Settings in the header as a three-dot symbol (⋮) instead of a text link; back link on the Settings page "← pi-gpio-dashboard"
- The warning band without a password can be hidden per browser ("Hide"); "Show warning again" on the Settings page. It appears again when a password is removed later
- The warning band without a password now sits at the bottom, above the form under "Add device", instead of at the top below the header
- Show and change the port on the Settings page: only 80 or 8000 to 8005 (a choice, no free input, the backend checks the same list), ports in use are blocked, confirmation shows the new address, with a password only after login, never with an API key. Helper `pi-gpio-dashboard-port` (sudo rule with exactly these seven values) changes it as its own systemd unit, waits up to 30 s for an answer and otherwise restores the old port; the page follows to the new address or back. `install.sh` picks only 80 or 8000 to 8005 by itself, installs helper and rule, `uninstall.sh` removes them. `GPIO_APP_ALLOWED_HOSTS` with a port counts for every port
- New device type **GPIO In** (next to GPIO Out) for buttons, switches, reed contacts, PIR, water sensors and limit switches: pull-up/pull-down/none, inverted, debounce time, button mode (counts presses) or switch mode, optionally toggles or follows an output. The app watches the pin continuously (libgpiod, otherwise pinctrl). Home Assistant: `binary_sensor`, in button mode also `event` and a device trigger. Earlier button devices (`taster`/`button` from the README example) keep working as GPIO In in button mode, history and `unique_id` stay
- Reading (`/api/values`, `/value`, `/history`, `/apis`) stays open without login, also with a password
- **Breaking change:** switching only via POST. `GET /api/devices/<id>/run?state=on` and `GET /sensor/gpioout/<pin>?state=on` answer 405; GET only measures or reads (`?state=status`). `/sensor/gpioout/<pin>` only for outputs that are set up
- Always active: host check (`GPIO_APP_ALLOWED_HOSTS`), origin check and CSRF token for changes from a browser, no embedding, no internal details in error messages
- `install.sh` also installs `python3-paho-mqtt` and the helper `pi-gpio-dashboard-passwort`, shows the setup code; `uninstall.sh` removes the helper

### Tests and CI

- Automated tests with pytest in `tests/`, without a Raspberry Pi: pinctrl and the sudo helpers are simulated, MQTT is replaced, libgpiod and serial ports are never opened, system files such as `config.txt` are never touched. They cover `sensors.json`, input checks including pins in use, login and API keys, measurements and condensing in SQLite, and translations
- GitHub Actions runs the tests on every push and pull request with Python 3.11 (Bookworm) and 3.13 (Trixie); test badge in the README
- `requirements-dev.txt` for development and CI, `requirements.txt` for the Pi is unchanged
- `CLAUDE.md` with the rules for AI agents
- The behaviour of the app is unchanged

## Open

- Test outputs via pinctrl on real pins
- Test MH-Z19C and DHT22 with real sensors
- Test MH-Z19C via extra UART, PWM and USB with real sensors
