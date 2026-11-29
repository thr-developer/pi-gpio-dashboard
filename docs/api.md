**English** | [Deutsch](api.de.md) · [← Overview](../README.md)

# Interfaces (API)

Pins are physical pin numbers (1 to 40). Errors come as `{"error": "..."}`, in the language of `?lang=de|en` or the header
`Accept-Language` (German without both). Login is optional, see [Login and API keys](#login-and-api-keys). CORS applies to the reading
interfaces only.

## Reading values (for other devices)

Returns the last measured value (the app measures every minute) and does **not** query the sensor again. `<id>` is shown in the dashboard
under "JSON interfaces" of the device and in `/api/apis`. It stays the same when editing. The dashboard shows a short selection, all are
listed here.

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/values` | Latest values of all devices |
| GET | `/api/devices/<id>/value` | Latest value of a device |
| GET | `/api/devices/<id>/value/<field>` | One field, e.g. `temperature`, `humidity`, `co2` |
| GET | `/api/devices/<id>/value/<field>?format=text` | The value as plain text |
| GET | `/api/devices/<id>/history?hours=24` | History, at most 300 points, up to 17520 hours |
| GET | `/api/devices/<id>/apis` | Interfaces of this device |
| GET | `/api/apis` | Interfaces of all devices |

`timestamp` is Unix time in milliseconds, `age_s` the age in seconds. If `error` is set, the last attempt failed and `values` is the last
valid state. After a restart 503 is returned until the first measurement.

Example `/api/devices/mhz19c-10-8/value`:

```json
{"id": "mhz19c-10-8", "name": "MH-Z19C (CO2)", "sensorId": "mhz19c", "values": {"co2": 1150},
 "units": {"co2": "ppm"}, "timestamp": 1795557000000, "age_s": 12.4, "warning": null, "error": null}
```

## Devices

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/types` | Device types, usable pins with GPIO number, pin layout (`header`), errors in `sensors.json` |
| GET | `/api/devices` | Devices with the latest result |
| POST | `/api/devices` | Add: `sensorId`, `values`, optionally `label` (201) |
| PUT | `/api/devices/<id>` | Change: `values`, `label`. `values` of an output: `pin` and `start` (`"0"` or `"1"`, as text, default `"0"`) |
| PUT | `/api/devices/<id>/duration` | Store the duration for the dashboard: `{"ms": 1500}`, `null` for permanent. Switches nothing |
| DELETE | `/api/devices/<id>` | Remove |
| GET, POST | `/api/devices/<id>/run` | Measure or operate, see examples. **Switching only via POST**, GET only measures or reads (`?state=status`) |
| GET, POST | `/api/devices/<id>/diagnose` | Self-test of a sensor with `"diagnose": true` (MH-Z19C): `ok`, `message`, `checks` (each step with `ok` and `message`), `data`, `needsReboot`. Queries the sensor, switches nothing. The last result is in `/api/devices` as `diagnosis` |

POST and PUT expect JSON. Errors: 400 (invalid input), 404 (not found), 409 (pin in use), 415 (no JSON), 500 (script error), 502
(measurement failed), 503 (history not available), 504 (timeout).

## Examples

`<pi>` is the host name of your Pi. Ready-made addresses with the right ID are shown in the dashboard.

**Reading**

```
curl http://<pi>/api/devices/dht22-7/value
curl "http://<pi>/api/devices/dht22-7/value/temperature?format=text"
```

**Measuring again** (queries the sensor, the value is then also under `/value`)

```
http://<pi>/api/devices/dht22-7/run
http://<pi>/api/devices/mhz19c-10-8/run
```

**Reading the state via GET**

```
http://<pi>/api/devices/<id>/run?state=status
```

**Operating via POST** (switching via GET answers 405)

```
curl -X POST -H "Content-Type: application/json" -d "{\"state\": \"on\"}" http://<pi>/api/devices/<id>/run
curl -X POST -H "Content-Type: application/json" -d "{\"state\": \"on\", \"ms\": 1000}" http://<pi>/api/devices/<id>/run
curl -X POST -H "Authorization: Bearer <key>" -H "Content-Type: application/json" -d "{\"state\": \"off\"}" http://<pi>/api/devices/<id>/run
```

Answer: `{"data": {"state": "on"}, "warning": null}`

**Duration** `ms` (10 to 86400000, i.e. 10 ms to 24 h) applies to `on`. The answer comes at once and contains `remaining_ms`, the server
switches the output off by itself. Without `ms` (or with `0`) it stays on; the duration stored in the dashboard does not apply to other
calls. `off` cancels the timer immediately, another `on` with `ms` starts it again, `on` without `ms` makes it permanent, `status` changes
nothing. The earlier name `switchback` (also milliseconds) is still accepted. `/value` and `/api/values` contain `remaining_ms` (`null`
without a timer).

Very short times are not exact: every switch starts `pinctrl`, on small models the pulse can be longer than requested.

**Changed:** earlier versions also switched via GET (`?state=on`). Since then switching works only via POST, so that link previews
and foreign pages cannot switch. Adjust old scripts and bookmarks.

**Python**

```python
import requests
value = requests.get("http://<pi>/api/devices/mhz19c-10-8/value", timeout=5).json()
print(value["values"]["co2"], value["units"]["co2"], value["age_s"])
requests.post("http://<pi>/api/devices/<id>/run", json={"state": "on"}, timeout=20)
```

**Home Assistant** (`configuration.yaml`)

```yaml
rest:
  - resource: http://<pi>/api/devices/dht22-7/value
    scan_interval: 60
    sensor:
      - name: "Temperature Pi"
        value_template: "{{ value_json['values']['temperature'] }}"
        unit_of_measurement: "°C"
rest_command:
  output_on:
    url: http://<pi>/api/devices/<id>/run
    method: POST
    headers:
      Authorization: "Bearer <key>"     # only needed with a password
    content_type: application/json
    payload: '{"state": "on"}'
```

## Login and API keys

Without a password the API is open. The reading interfaces above (`/api/values`, `/value`, `/history`, `/apis`) stay open
without login also with a password. Otherwise, with a password every request needs the session of the dashboard or an API key in the header
`Authorization: Bearer <key>` (create it on the Settings page). Requests from a browser that change something need the CSRF token of
the page and must come from the app's own page; with an API key that is not needed. Unknown host names are rejected (400). See
[security.md](security.md).

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/auth/status` | `passwordSet`, `loggedIn`, `csrf`, list of API keys (without the key) |
| POST | `/api/auth/login` | `{"password": "..."}` (also the page `/login`) |
| POST | `/api/auth/logout` | Log out |
| POST | `/api/auth/password` | Set `{"setupCode": "...", "new": "..."}`, change `{"old": "...", "new": "..."}`, remove `{"old": "...", "new": ""}` |
| POST | `/api/auth/keys` | Create a key `{"label": "..."}`, the answer contains it once |
| DELETE | `/api/auth/keys/<id>` | Delete a key |
| GET, PUT | `/api/settings/mqtt` | MQTT settings (without the password, only `passwordSet`) and status |
| POST | `/api/settings/mqtt/test` | Test the connection once |
| GET | `/api/settings/mqtt/status` | MQTT status |

## Sensors directly (earlier format)

| Method | Path | Purpose |
|---|---|---|
| GET | `/sensors` | Content of `sensors.json` |
| GET | `/sensor/<id>/<pin>[/<pin2>]` | Measure, e.g. `/sensor/dht22/7`. Header `X-Warning` for limits |
| GET | `/sensor/gpioout/<pin>?state=status` | Read the state of an output that is set up |
| POST | `/sensor/gpioout/<pin>?state=on&ms=5000` | Switch an output that is set up (`ms` or earlier `switchback`, answers at once) |

## System, configuration, history

| Method | Path | Purpose |
|---|---|---|
| GET | `/` | Dashboard |
| GET | `/system/status` | CPU temperature and status |
| GET | `/system/time` | Time (UTC) |
| GET | `/configuration/load` | Read the configuration |
| POST | `/configuration/save` | Replace the configuration, the list `tasks` is mandatory |
| GET | `/history/load?sensor_id=...&since=...` | History by type; `since` as Unix ms or ISO 8601. At most 20,000 values, otherwise 400 |
| POST | `/api/system/reboot` | Restart the Pi, JSON `{"confirm": true}` |
