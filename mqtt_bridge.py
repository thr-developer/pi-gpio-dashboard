# Copyright (C) 2026 thr-developer
# SPDX-License-Identifier: GPL-3.0-only
"""MQTT-Anbindung für Home Assistant: Zustände und Messwerte senden, Ausgänge über MQTT schalten.

- Ein HA-Gerät je Pi (Name = Hostname), darunter alle eingerichteten Geräte als Entitäten (Discovery).
- Availability-Topic mit Last Will, Wiederverbinden mit Backoff (paho).
- Befehle schalten nur eingerichtete Ausgänge, über dieselbe Logik wie das Dashboard (auch Timer in ms).
- Eingänge (GPIO In): binary_sensor, im Modus Taster dazu event und Geräteauslöser je Tastendruck
  (<Präfix>/<Gerät>/event, {"event_type": "press"}, nicht gehalten).
- Entfernte Geräte: Discovery-Eintrag wird gelöscht (leere, gehaltene Nachricht).
Läuft mit paho-mqtt 1.x und 2.x (python3-paho-mqtt).
"""
import json
import os
import re
import socket
import threading
import time

from config_manager import STATE_DIR

PUBLISHED_FILE = os.path.join(STATE_DIR, "mqtt-discovery.json")
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
# Einheit -> (device_class, Einheit für HA)
CLASSES = {"°C": ("temperature", "°C"), "%": ("humidity", "%"), "ppm": ("carbon_dioxide", "ppm")}

_lock = threading.Lock()
_bridge = None
_status = {"state": "off", "message": "", "since": None, "last": None}


def _set_status(state, message=""):
    _status.update(state=state, message=message, since=int(time.time() * 1000))
    if message:
        print(f"[MQTT] {state}: {message}", flush=True)


def status():
    import settings
    s = settings.mqtt_settings()
    return dict(_status, enabled=bool(s.get("enabled")), broker=f"{s.get('host')}:{s.get('port')}" if s.get("host") else "")


def _version():
    try:
        with open(os.path.join(BASE_DIR, "VERSION"), encoding="ascii") as f:
            return f.read().strip()
    except OSError:
        return "?"


def _safe(device_id):
    return re.sub(r"[^A-Za-z0-9_-]", "_", str(device_id))[:64]


def _code(rc):
    """Rückgabewert von paho 1.x (int) und 2.x (ReasonCode) als Zahl."""
    return getattr(rc, "value", rc) if not isinstance(rc, int) else rc


def _new_client(s):
    import paho.mqtt.client as mqtt
    try:
        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=s["clientId"])
    except AttributeError:      # paho 1.x
        client = mqtt.Client(client_id=s["clientId"])
    if s.get("username"):
        client.username_pw_set(s["username"], s.get("password") or None)
    if s.get("tls"):
        import ssl
        client.tls_set(ca_certs=s.get("caFile") or None, cert_reqs=ssl.CERT_NONE if s.get("insecure") else ssl.CERT_REQUIRED)
        if s.get("insecure"):
            client.tls_insecure_set(True)
    return client


def test_connection(s):
    """Einmal verbinden und wieder trennen. (ok, Meldung, erreicht) – erreicht: der Broker hat geantwortet, auch wenn er ablehnt."""
    try:
        client = _new_client(s)
    except ImportError:
        return False, "python3-paho-mqtt fehlt, install.sh erneut ausführen", False
    except Exception as e:
        return False, f"TLS-Einstellung ungültig: {e}", False
    done, result = threading.Event(), {}

    def on_connect(_c, _u, _f, rc, *_rest):
        result["rc"] = rc
        done.set()

    client.on_connect = on_connect
    try:
        client.connect_async(s["host"], int(s["port"]), keepalive=10)
        client.loop_start()
        done.wait(8)
    except Exception as e:
        return False, f"Verbindung gescheitert: {e}", False
    finally:
        try:
            client.loop_stop()
            client.disconnect()
        except Exception:
            pass
    if "rc" not in result:
        return False, "Keine Antwort vom Broker (Adresse, Port, Firewall, TLS prüfen)", False
    if _code(result["rc"]) != 0:
        return False, f"Broker lehnt ab: {result['rc']} (Benutzer, Passwort prüfen)", True
    return True, "Verbindung erfolgreich", True


