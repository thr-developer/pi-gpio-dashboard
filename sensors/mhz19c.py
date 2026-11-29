#!/usr/bin/env python3
# Copyright (C) 2026 thr-developer
# SPDX-License-Identifier: GPL-3.0-only
"""Liest einen MH-Z19C einmal: über eine UART (9600 8N1), einen USB-Seriell-Adapter oder den PWM-Ausgang.

Aufruf: mhz19c.py [--diagnose] <Anschluss> <RX-GPIO oder PWM-GPIO> <TX-GPIO> <Bereich> <USB-Gerät>
Früher: mhz19c.py <RX-GPIO> <TX-GPIO> (UART an Pin 8/10).
Mit --diagnose kommen alle Prüfschritte zurück ("checks"), auch wenn einer scheitert.
"""
import errno
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import serial_ports  # noqa: E402

COMMAND = bytes([0xFF, 0x01, 0x86, 0, 0, 0, 0, 0, 0x79])
UARTS = ("uart", "uart_7_29", "uart_24_21", "uart_32_33")
PWM_PERIOD_MS = 1004            # Datenblatt, ±5 %
PWM_TOLERANCE = 0.10
PWM_WINDOW_S = 3.3              # reicht für zwei volle Zyklen
CHIP_LABELS = ("pinctrl-rp1", "pinctrl-bcm2711", "pinctrl-bcm2835")


class Failed(Exception):
    pass


class Checks:
    def __init__(self):
        self.items = []

    def ok(self, message):
        self.items.append({"ok": True, "message": message})

    def fail(self, message):
        self.items.append({"ok": False, "message": message})
        raise Failed(message)


def catalog():
    try:
        from sensors import get_sensor
        return get_sensor("mhz19c") or {}
    except Exception:
        return {}


# ---------------------------------------------------------------- seriell (UART und USB)

def read_serial(path, checks):
    try:
        import serial
    except ImportError:
        checks.fail("pyserial fehlt: `venv/bin/pip install -r requirements.txt`")
    try:
        with serial.Serial(path, 9600, bytesize=8, parity="N", stopbits=1, timeout=1, write_timeout=1) as port:
            port.reset_input_buffer()
            port.write(COMMAND)
            port.flush()
            data = port.read(9)
    except Exception as e:
        number = getattr(e, "errno", None)
        if number == errno.ENOENT:
            checks.fail(f"{path} fehlt")
        if number in (errno.EACCES, errno.EPERM):
            checks.fail(f"Kein Zugriff auf {path}, Dienstbenutzer in die Gruppe dialout aufnehmen")
        if number == errno.EBUSY:
            checks.fail(f"{path} ist von einem anderen Programm belegt")
        checks.fail(f"{path}: {e}")
    if len(data) < 9:
        checks.fail("Keine Antwort vom Sensor: TX und RX vertauscht, 5 V oder GND fehlen?")
    if data[0] != 0xFF or data[1] != 0x86:
        checks.fail(f"Ungültige Antwort vom Sensor: {data[:2].hex()}")
    if (0xFF - (sum(data[1:8]) & 0xFF) + 1) & 0xFF != data[8]:
        checks.fail("Prüfsumme falsch: Störung auf der Leitung oder falsches Gerät")
    checks.ok("Antwort mit gültiger Prüfsumme")
    return (data[2] << 8) | data[3]


def uart_path(connection, checks):
    spec = serial_ports.uart_spec(catalog(), connection)
    if spec is None:
        checks.fail("Diese UART gibt es auf diesem Modell nicht")
    entry = spec.get("config")
    if entry and not serial_ports.config_has(entry):
        checks.fail(f"UART nicht eingeschaltet: {entry} fehlt in config.txt")
    if entry:
        checks.ok(f"{entry} steht in config.txt")
    path = serial_ports.find_tty(spec)
    if path is None:
        checks.fail("UART eingetragen, aber noch nicht aktiv: Pi neu starten")
    checks.ok(f"Schnittstelle {path} vorhanden")
    if serial_ports.console_on(path):
        checks.fail("Serielle Konsole belegt die UART (cmdline.txt): `sudo raspi-config nonint do_serial_cons 1`, dann neu starten")
    if not os.access(path, os.R_OK | os.W_OK):
        checks.fail(f"Kein Zugriff auf {path}, Dienstbenutzer in die Gruppe dialout aufnehmen")
    checks.ok("Keine serielle Konsole, Zugriff erlaubt")
    return path


def usb_path(name, checks):
    path = serial_ports.usb_path(name)
    if path is None:
        checks.fail("USB-Gerät ungültig, erwartet z. B. ttyUSB0 oder ein Name aus /dev/serial/by-id")
    if not os.path.exists(path):
        found = ", ".join(serial_ports.usb_devices()) or "keiner"
        checks.fail(f"USB-Adapter {name} nicht gefunden (angeschlossen: {found})")
    if not os.access(path, os.R_OK | os.W_OK):
        checks.fail(f"Kein Zugriff auf {path}, Dienstbenutzer in die Gruppe dialout aufnehmen")
    checks.ok(f"USB-Adapter {path} vorhanden")
    return path


# ---------------------------------------------------------------- PWM über libgpiod (v1 und v2)

def chip_path(gpiod):
    for path in sorted(p for p in os.listdir("/dev") if p.startswith("gpiochip")):
        path = "/dev/" + path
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
    return None


