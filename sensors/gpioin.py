#!/usr/bin/env python3
# Copyright (C) 2026 thr-developer
# SPDX-License-Identifier: GPL-3.0-only
"""Zustand eines Eingangs (GPIO In): gpioin.py <GPIO> <Modus> <Pull> <Invertiert> <Entprellzeit>

Den Pin überwacht gpio_inputs.py in der App (Flanken, Entprellen, Zählen). Dieses Skript liefert
nur den letzten Zustand und fasst den Pin nicht an. Die App ruft run() direkt auf ("inprocess").
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import gpio_inputs  # noqa: E402


def run(args, quick=False):
    if not args:
        raise ValueError("Aufruf: gpioin.py <GPIO> <Modus> <Pull> <Invertiert> <Entprellzeit>")
    state = gpio_inputs.state_of_gpio(int(args[0]))
    if state is None:
        raise RuntimeError("Eingang wird noch eingerichtet, gleich erneut versuchen")
    return state


if __name__ == "__main__":
    print(json.dumps({"error": "Nur in der App nutzbar, der Eingang wird dort überwacht"}))