class Bridge:
    def __init__(self, s):
        self.s = s
        self.prefix = s["topicPrefix"].rstrip("/")
        self.node = _safe(socket.gethostname().lower())
        self.avail = f"{self.prefix}/availability"
        self.stop_event = threading.Event()
        self.wake = threading.Event()
        self.connected = False
        self.ids = {}           # sicherer Name -> Geräte-ID
        self.client = None

    # ------------------------------------------------ Verbindung
    def start(self):
        try:
            self.client = _new_client(self.s)
        except ImportError:
            _set_status("error", "python3-paho-mqtt fehlt, install.sh erneut ausführen")
            return
        except Exception as e:
            _set_status("error", f"TLS-Einstellung ungültig: {e}")
            return
        c = self.client
        c.will_set(self.avail, "offline", qos=1, retain=True)
        c.reconnect_delay_set(min_delay=2, max_delay=120)
        c.on_connect = self.on_connect
        c.on_disconnect = self.on_disconnect
        c.on_message = self.on_message
        _set_status("connecting", f"{self.s['host']}:{self.s['port']}")
        try:
            c.connect_async(self.s["host"], int(self.s["port"]), keepalive=60)
            c.loop_start()
        except Exception as e:
            _set_status("error", f"Verbindung gescheitert: {e}")
        threading.Thread(target=self.loop, name="mqtt-publish", daemon=True).start()

    def stop(self):
        self.stop_event.set()
        self.wake.set()
        if self.client:
            try:
                self.client.publish(self.avail, "offline", qos=1, retain=True)
                self.client.disconnect()
                self.client.loop_stop()
            except Exception:
                pass

    def on_connect(self, client, _u, _f, rc, *_rest):
        if _code(rc) != 0:
            _set_status("error", f"Broker lehnt ab: {rc}")
            return
        self.connected = True
        _set_status("connected", f"{self.s['host']}:{self.s['port']}")
        client.publish(self.avail, "online", qos=1, retain=True)
        client.subscribe(f"{self.prefix}/+/set", qos=1)
        self.wake.set()

    def on_disconnect(self, _client, _u, *rest):
        self.connected = False
        if not self.stop_event.is_set():
            _set_status("disconnected", f"Verbindung getrennt ({rest[-2] if len(rest) >= 2 else (rest[0] if rest else '?')}), neuer Versuch")

    # ------------------------------------------------ Senden
    def publish(self, topic, payload, retain=None):
        if not self.connected:
            return
        if not isinstance(payload, str):
            payload = json.dumps(payload)
        self.client.publish(topic, payload, qos=self.s["qos"], retain=self.s["retain"] if retain is None else retain)
        _status["last"] = {"topic": topic, "ts": int(time.time() * 1000)}

    def loop(self):
        while not self.stop_event.is_set():
            self.wake.wait(self.s["interval"])
            self.wake.clear()
            if self.connected and not self.stop_event.is_set():
                try:
                    self.sync()
                except Exception as e:
                    print(f"[MQTT] Senden gescheitert: {e!r}", flush=True)

    def sync(self):
        from devices import task_id, tasks_of
        from config_manager import load_config
        from sensors import get_sensor
        import runner
        tasks = tasks_of(load_config())
        self.ids = {_safe(task_id(t)): task_id(t) for t in tasks}
        wanted = {}
        for task in tasks:
            sensor = get_sensor(task.get("sensorId"))
            if not sensor:
                continue
            device_id = task_id(task)
            safe = _safe(device_id)
            if self.s["discovery"]:
                wanted.update(self.discovery(task, sensor, safe))
            last = runner.last_value(device_id) or {}
            if last.get("data"):
                self.publish(f"{self.prefix}/{safe}/state", last["data"])
            diag = runner.last_diagnosis(device_id)
            if diag:
                self.publish(f"{self.prefix}/{safe}/diagnosis", {"ok": diag.get("ok"), "message": diag.get("message")})
        for topic, config in wanted.items():
            self.publish(topic, config, retain=True)
        for topic in self.load_published() - set(wanted):
            self.publish(topic, "", retain=True)        # Gerät entfernt: Eintrag in HA löschen
        self.save_published(set(wanted))

    def discovery(self, task, sensor, safe):
        from gpio_pins import board_name
        name = task.get("label") or sensor.get("name") or task.get("sensorId")
        device = {"identifiers": [f"pi-gpio-dashboard-{self.node}"], "name": socket.gethostname(),
                  "model": board_name(), "manufacturer": "Raspberry Pi", "sw_version": _version()}
        base = {"availability_topic": self.avail, "device": device, "state_topic": f"{self.prefix}/{safe}/state"}
        root = self.s["discoveryPrefix"].rstrip("/")
        topics = {}
        if sensor.get("input"):
            topics.update(self.input_discovery(task, sensor, safe, name, base, root))
        elif sensor.get("type") == "sensor":
            for field, info in (sensor.get("return") or {}).items():
                uid = f"pgd_{self.node}_{safe}_{field}"
                config = dict(base, name=f"{name} {info.get('label', field)}", unique_id=uid, object_id=uid,
                              value_template=f"{{{{ value_json.{field} }}}}", state_class="measurement")
                cls = CLASSES.get(info.get("unit"))
                if cls:
                    config.update(device_class=cls[0], unit_of_measurement=cls[1])
                elif info.get("unit"):
                    config["unit_of_measurement"] = info["unit"]
                topics[f"{root}/sensor/{self.node}/{safe}_{field}/config"] = config
        else:
            uid = f"pgd_{self.node}_{safe}"
            topics[f"{root}/switch/{self.node}/{safe}/config"] = dict(
                base, name=name, unique_id=uid, object_id=uid, command_topic=f"{self.prefix}/{safe}/set",
                payload_on="ON", payload_off="OFF", state_on="ON", state_off="OFF",
                value_template="{{ 'ON' if value_json.state == 'on' else 'OFF' }}")
        if sensor.get("diagnose"):
            uid = f"pgd_{self.node}_{safe}_diagnose"
            topics[f"{root}/sensor/{self.node}/{safe}_diagnose/config"] = dict(
                base, name=f"{name} Selbsttest", unique_id=uid, object_id=uid, entity_category="diagnostic",
                state_topic=f"{self.prefix}/{safe}/diagnosis", value_template="{{ value_json.message }}")
        return topics

    def input_discovery(self, task, sensor, safe, name, base, root):
        """Eingang: binary_sensor für den Zustand. Frühere Taster-Geräte behalten ihre unique_id."""
        import runner
        from devices import task_values
        mode = runner.effective_values(sensor, task_values(task)).get("mode")
        field = sensor.get("legacyField") or "state"
        uid = f"pgd_{self.node}_{safe}_{field}"
        topics = {f"{root}/binary_sensor/{self.node}/{safe}/config": dict(
            base, name=name, unique_id=uid, object_id=uid, payload_on="ON", payload_off="OFF",
            value_template="{{ 'ON' if value_json.state in ['pressed', 'closed'] else 'OFF' }}")}
        if mode == "taster":
            event_topic = f"{self.prefix}/{safe}/event"
            uid = f"pgd_{self.node}_{safe}_press"
            topics[f"{root}/event/{self.node}/{safe}_press/config"] = {
                "availability_topic": self.avail, "device": base["device"], "state_topic": event_topic,
                "name": f"{name} Tastendruck", "unique_id": uid, "object_id": uid, "event_types": ["press"]}
            topics[f"{root}/device_automation/{self.node}/{safe}_press/config"] = {
                "automation_type": "trigger", "topic": event_topic, "type": "button_short_press",
                "subtype": "button_1", "device": base["device"]}
        return topics

    def event(self, device_id, name):
        self.publish(f"{self.prefix}/{_safe(device_id)}/event", {"event_type": name}, retain=False)

    def load_published(self):
        try:
            with open(PUBLISHED_FILE, encoding="utf-8") as f:
                return set(json.load(f))
        except (OSError, ValueError, TypeError):
            return set()

    def save_published(self, topics):
        try:
            with open(PUBLISHED_FILE + ".tmp", "w", encoding="utf-8") as f:
                json.dump(sorted(topics), f)
            os.replace(PUBLISHED_FILE + ".tmp", PUBLISHED_FILE)
        except OSError as e:
            print(f"[MQTT] {e}", flush=True)

    # ------------------------------------------------ Empfangen
    def on_message(self, _client, _u, msg):
        threading.Thread(target=self.command, args=(msg.topic, msg.payload), daemon=True).start()

    def command(self, topic, payload):
        """<Präfix>/<Gerät>/set mit ON/OFF oder JSON {"state": "ON", "ms": 1000}. Nur eingerichtete Ausgänge."""
        from devices import find_task, run_task
        from runner import ApiError
        from sensors import get_sensor
        parts = topic[len(self.prefix) + 1:].split("/")
        if not topic.startswith(self.prefix + "/") or len(parts) != 2 or parts[1] != "set":
            return
        device_id = self.ids.get(parts[0])
        try:
            text = payload.decode("utf-8", "replace").strip()
            data = json.loads(text) if text.startswith("{") else {"state": text}
            state = str(data.get("state", "")).lower()
            if device_id is None or state not in ("on", "off"):
                return
            task = find_task(device_id)
            sensor = get_sensor(task.get("sensorId")) or {}
            if sensor.get("type") == "sensor":
                return
            controls = {"state": state}
            if data.get("ms") not in (None, ""):
                controls["ms"] = data["ms"]
            run_task(task, controls)
            self.wake.set()
        except ApiError as e:
            print(f"[MQTT] {topic}: {e.message}", flush=True)
        except Exception as e:
            print(f"[MQTT] {topic}: {e!r}", flush=True)


def restart():
    """Nach dem Speichern der Einstellungen und beim Start des Dienstes."""
    global _bridge
    import settings
    with _lock:
        if _bridge:
            _bridge.stop()
            _bridge = None
        s = settings.mqtt_settings()
        if not s.get("enabled") or not s.get("host"):
            _set_status("off")
            return
        _bridge = Bridge(s)
        _bridge.start()


def event(device_id, name):
    """Ereignis eines Eingangs (z. B. Tastendruck) sofort senden."""
    if _bridge:
        _bridge.event(device_id, name)


def sync_soon():
    """Nach Änderungen an Geräten oder nach dem Schalten: bald senden."""
    if _bridge:
        _bridge.wake.set()
