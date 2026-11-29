# Copyright (C) 2026 thr-developer
# SPDX-License-Identifier: GPL-3.0-only
from sensors import get_sensor

def evaluate_warning(sensor_id, output):
    sensor = get_sensor(sensor_id)
    if not sensor or "thresholds" not in sensor:
        return None

    status = "ok"
    thresholds = sensor["thresholds"]

    for field, rules in thresholds.items():
        value = output.get(field)
        if value is None:
            continue

        if "critical" in rules:
            crit = rules["critical"]
            if isinstance(crit, (int, float)):
                if value > crit:
                    status = "critical"
            elif isinstance(crit, dict):
                if "max" in crit and value > crit["max"]:
                    status = "critical"
                if "min" in crit and value < crit["min"]:
                    status = "critical"

        if "warning" in rules and status != "critical":
            warn = rules["warning"]
            if isinstance(warn, (int, float)):
                if value > warn:
                    status = "warning"
            elif isinstance(warn, dict):
                if "max" in warn and value > warn["max"]:
                    status = "warning"
                if "min" in warn and value < warn["min"]:
                    status = "warning"

    return status