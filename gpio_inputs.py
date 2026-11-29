# Copyright (C) 2026 thr-developer
# SPDX-License-Identifier: GPL-3.0-only
"""Überwacht die Eingänge (Gerätetyp mit "input": true in sensors.json, z. B. GPIO In).

Je Eingang ein Thread: Flanken über libgpiod (v1 und v2) mit Pull-Widerstand, danach Entprellen
(nach einer Flanke die Entprellzeit abwarten, dann den Pegel lesen). Ohne libgpiod wird der Pegel
alle POLL_S Sekunden mit pinctrl gelesen. Kurze Tastendrücke gehen dann eventuell verloren.

- Modus "taster": Zustand gedrückt/losgelassen, zählt Tastendrücke, meldet jeden als Ereignis (MQTT).
- Modus "schalter": Zustand geschlossen/offen.
- Optional ein Ausgang: Taster schaltet ihn um, Schalter schaltet ihn mit (geschlossen = an).
Der Eingang wird nur gelesen. Der Pin wird nie als Ausgang gesetzt.
"""
import os
import shutil
import subprocess
import threading
import time

SYNC_S = 3                  # Sekunden: so oft wird die Geräteliste abgeglichen
WAIT_S = 1.0                # längstes Warten auf eine Flanke, danach wird der Pegel trotzdem gelesen
POLL_S = 0.1                # ohne libgpiod
CHIP_LABELS = ("pinctrl-rp1", "pinctrl-bcm2711", "pinctrl-bcm2835")
CONSUMER = "pi-gpio-dashboard"

_guard = threading.Lock()
_inputs = {}                # Geräte-ID -> _Input
_wake = threading.Event()
_started = False


# ---------------------------------------------------------------- Pegel lesen

def _chip_path(gpiod):
    for name in sorted(p for p in os.listdir("/dev") if p.startswith("gpiochip")):
        path = "/dev/" + name
        try:
            if hasattr(gpiod, "request_lines"):
                with gpiod.Chip(path) as chip:
                    label = chip.get_info().label
            else:
                chip = gpiod.Chip(path)
                label = chip.label()
                chip.close()
        except OSError:
            continue
        if label in CHIP_LABELS:
            return path
    raise RuntimeError("GPIO-Baustein nicht gefunden (/dev/gpiochip*)")


class _Gpiod2:
    def __init__(self, gpiod, gpio, pull):
        from gpiod.line import Bias, Direction, Edge, Value
        self.gpio, self.active = gpio, Value.ACTIVE
        bias = {"up": Bias.PULL_UP, "down": Bias.PULL_DOWN, "off": Bias.DISABLED}[pull]
        settings = gpiod.LineSettings(direction=Direction.INPUT, edge_detection=Edge.BOTH, bias=bias)
        self.request = gpiod.request_lines(_chip_path(gpiod), consumer=CONSUMER, config={gpio: settings})

    def wait(self, seconds):
        from datetime import timedelta
        if self.request.wait_edge_events(timedelta(seconds=seconds)):
            self.request.read_edge_events()
            return True
        return False

    def value(self):
        return int(self.request.get_value(self.gpio) == self.active)

    def close(self):
        self.request.release()


class _Gpiod1:
    def __init__(self, gpiod, gpio, pull):
        flag = {"up": "LINE_REQ_FLAG_BIAS_PULL_UP", "down": "LINE_REQ_FLAG_BIAS_PULL_DOWN",
                "off": "LINE_REQ_FLAG_BIAS_DISABLE"}[pull]
        self.chip = gpiod.Chip(_chip_path(gpiod))
        self.line = self.chip.get_line(gpio)
        try:
            self.line.request(consumer=CONSUMER, type=gpiod.LINE_REQ_EV_BOTH_EDGES, flags=getattr(gpiod, flag, 0))
        except Exception:
            self.chip.close()
            raise

    def wait(self, seconds):
        if self.line.event_wait(sec=int(seconds), nsec=int((seconds % 1) * 1e9)):
            self.line.event_read_multiple()
            return True
        return False

    def value(self):
        return int(self.line.get_value())

    def close(self):
        self.line.release()
        self.chip.close()


class _Pinctrl:
    """Ersatz ohne libgpiod: Pull einstellen, dann regelmäßig lesen."""
    def __init__(self, gpio, pull):
        self.gpio = gpio
        self.cmd = os.environ.get("GPIO_APP_PINCTRL") or shutil.which("pinctrl") or "/usr/bin/pinctrl"
        self._run("set", gpio, "ip", {"up": "pu", "down": "pd", "off": "pn"}[pull])

    def _run(self, *args):
        result = subprocess.run([self.cmd, *map(str, args)], capture_output=True, text=True, timeout=5)
        if result.returncode != 0:
            raise RuntimeError(f"pinctrl: {(result.stderr or result.stdout).strip() or 'Fehler'}")
        return result.stdout.strip()

    def wait(self, seconds):
        time.sleep(min(seconds, POLL_S))
        return True

    def value(self):
        return int(self._run("lev", self.gpio) == "1")

    def close(self):
        pass


def _open(gpio, pull):
    try:
        import gpiod
    except ImportError:
        print(f"[Eingang] GPIO{gpio}: python3-libgpiod fehlt, lese mit pinctrl alle {POLL_S} s", flush=True)
        return _Pinctrl(gpio, pull)
    return _Gpiod2(gpiod, gpio, pull) if hasattr(gpiod, "request_lines") else _Gpiod1(gpiod, gpio, pull)


# ---------------------------------------------------------------- ein Eingang

