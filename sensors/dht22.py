#!/usr/bin/env python3
# Copyright (C) 2026 thr-developer
# SPDX-License-Identifier: GPL-3.0-only
"""Liest einen DHT22 über den Kernel-Treiber dht11: dht22.py <GPIO>

Die App trägt dtoverlay=dht11,gpiopin=<GPIO> in config.txt ein, aktiv wird es nach einem Neustart.
"""
import errno
import glob
import json
import os
import sys

SYS = os.environ.get("GPIO_APP_IIO", "/sys/bus/iio/devices")


def gpio_of(device):
    """GPIO aus dem Device Tree: gpios = <Controller Pin Flags>, je 4 Byte."""
    for path in (os.path.join(device, "of_node", "gpios"),
                 os.path.join(os.path.dirname(os.path.realpath(device)), "of_node", "gpios")):
        try:
            with open(path, "rb") as f:
                data = f.read(12)
        except OSError:
            continue
        if len(data) == 12:
            return int.from_bytes(data[4:8], "big")
    return None


def find(gpio):
    for device in sorted(glob.glob(os.path.join(SYS, "iio:device*"))):
        if os.path.exists(os.path.join(device, "in_humidityrelative_input")) and gpio_of(device) == gpio:
            return device
    raise RuntimeError(f"Kein DHT22 an GPIO{gpio} aktiv, Neustart nötig oder Treiber fehlt")


def value(device, name):
    with open(os.path.join(device, name)) as f:
        return int(f.read()) / 1000.0


def read(gpio):
    device = find(gpio)
    # Wiederholt wird nur über "retries" in sensors.json.
    try:
        return value(device, "in_temp_input"), value(device, "in_humidityrelative_input")
    except OSError as e:
        if e.errno in (errno.EIO, errno.ETIMEDOUT):
            raise RuntimeError("DHT22 antwortet nicht, Verkabelung prüfen")
        raise


try:
    temperature, humidity = read(int(sys.argv[1]))
    print(json.dumps({"temperature": round(temperature, 1), "humidity": round(humidity, 1)}))
except Exception as e:
    print(json.dumps({"error": str(e)}))
