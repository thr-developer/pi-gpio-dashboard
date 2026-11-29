**English** | [Deutsch](security.de.md) · [← Overview](../README.md)

# Security

The app is meant for a **trusted local network**. Do not expose it to the internet and do not open ports in the router; access from
outside belongs behind a VPN.

## Password (optional)

- **Password only, no user name.** Set it on the page **Settings** (link at the top). Without a password everything stays open, and the
  dashboard shows a warning band: "No password set – anyone on the network can control everything". "Hide" hides it in this browser
  only; it comes back on the Settings page ("Show warning again") and when a password is removed later.
- **First password:** needs the one-time **setup code** that `install.sh` shows in its summary. The code is invalid after use.
- **Change or remove** (set it back to empty) on the Settings page, the current password is needed.
- **Forgot the password?** On the Pi:

  ```bash
  sudo pi-gpio-dashboard-passwort --reset
  ```

  This removes the password and prints a new setup code. API keys and settings stay. (`pi-gpio-dashboard-password` is the same script.)
- The password is stored only as a hash (scrypt, otherwise PBKDF2) in `/var/lib/pi-gpio-dashboard/auth.json` (0600, service user).
  Failed attempts are slowed down per address (exponentially from the third one, at most 5 minutes).
- The session cookie is `HttpOnly` and `SameSite=Lax` (`Secure` with HTTPS). The secret is random, in
  `/var/lib/pi-gpio-dashboard/.session-key` (0600).

**Reading always stays open,** also with a password: `GET /api/values`, `/api/devices/<id>/value[/<field>]`, `/history`, `/apis`
and `GET /sensor/gpioout/<pin>?state=status`. Anyone on the network can read measurements and device IDs. Everything that changes
something (switching, devices, settings, restart, self-test) needs the login or an API key.

## API keys (Home Assistant & co.)

Created and deleted on the Settings page, shown in plain text **once** (copy button), stored only as a hash. Without a name a key is
called `homeassistant - DD.MM.YYYY HH:MM` (local time of the Pi). Use them in the header
`Authorization: Bearer <key>`. With a key no CSRF token or origin check is needed. Without a password the API stays open as before (switching
only via POST).

## Always active, with or without password

- **Switching only via POST.** `GET /api/devices/<id>/run` only measures or reads a state (`?state=status`). The earlier switching addresses
  via GET answer 405 with a note. `/sensor/gpioout/<pin>` works only for outputs that are set up, switching via POST.
- **Host check:** only the Pi's own names and addresses (host name, `<host name>.local`, its IP addresses, `localhost`). More names in
  `/etc/default/pi-gpio-dashboard`: `GPIO_APP_ALLOWED_HOSTS=name1,name2` (`*` for all), then `sudo systemctl restart pi-gpio-dashboard`.
  This protects against DNS rebinding. Only the name is compared; an entry with a port (`name:8080`) counts for every port, also after a
  port change.
- **Changes from a browser** (POST, PUT, DELETE) only from the app's own page (`Origin`/`Referer`) and with a CSRF token.
- **Not embeddable** in other pages (`X-Frame-Options: DENY`, `frame-ancestors 'none'`).
- **Error messages** contain no internal details; those go to the service log only.
- **MQTT** commands switch only outputs that are set up, through the same checks as the dashboard. The MQTT password is never sent back
  to the browser.

## System

- **Outputs** are switched by `pinctrl` with the rights of the group `gpio`, there is no network service for it. If `pigpiod` from an
  earlier installation is still running, turn it off (`sudo systemctl disable --now pigpiod`).
- **Measurements** are in a local file, there is no database service.
- **Restart** of the Pi via the interface: POST with confirmation only (with a password: only after logging in).
- The service runs as `gpiodash` (no login) without root. Without a password it may use `sudo` only for: adding or removing a DHT22 pin or
  a UART for the MH-Z19C in `config.txt` (only the fixed entries of the rule; `/usr/local/sbin/pi-gpio-dashboard-dht-overlay` checks its
  input, changes only its own lines, makes a backup first), `systemctl reboot` and changing the port: only
  `/usr/local/sbin/pi-gpio-dashboard-port` with exactly one of 80, 8000, 8001, 8002, 8003, 8004, 8005, each listed on its own, no
  wildcards. The script checks the list again itself, changes only `GPIO_APP_PORT` and restarts only the app's own service. The app
  changes the port only after login (with a password), with confirmation, never with an API key. The rule is in
  `deploy/pi-gpio-dashboard.sudoers`.

Please report vulnerabilities: [SECURITY.md](../SECURITY.md).
