**English** | [Deutsch](troubleshooting.de.md) · [← Overview](../README.md)

# Troubleshooting

| Symptom | Cause and remedy |
|---|---|
| Everything takes long | Normal, the Zero W has one core. Do not interrupt. A script may take 15 seconds. If that is not enough, raise `"timeout"` of the type in `sensors.json` (no restart needed) |
| Page loads slowly via `….local` (Windows, about 11 s) | Name resolution on the PC, not the Pi. Use the IP address of the Pi |
| SSH does not find the name | Wait a few minutes, take the IP address from the router, the Zero W needs 2.4 GHz Wi-Fi |
| DHT22 sometimes returns nothing | Normal, the app tries up to three times. If permanent: check the wiring, see [hardware.md](hardware.md) |
| DHT22: "No DHT22 active on GPIO…" | Pi not restarted yet, or the pin could not be added to `config.txt` |
| MH-Z19C drops out | Normal, the app measures up to two more times. Otherwise press "Self-test" on the card: it names the failing step (UART not in `config.txt`, restart needed, serial console, access, no answer, checksum, no PWM edges, PWM period, value out of range) |
| 1-Wire: no `28-…`, entries `00-…` | The data line is LOW: resistor missing or wrong wiring. Switch the Pi off before rewiring |
| `pinctrl is missing` | Install the package `raspi-utils-core` |
| `No access to /dev/serial0` | Add the user to the group `dialout`, or the service template is not up to date |
| `Pin … not allowed` | Edit the device and choose an allowed pin |
| `unable to open database file` | Folder `/var/lib/pi-gpio-dashboard` is missing or does not belong to `gpiodash`, check the service template |
| `database is locked` | Another program keeps the file open, e.g. a copy tool. Close it and try again |
| Password forgotten | On the Pi: `sudo pi-gpio-dashboard-passwort --reset`, then set a new one under Settings with the setup code shown |
| "Unknown host name" (400) | The page was opened under a name the Pi does not know. Add it in `/etc/default/pi-gpio-dashboard` as `GPIO_APP_ALLOWED_HOSTS=name`, then `sudo systemctl restart pi-gpio-dashboard` |
| "Security check failed" (403) | Reload the page (new CSRF token). Scripts: use POST without a browser or an API key |
| Old GET links no longer switch (405) | Switching works only via POST, see [api.md](api.md) |
| `Address already in use` in the log | Another web server (e.g. Apache) uses port 80 |
