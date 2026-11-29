**English** | [Deutsch](operation.de.md) · [← Overview](../README.md)

# Operation and updates

## Checking

After a restart:

```bash
sudo reboot
```

Service, expected `active`:

```bash
systemctl is-active pi-gpio-dashboard
```

Failed services, expected empty:

```bash
systemctl --failed
```

Web server, expected `200`:

```bash
curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1/
```

Device types, expected `"error": null` and the right name under `board`:

```bash
curl -s http://127.0.0.1/api/types
```

Values after two minutes, expected current `values` per sensor:

```bash
curl -s http://127.0.0.1/api/values
```

1-Wire (if present), expected an entry `28-…`:

```bash
ls /sys/bus/w1/devices/
```

Errors in the log, expected no output:

```bash
journalctl -u pi-gpio-dashboard --since -10min | grep Traceback
```

Load, expected more than 50 MB available and `throttled=0x0`:

```bash
free -m; uptime; vcgencmd get_throttled
```

In the browser `http://<hostname>/`: dashboard with pin layout (40 pins), "Measure now" for each sensor. After five minutes "History" shows
a curve.

## Updating

The script fetches the new version itself, in your own checkout run `git pull --ff-only` first:

```bash
sudo bash install.sh
```

Your own data (`configuration.json`, `.startwerte`,
`/var/lib/pi-gpio-dashboard/messwerte.db`) are not in Git and stay.

## Logs

`journalctl -u pi-gpio-dashboard -f` shows the running app. Detach long commands on small devices from SSH (`systemd-run`) so that a lost
connection does no harm, and do not run several installations at once. A Zero 2 W once restarted during `apt`, the cause is unknown
(probably the hardware watchdog with little memory).

## Backing up the measurements

Do not simply copy the file while the app is running. `sqlite3` (package `sqlite3`) creates a clean copy:

```bash
sudo -u gpiodash sqlite3 /var/lib/pi-gpio-dashboard/messwerte.db ".backup '/var/lib/pi-gpio-dashboard/backup.db'"
```

## Uninstall

`sudo bash uninstall.sh` removes only what `install.sh` created, data stays unless `--daten`. Details:
[installation.md](installation.md#uninstall).

## Password forgotten

```bash
sudo pi-gpio-dashboard-passwort --reset
```

Removes the password and shows a new setup code; set a new password under Settings. API keys and MQTT settings stay.
