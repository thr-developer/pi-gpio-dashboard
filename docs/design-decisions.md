**English** | [Deutsch](design-decisions.de.md) · [← Overview](../README.md)

# Design decisions

Every decision can be taken back via Git. The numbers match the [German version](design-decisions.de.md).

| No. | Decision | Reason |
|---|---|---|
| 1 | `sensors.json` is the only source for device types. Backend and dashboard contain no code for single types. | The number of sensors grows. A new type needs only a script and an entry. |
| 2 | The existing format is extended, not replaced: `static: true` means "set during setup", `static: false` means "control". | Existing entries in `configuration.json` stay valid. |
| 3 | `sensors.json` is re-read on every change. If it is broken, the last valid state applies and the dashboard shows the error. | No restart for new sensors. |
| 4 | Frontend as one HTML page with its own CSS and JavaScript, served by Flask. No jQuery. | Works without internet, little load, no foreign scripts. Bootstrap see no. 38. |
| 5 | The old interfaces are removed, the addresses `/console`, `/mb` and `/mg` no longer exist. | They overwrote `configuration.json` without the new fields. |
| 6 | No CORS for switching and saving. | Otherwise any web page in a user's browser could read data and replace the configuration. |
| 7 | Measurement errors are errors (HTTP 502) and do not enter the history. | They used to be returned with HTTP 200. |
| 8 | The poller calls the measurement directly and measures only types with `type: sensor`. | Outputs must never switch on their own. |
| 9 | Outputs use the same script principle as sensors. Timers see no. 42. | One way for all types. |
| 10 | Measurements are in the table `history_ms` (Unix ms). Devices without a pin use `pin1 = 0`. Changing the pin starts a new history. | The earlier table mixed date formats. |
| 11 | Reached at `http://<hostname>/` on port 80. Replaced by no. 31. | Short address. |
| 12 | Measurements stay 730 days. | Two sensors are about 1 million rows a year. |
| 13 | Old values were copied into `history_ms` without stored measurement errors. | One time conversion of earlier data. |
| 14 | No login. Replaced by no. 43. | Meant for a device on your own network. Anyone on it can switch and configure. See "Deliberately open". |
| 15 | Devices are set per Pi (`configuration.json`, not in Git). The interface always shows pin and GPIO. The physical pin is stored. | |
| 16 | Only free pins can be chosen. While editing, the own pin stays available. Open pages reload after an update, except during input. | An old open page would show an old state. |
| 17 | The pin layout in the dashboard is self-made (HTML and CSS). | The app works with BCM numbers. Used pins come live from `configuration.json`. |
| 18 | Horizontal pin layout as a calm table (2 rows with 20 pins). | Calm picture, fits without scrolling. |
| 19 | Power, ground and pins with a special function have a subtle colored background. | Used pins (green) stand out. |
| 20 | Values older than 30 days are condensed to one mean per 10 minutes (hourly, in sections). Short peaks are lost. | Otherwise the history gets slow on the Zero over time. |
| 21 | Fixed texts stay in the frontend. The backend supplies the name of the Pi. | What does not change may be in the frontend. |
| 22 | The MH-Z19C is repeated up to two times (2 s pause) and the checksum of the answer is checked. | The sensor drops out from time to time. |
| 23 | `docs/` and `deploy/` describe the setup of further Pis. | A device should be set up without a password in the repository. |
| 24 | Reading interfaces per device, with CORS. They return only the last value. Switching and changing stays without CORS. | Other devices should not put extra load on the sensor. |
| 25 | The dashboard shows a short selection of interfaces, all others are in `/api/apis` and `api.md`. | They repeat what `/value` already returns. |
| 26 | Operating and measuring also work via GET. Replaced by no. 44. The dashboard shows ready examples to copy, not as links. | Risk: link previews or foreign web pages can switch. Without a login this cannot be prevented completely. |
| 27 | The pin layout is always at the top of the page. | |
| 28 | Earlier: `pigpiod` only local. No longer needed since no. 32. | Pins could be switched from the whole network. |
| 29 | Every output has a start value (0 or 1, default 0). The app sets it once per boot, before the web server runs. Restarting only the app leaves outputs as they are. | The poller still never switches. Until the app runs, the pin is an input. |
| 30 | No credentials in the repository. | |
| 31 | The app serves itself with `waitress` on port 80, without Apache. The service may open port 80 without root (`CAP_NET_BIND_SERVICE`). | Less memory and fewer parts on the Zero W. The Flask server is only for development. |
| 32 | Outputs are switched by `pinctrl` instead of pigpio. The value and the output mode are set in one call, the state stays after the script. | No separate service, also works on the Pi 5. `lgpio` releases the pin at the end of the script. |
| 33 | The MH-Z19C uses a real UART, PWM via libgpiod or a USB serial adapter, chosen per device. Which UART exists on which model is in the catalog. | Works without pigpio and on every model including the Pi 5. Pins 8/10 alone allowed only one sensor. |
| 34 | Allowed pins per field are in `sensors.json` (`pins`). Existing devices on another pin stay and are marked. | Wrong pins are noticed during setup, nothing is deleted silently. |
| 35 | The DHT22 uses the kernel driver `dht11`. The device tree shows which pins are already active. | More reliable and independent of the model. |
| 36 | Several MH-Z19C per Pi; a UART can only be used once (its pins are taken). | PWM and USB need no UART. |
| 37 | The app adds the DHT22 pin to `config.txt` itself and offers a restart button. A helper with a narrow `sudo` rule does it, own lines only. | No console knowledge needed. Restart without a login is accepted deliberately. |
| 38 | Dialogs, messages and explanations use Bootstrap 5 (modal, toast, tooltip, popover), served locally, only an excerpt of the CSS. | Consistent, offline, without changing the rest of the design. |
| 39 | Controls are described in the catalog (`widget`: `switch`, `timer`), the backend supplies the pin explanations. | The frontend still knows no single type. |
| 40 | Measurements in SQLite instead of MariaDB (WAL, one connection per thread). | No separate service, saves a lot of memory on the Zero W, no login. |
| 41 | Interface and messages in German and English. The base language in the code is German, `static/i18n/en.json` holds the translation. | Usable without German, no extra package. |
| 42 | The timer of an output runs in the server, not in the script, 10 ms to 24 h, and can be cancelled. The switch script is called inside the app. Running timers are stored, a restart of only the app continues them. If a device is removed or moved to another pin, its output is switched off. | Manual clicks no longer wait. Starting Python for every switch would be far too slow for short times. |
| 43 | Login with a password only, no user name. Optional: without a password the app stays open and shows a warning band. The first password needs a one-time setup code from `install.sh`; reset on the Pi with `sudo pi-gpio-dashboard-passwort --reset`. | One shared device in the home network; a user name adds nothing. Whoever can log in on the Pi can reset it anyway. |
| 44 | Always active, with or without password: switching only via POST, host check, origin check and CSRF token for changes from a browser, no embedding in other pages. Replaces no. 26 (switching via GET). | Link previews, foreign pages and DNS rebinding could otherwise switch. |
| 45 | API keys for Home Assistant & co. (Bearer header, only a hash stored) and MQTT with Home Assistant discovery, set up on the Settings page. | Home Assistant can switch and read without the browser session; with discovery the devices appear by themselves. |
| 46 | Session cookie `SameSite=Lax`, not `Strict`. | With `Strict`, a link from another page (e.g. the Home Assistant dashboard) arrives without the cookie and shows the login page although one is logged in. CSRF protection comes from the token and the origin check, Lax does not weaken it. |
| 47 | Reading stays open without login, also with a password (`/api/values`, `/value`, `/history`, `/apis`, GET only, CORS as before). Everything that changes something needs the login or an API key. | Simple displays and other devices on the network can keep reading values without a key. Measurements are not secret in the home network; switching is what needs protection. |

## Deliberately open

- **Outputs via pinctrl have not been tested on real pins yet**, only simulated.
- **DHT22 and MH-Z19C have not been tested with real sensors using the new method**, only simulated.
- **MH-Z19C via extra UARTs, PWM and USB** only simulated, not tested with a real sensor.
- **1-Wire is off by default.** The DS18B20 is in the catalog but measures only after enabling it.
- **Power failure during a timer.** The output is then not switched off reliably.
