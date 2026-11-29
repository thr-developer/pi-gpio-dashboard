# Copyright (C) 2026 thr-developer
# SPDX-License-Identifier: GPL-3.0-only
"""Physische Pinnummern der Stiftleiste (1 bis 40) und ihre BCM-GPIO-Nummern."""

import glob
import os

DEVICE_TREE = os.environ.get("GPIO_APP_DT", "/proc/device-tree")

PIN_TO_GPIO = {
    3: 2, 5: 3, 7: 4, 8: 14, 10: 15, 11: 17, 12: 18, 13: 27, 15: 22, 16: 23,
    18: 24, 19: 10, 21: 9, 22: 25, 23: 11, 24: 8, 26: 7, 27: 0, 28: 1, 29: 5,
    31: 6, 32: 12, 33: 13, 35: 19, 36: 16, 37: 26, 38: 20, 40: 21
}
RESERVED_PINS = {27, 28}    # ID-EEPROM, nicht für eigene Geräte

USABLE_PINS = [p for p in sorted(PIN_TO_GPIO) if p not in RESERVED_PINS]

# Feste Funktion der übrigen Pins und Zweitfunktion der GPIOs, für den Pinplan im Dashboard.
_POWER = {1: ("3v3", "3,3 V"), 17: ("3v3", "3,3 V"), 2: ("5v", "5 V"), 4: ("5v", "5 V")}
_GROUND = (6, 9, 14, 20, 25, 30, 34, 39)
_SPECIAL = {
    3: ("i2c", "SDA"), 5: ("i2c", "SCL"), 8: ("uart", "TXD"), 10: ("uart", "RXD"),
    19: ("spi", "MOSI"), 21: ("spi", "MISO"), 23: ("spi", "SCLK"),
    24: ("spi", "CE0"), 26: ("spi", "CE1"), 27: ("id", "ID_SD"), 28: ("id", "ID_SC"),
}


def overlay_pins(name):
    """Physische Pins, die ein Device-Tree-Overlay belegt, z. B. dht11 oder onewire."""
    pins = set()
    for path in glob.glob(os.path.join(DEVICE_TREE, f"{name}@*", "gpios")):
        try:
            with open(path, "rb") as f:
                data = f.read(12)
        except OSError:
            continue
        gpio = int.from_bytes(data[4:8], "big") if len(data) == 12 else None
        pins.update(p for p, g in PIN_TO_GPIO.items() if g == gpio)
    return sorted(pins & set(USABLE_PINS))


def pins_by(attr):
    """("Feld", {Wert: [Pins]}) bei Pins, die von einem anderen Feld abhängen ("pinsBy"), sonst None."""
    rule = attr.get("pinsBy")
    if isinstance(rule, dict) and len(rule) == 1:
        name, table = next(iter(rule.items()))
        if isinstance(table, dict):
            return name, table
    return None


def allowed_pins(attr, values=None):
    """Zulässige Pins eines Pin-Feldes oder None, wenn alle nutzbaren erlaubt sind.

    Mit "pinsBy" hängen sie vom Wert eines anderen Feldes ab, ohne values gilt die Vereinigung.
    """
    rule = pins_by(attr)
    if rule:
        name, table = rule
        if values is not None and name in values:
            allowed = table.get(str(values[name]), [])
        else:
            allowed = sorted({p for pins in table.values() for p in pins})
    else:
        allowed = attr.get("pins")
    return None if allowed is None else [p for p in allowed if p not in overlay_pins("onewire")]


_KIND_INFO = {
    "3v3": ["Versorgung 3,3 V für Sensoren. Nur gering belastbar, nicht für Motoren oder Relais."],
    "5v": ["Versorgung 5 V direkt vom Netzteil. Nie an einen GPIO-Pin anschließen, die vertragen nur 3,3 V."],
    "gnd": ["Masse (GND). Alle Geräte brauchen eine gemeinsame Masse mit dem Pi."],
    "i2c": ["I²C-Bus. Hat fest eingebaute Pull-up-Widerstände, der Pin ist beim Start HIGH.",
            "Für Ausgänge ungeeignet, wenn sie beim Start sicher aus sein müssen."],
    "uart": ["Serielle Schnittstelle, z. B. für den MH-Z19C. Pi 4 und Pi 5 haben weitere UARTs, der MH-Z19C geht auch per PWM an jedem GPIO."],
    "spi": ["SPI-Bus. Als gewöhnlicher GPIO nutzbar, solange SPI ausgeschaltet ist."],
    "id": ["Reserviert für den Speicher von Aufsteckplatinen (ID-EEPROM). Nicht benutzen."],
}
_NAME_INFO = {
    "TXD": "UART TX – sendet", "RXD": "UART RX – empfängt", "SDA": "I²C Daten", "SCL": "I²C Takt",
    "MOSI": "SPI Daten zum Gerät", "MISO": "SPI Daten vom Gerät", "SCLK": "SPI Takt",
    "CE0": "SPI Auswahl 0", "CE1": "SPI Auswahl 1", "ID_SD": "ID-EEPROM Daten", "ID_SC": "ID-EEPROM Takt",
}
_PWM_GPIOS = {12, 13, 18, 19}


def pin_info(kind, name, gpio):
    """(Funktion, Erklärungen) für das Fenster am Pin im Pinplan."""
    function = _NAME_INFO.get(name) or {"3v3": "Versorgung 3,3 V", "5v": "Versorgung 5 V", "gnd": "Masse"}.get(kind, "Gewöhnlicher GPIO")
    notes = list(_KIND_INFO.get(kind, []))
    if gpio is not None and kind not in ("id", "i2c"):
        notes.append("Beim Start HIGH (interner Pull-up)." if gpio <= 8 else "Beim Start LOW (interner Pull-down).")
    if gpio in _PWM_GPIOS:
        notes.append("Kann Hardware-PWM.")
    return function, notes


def header_layout():
    """Alle 40 Pins mit Art, Name und GPIO-Nummer (BCM)."""
    layout = []
    for pin in range(1, 41):
        if pin in _POWER:
            kind, name = _POWER[pin]
        elif pin in _GROUND:
            kind, name = "gnd", "GND"
        else:
            kind, name = _SPECIAL.get(pin, ("gpio", ""))
        function, notes = pin_info(kind, name, PIN_TO_GPIO.get(pin))
        layout.append({"pin": pin, "kind": kind, "name": name, "gpio": PIN_TO_GPIO.get(pin),
                       "function": function, "notes": notes,
                       "usable": pin in USABLE_PINS})
    return layout


def board_name():
    try:
        with open("/proc/device-tree/model", encoding="ascii") as f:
            return f.read().strip("\x00 \n").split(" Rev ")[0]
    except (OSError, UnicodeDecodeError):
        return "Raspberry Pi"