def edges(gpio, checks):
    """[(Zeit in ns, steigend?)] und der Pegel am Ende, gemessen über PWM_WINDOW_S."""
    try:
        import gpiod
    except ImportError:
        checks.fail("python3-libgpiod fehlt: `sudo apt install python3-libgpiod`, dann install.sh erneut")
    path = chip_path(gpiod)
    if path is None:
        checks.fail("GPIO-Baustein nicht gefunden (/dev/gpiochip*)")
    found = []
    end = time.monotonic() + PWM_WINDOW_S
    try:
        if hasattr(gpiod, "request_lines"):         # libgpiod 2
            from datetime import timedelta
            from gpiod.line import Direction, Edge, Value
            settings = gpiod.LineSettings(direction=Direction.INPUT, edge_detection=Edge.BOTH)
            with gpiod.request_lines(path, consumer="pi-gpio-dashboard", config={gpio: settings}) as request:
                while len([e for e in found if e[1]]) < 3 and time.monotonic() < end:
                    if request.wait_edge_events(timedelta(seconds=max(0.0, end - time.monotonic()))):
                        for event in request.read_edge_events():
                            found.append((event.timestamp_ns, event.event_type == event.Type.RISING_EDGE))
                level = request.get_value(gpio) == Value.ACTIVE
        else:                                       # libgpiod 1
            chip = gpiod.Chip(path)
            line = chip.get_line(gpio)
            line.request(consumer="pi-gpio-dashboard", type=gpiod.LINE_REQ_EV_BOTH_EDGES)
            try:
                while len([e for e in found if e[1]]) < 3 and time.monotonic() < end:
                    left = max(0.0, end - time.monotonic())
                    if line.event_wait(sec=int(left), nsec=int((left % 1) * 1e9)):
                        event = line.event_read()
                        found.append((event.sec * 10**9 + event.nsec, event.type == gpiod.LineEvent.RISING_EDGE))
                level = bool(line.get_value())
            finally:
                line.release()
                chip.close()
    except OSError as e:
        if e.errno == errno.EBUSY:
            checks.fail(f"GPIO{gpio} ist belegt (Overlay in config.txt oder anderes Programm)")
        if e.errno in (errno.EACCES, errno.EPERM):
            checks.fail(f"Kein Zugriff auf {path}, Dienstbenutzer in die Gruppe gpio aufnehmen")
        checks.fail(f"GPIO{gpio}: {e}")
    checks.ok(f"GPIO{gpio} als Eingang geöffnet ({path})")
    return found, level


def read_pwm(gpio, span, checks):
    found, level = edges(gpio, checks)
    if not found:
        checks.fail(f"Keine Flanken an GPIO{gpio} (Pegel dauerhaft {'HIGH' if level else 'LOW'}): PWM-Ausgang des Sensors, 5 V und GND prüfen")
    # Volle Zyklen: steigend -> fallend -> steigend
    values = []
    for i in range(len(found) - 2):
        (t0, r0), (t1, r1), (t2, r2) = found[i:i + 3]
        if r0 and not r1 and r2:
            high, low = (t1 - t0) / 1e6, (t2 - t1) / 1e6
            period = high + low
            if abs(period - PWM_PERIOD_MS) > PWM_PERIOD_MS * PWM_TOLERANCE:
                checks.fail(f"PWM-Periode {round(period)} ms passt nicht zum MH-Z19C ({PWM_PERIOD_MS} ms)")
            values.append(span * (high - 2) / (period - 4))
    if not values:
        checks.fail(f"PWM-Signal an GPIO{gpio} unvollständig ({len(found)} Flanken), Verkabelung prüfen")
    checks.ok(f"PWM-Signal mit {len(values)} vollen Zyklen")
    return round(sum(values) / len(values))


# ---------------------------------------------------------------- Ablauf

def measure(args, checks):
    if len(args) <= 2:                 # früherer Aufruf: nur RX und TX
        args = ["uart"] + args
    connection, rx, _tx, span, device = (args + [""] * 5)[:5]
    connection = connection or "uart"
    checks.ok(f"Modell: {serial_ports.board_family()}")
    if connection in UARTS:
        co2 = read_serial(uart_path(connection, checks), checks)
        limit = 10000
    elif connection == "usb":
        co2 = read_serial(usb_path(device, checks), checks)
        limit = 10000
    elif connection == "pwm":
        if not rx.isdigit():
            checks.fail("PWM-Pin fehlt")
        limit = int(span) if span in ("2000", "5000") else 5000
        co2 = read_pwm(int(rx), limit, checks)
    else:
        checks.fail(f"Unbekannter Anschluss: {connection}")
    if not 0 <= co2 <= limit:
        checks.fail(f"Messwert {co2} ppm außerhalb des Bereichs 0 bis {limit} ppm")
    checks.ok(f"Messwert {co2} ppm plausibel")
    return co2


def main(argv):
    diagnose = argv[:1] == ["--diagnose"]
    checks = Checks()
    try:
        co2 = measure(argv[1:] if diagnose else argv, checks)
    except Failed as e:
        result = {"error": str(e)}
    except Exception as e:
        checks.items.append({"ok": False, "message": str(e) or repr(e)})
        result = {"error": str(e) or repr(e)}
    else:
        result = {"co2": co2}
    if diagnose:
        result["checks"] = checks.items
    return result


if __name__ == "__main__":
    print(json.dumps(main(sys.argv[1:])))
