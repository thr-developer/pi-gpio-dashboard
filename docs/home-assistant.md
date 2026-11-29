**English** | [Deutsch](home-assistant.de.md) · [← Overview](../README.md)

# Home Assistant (MQTT)

The Pi sends its devices to Home Assistant via MQTT. With discovery they appear by themselves: one Home Assistant device per Pi (name =
host name), below it every output as a switch, every sensor value as a sensor (temperature, humidity, CO₂) and the self-test as a
diagnostic sensor. Outputs can be switched from Home Assistant.

## 1. Home Assistant (e.g. Home Assistant Green)

1. **Mosquitto broker:** Settings → Add-ons → Add-on store → "Mosquitto broker" → Install → Start, enable "Start on boot".
2. **User for the Pi:** Settings → People → Users (advanced mode on) → Add user, e.g. `pi-gpio`, with a password. Mosquitto accepts
   Home Assistant users.
3. **MQTT integration:** Settings → Devices & services. Home Assistant usually suggests "MQTT" by itself → Configure. Otherwise "Add
   integration" → MQTT → Broker `core-mosquitto`.

## 2. In the app

Page **Settings** → **MQTT / Home Assistant**. Setup goes in two steps, each shows only what is needed:

1. **Find the broker:** address of Home Assistant, default `homeassistant.local` (otherwise its IP address). "Next" checks that a
   broker answers there.
2. **Log in:** the user from step 2 above (default name `pi-gpio`) and its password. "Connect" tests the login, saves and turns MQTT
   on. The password is never shown again, only "set".

Afterwards the section only shows the state (also in the collapsed header): status (connected, disconnected or the error), the last message, "Turn off" and "Change setup".

Everything else is under **Advanced settings** and usually needs no change:

| Field | Default |
|---|---|
| Port | `1883` (with TLS usually `8883`) |
| TLS | off in the home network; on with your own certificate: CA file on the Pi, "do not verify" only for tests |
| Client ID | `pi-gpio-dashboard-<host name>` |
| Topic prefix | `pi-gpio-dashboard/<host name>` |
| Home Assistant discovery | on, discovery prefix `homeassistant` |
| Retain | on (Home Assistant sees the last value after a restart) |
| QoS, interval | 1, 60 seconds |

## Topics

| Topic | Content |
|---|---|
| `<prefix>/availability` | `online` / `offline` (last will) |
| `<prefix>/<device>/state` | latest values as JSON, e.g. `{"temperature": 21.4, "humidity": 48}` or `{"state": "on"}` |
| `<prefix>/<device>/set` | command for outputs: `ON`, `OFF` or JSON `{"state": "ON", "ms": 1000}` (on for 1 s) |
| `<prefix>/<device>/diagnosis` | self-test `{"ok": true, "message": "..."}` |
| `<prefix>/<device>/event` | input in button mode: `{"event_type": "press"}` per press, not retained |
| `homeassistant/.../config` | discovery entries; removed again when a device is deleted |

Inputs (GPIO In) appear as `binary_sensor` (on = pressed or closed). In button mode an `event` entity "press" and a device trigger
(for automations) are added. Earlier button devices keep their `unique_id`.

Commands switch only outputs that are set up, through the same logic as the dashboard (including the timer). Values are sent at the
interval and right after changes.

## Without MQTT: REST with an API key

Create a key on the Settings page (shown once). The page shows a ready example for `rest_command` and a REST sensor. Switching only via
POST, header `Authorization: Bearer <key>`. See also [api.md](api.md).

## Problems

| Status | Cause |
|---|---|
| "No answer from the broker" | address or port wrong, add-on not started, firewall, TLS on a port without TLS |
| "Broker refuses" | user or password wrong |
| "python3-paho-mqtt is missing" | run `install.sh` again |
| Devices do not appear | discovery off, or the discovery prefix is not `homeassistant` |