class _Input:
    def __init__(self, device_id, gpio, pull, invert, debounce_ms, mode, target):
        self.device_id, self.gpio, self.pull = device_id, gpio, pull
        self.invert, self.debounce_ms, self.mode, self.target = invert, debounce_ms, mode, target
        self.signature = (gpio, pull, invert, debounce_ms, mode, target)
        self.stop = threading.Event()
        self.level = None
        self.active = None
        self.presses = 0
        self.last_press = None
        self.error = None

    def state(self):
        if self.active is None:
            return None
        if self.mode == "taster":
            out = {"state": "pressed" if self.active else "released", "presses": self.presses}
            if self.last_press:
                out["last_press"] = self.last_press
        else:
            out = {"state": "closed" if self.active else "open"}
        out["level"] = self.level
        return out

    def start(self):
        threading.Thread(target=self._loop, name=f"input-{self.gpio}", daemon=True).start()

    def _loop(self):
        import runner
        while not self.stop.is_set():
            try:
                reader = _open(self.gpio, self.pull)
            except Exception as e:
                self._fail(runner, e)
                self.stop.wait(3)       # z. B. noch belegt vom vorigen Thread
                continue
            try:
                self._watch(reader, runner)
            except Exception as e:
                self._fail(runner, e)
                self.stop.wait(5)
            finally:
                try:
                    reader.close()
                except Exception:
                    pass

    def _fail(self, runner, e):
        message = f"GPIO{self.gpio}: {e}"
        if message != self.error:
            print(f"[Eingang] {self.device_id}: {message}", flush=True)
        self.error = message
        runner.remember(self.device_id, error=message)

    def _watch(self, reader, runner):
        stable = reader.value()
        self._apply(stable, runner, first=True)
        while not self.stop.is_set():
            edged = reader.wait(WAIT_S)
            if self.stop.is_set():
                return
            if edged and self.debounce_ms:
                time.sleep(self.debounce_ms / 1000)
                while reader.wait(0):       # Prellen verwerfen
                    pass
            level = reader.value()
            if level != stable:
                stable = level
                self._apply(level, runner)

    def _apply(self, level, runner, first=False):
        active = bool(level) != bool(self.invert)
        was = self.active
        self.level, self.active, self.error = level, active, None
        pressed = not first and self.mode == "taster" and active and was is False
        if pressed:
            self.presses += 1
            self.last_press = int(time.time() * 1000)
        runner.remember(self.device_id, data=self.state())
        _notify(self.device_id, "press" if pressed else None)
        if self.target and not first and active != was:
            if self.mode == "taster" and pressed:
                _switch(self.target, None)
            elif self.mode == "schalter":
                _switch(self.target, "on" if active else "off")


def _notify(device_id, event):
    try:
        import mqtt_bridge
        if event:
            mqtt_bridge.event(device_id, event)
        mqtt_bridge.sync_soon()
    except Exception as e:      # MQTT darf den Eingang nie aufhalten
        print(f"[Eingang] MQTT: {e!r}", flush=True)


def _switch(target, state):
    """Schaltet den gewählten Ausgang über dieselbe Logik wie das Dashboard. None: umschalten."""
    def work():
        import runner
        from devices import find_task, run_task
        try:
            task = find_task(target)
            wanted = state
            if wanted is None:
                last = (runner.last_value(target) or {}).get("data") or {}
                wanted = "off" if last.get("state") == "on" else "on"
            run_task(task, {"state": wanted})
        except runner.ApiError as e:
            print(f"[Eingang] Ausgang {target}: {e.message}", flush=True)
        except Exception as e:
            print(f"[Eingang] Ausgang {target}: {e!r}", flush=True)
    threading.Thread(target=work, daemon=True).start()


# ---------------------------------------------------------------- Abgleich mit der Geräteliste

def _wanted():
    import runner
    from config_manager import load_config
    from devices import task_id, task_values, tasks_of
    from gpio_pins import PIN_TO_GPIO
    from sensors import get_sensor
    found = {}
    for task in tasks_of(load_config()):
        sensor = get_sensor(task.get("sensorId"))
        if not sensor or not sensor.get("input"):
            continue
        try:
            values = runner.effective_values(sensor, task_values(task))
            known = runner.attributes(sensor)
            get = lambda name: runner.check_value(name, known[name], values.get(name), values)  # noqa: E731
            found[task_id(task)] = (PIN_TO_GPIO[get("pin")], get("pull"), get("invert") == "1",
                                    int(get("debounce") or 0), get("mode"),
                                    values.get("target") or None)
        except Exception as e:
            print(f"[Eingang] {task_id(task)}: {getattr(e, 'message', e)}", flush=True)
    return found


def sync():
    wanted = _wanted()
    with _guard:
        for device_id in list(_inputs):
            if device_id not in wanted or _inputs[device_id].signature != wanted[device_id]:
                _inputs.pop(device_id).stop.set()
        for device_id, params in wanted.items():
            if device_id not in _inputs:
                item = _Input(device_id, *params)
                _inputs[device_id] = item
                item.start()


def _loop():
    while True:
        try:
            sync()
        except Exception as e:
            print(f"[Eingang] {e!r}", flush=True)
        _wake.wait(SYNC_S)
        _wake.clear()


def start():
    global _started
    with _guard:
        if _started:
            return
        _started = True
    threading.Thread(target=_loop, name="inputs", daemon=True).start()


def sync_soon():
    _wake.set()


def state_of_gpio(gpio):
    """Letzter Zustand des überwachten Eingangs an diesem GPIO, sonst None."""
    with _guard:
        for item in _inputs.values():
            if item.gpio == gpio:
                if item.error:
                    raise RuntimeError(item.error)
                return item.state()
    return None
