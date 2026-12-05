# Copyright (C) 2026 thr-developer
# SPDX-License-Identifier: GPL-3.0-only
"""Die Tests selbst: kein Zugriff auf echte Systemdateien, keine echten Programme."""
import os
import subprocess

import pytest

import auth
import db
import overlays
import serial_ports


def test_paths_point_to_temporary_files(isolated):
    for path in (db.DB_FILE, auth.AUTH_FILE, auth.SETUP_FILE, overlays.CONFIG, serial_ports.CONFIG,
                 serial_ports.DEVICE_TREE):
        assert str(path).startswith(str(isolated)), path


def test_reading_config_txt_is_blocked(no_system_access):
    with pytest.raises(PermissionError):
        open("/boot/firmware/config.txt", encoding="utf-8")
    assert no_system_access["violations"] == ["open /boot/firmware/config.txt"]
    no_system_access["violations"].clear()      # gewollt ausgelöst, der Test soll nicht scheitern


def test_listing_gpio_chips_is_blocked(no_system_access):
    with pytest.raises(PermissionError):
        os.listdir("/dev")
    no_system_access["violations"].clear()


def test_subprocess_is_replaced(system):
    result = subprocess.run(["pinctrl", "set", "17", "op", "dh"], capture_output=True, text=True)
    assert result.returncode == 0
    assert system.commands("pinctrl") == [["pinctrl", "set", "17", "op", "dh"]]
    assert subprocess.run(["pinctrl", "lev", "17"]).stdout.strip() == "1"


def test_real_programs_are_blocked(no_system_access):
    with pytest.raises(RuntimeError):
        subprocess.Popen(["true"])
    assert no_system_access["violations"]
    no_system_access["violations"].clear()
