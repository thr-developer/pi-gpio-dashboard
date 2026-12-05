# Copyright (C) 2026 thr-developer
# SPDX-License-Identifier: GPL-3.0-only
"""db.py: Messwerte speichern, laden und automatisch verdichten. SQLite nur in tmp_path."""
import json
import time
from datetime import datetime, timezone

import pytest

import db
import poller

MINUTE = 60_000
BUCKET = 10 * MINUTE
DAY = 86_400_000


def rows(database):
    conn = database._connection()
    return [dict(r) for r in conn.execute(
        "SELECT timestamp, sensor_hash, data, condensed FROM history_ms ORDER BY sensor_hash, timestamp")]


def sensor(database, sensor_id="dht22", pin=7):
    sensor_hash = database.make_sensor_hash(sensor_id, pin)
    database.register_sensor(sensor_hash, sensor_id, pin, None)
    return sensor_hash


# ---------------------------------------------------------------- Datei und Tabellen

def test_database_lives_in_tmp_path(database, isolated):
    assert db.DB_FILE.startswith(str(isolated))
    assert (isolated / "state" / "messwerte.db").exists()


def test_tables_and_settings(database):
    conn = database._connection()
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"sensors", "history_ms"} <= tables
    assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    assert conn.execute("PRAGMA auto_vacuum").fetchone()[0] == 2        # INCREMENTAL
    assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1


def test_init_twice_keeps_data(database):
    h = sensor(database)
    database.save_history_entry(h, 1_000, {"temperature": 20})
    database.init_db()
    assert len(rows(database)) == 1


# ---------------------------------------------------------------- Speichern und Laden

def test_sensor_hash_depends_on_type_and_pins():
    assert db.make_sensor_hash("dht22", 7) == db.make_sensor_hash("dht22", 7)
    assert db.make_sensor_hash("dht22", 7) != db.make_sensor_hash("dht22", 11)
    assert db.make_sensor_hash("mhz19c", 10, 8) != db.make_sensor_hash("mhz19c", 10)
    assert db.make_sensor_hash("dht22", 7) != db.make_sensor_hash("gpioin", 7)


def test_register_sensor_updates_instead_of_duplicating(database):
    h = sensor(database)
    database.register_sensor(h, "dht22", 7, None)
    assert database._connection().execute("SELECT COUNT(*) FROM sensors").fetchone()[0] == 1


def test_save_and_load(database):
    h = sensor(database)
    database.save_history_entry(h, 2_000, {"temperature": 21.5, "humidity": 40})
    database.save_history_entry(h, 1_000, {"temperature": 21.0, "humidity": 41})
    history = database.load_history(sensor_id="dht22")
    assert history == [{"timestamp": 1_000, "values": {"temperature": 21.0, "humidity": 41}},
                       {"timestamp": 2_000, "values": {"temperature": 21.5, "humidity": 40}}]


def test_timestamp_is_stored_as_whole_milliseconds(database):
    h = sensor(database)
    database.save_history_entry(h, 1_234.9, {"co2": 600})
    assert rows(database)[0]["timestamp"] == 1_234


def test_load_filters_by_type_and_time(database):
    dht = sensor(database)
    co2 = sensor(database, "mhz19c", 10)
    database.save_history_entry(dht, 1_000, {"temperature": 20})
    database.save_history_entry(co2, 2_000, {"co2": 500})
    database.save_history_entry(dht, 3_000, {"temperature": 21})
    assert [e["timestamp"] for e in database.load_history(sensor_id="mhz19c")] == [2_000]
    assert [e["timestamp"] for e in database.load_history(since=2_000)] == [2_000, 3_000]
    assert [e["timestamp"] for e in database.load_history(since="2500")] == [3_000]
    assert [e["timestamp"] for e in database.load_history(sensor_id="dht22", since=2_000)] == [3_000]


def test_since_as_iso_text(database):
    h = sensor(database)
    moment = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
    ms = int(moment.timestamp() * 1000)
    database.save_history_entry(h, ms - 1, {"temperature": 1})
    database.save_history_entry(h, ms, {"temperature": 2})
    assert [e["values"]["temperature"] for e in database.load_history(since="2026-01-01T12:00:00+00:00")] == [2]


@pytest.mark.parametrize("since", ["gestern", "2026-13-01", "1.5.2026"])
def test_invalid_since_is_rejected(database, since):
    with pytest.raises(ValueError, match="`since`"):
        database.load_history(since=since)


def test_too_many_values_must_be_narrowed(database, monkeypatch):
    monkeypatch.setattr(db, "MAX_HISTORY_ROWS", 5)
    h = sensor(database)
    for i in range(6):
        database.save_history_entry(h, i, {"temperature": i})
    with pytest.raises(ValueError, match="Mehr als 5 Werte"):
        database.load_history()
    assert len(database.load_history(since=1)) == 5


def test_old_load_endpoint(client, database):
    h = sensor(database)
    database.save_history_entry(h, 1_000, {"temperature": 20})
    assert client.get("/history/load?sensor_id=dht22").get_json() == {
        "history": [{"timestamp": 1_000, "values": {"temperature": 20}}]}
    assert client.get("/history/load?since=gestern").status_code == 400


def test_history_of_one_device_is_thinned_out(database):
    h = sensor(database)
    for i in range(1, 101):
        database.save_history_entry(h, i * MINUTE, {"temperature": i})
    points = database.load_history_by_hash(h, 0, 30)
    assert 25 <= len(points) <= 30
    assert [ts for ts, _ in points] == sorted(ts for ts, _ in points)
    assert len(database.load_history_by_hash(h, 0, 300)) == 100
    assert len(database.load_history_by_hash(h, 51 * MINUTE, 300)) == 50


def test_delete_older_than(database):
    h = sensor(database)
    for ts in (1_000, 2_000, 3_000):
        database.save_history_entry(h, ts, {"temperature": 20})
    assert database.delete_history_older_than(2_500) == 2
    assert [r["timestamp"] for r in rows(database)] == [3_000]


def test_tidy_runs(database):
    database.tidy()


# ---------------------------------------------------------------- Verdichten

def test_mean_of_numbers_and_last_value_otherwise():
    entries = [{"temperature": 20, "state": "on", "flag": True, "mixed": 1},
               {"temperature": 21, "state": "off", "flag": False, "mixed": "x"},
               {"temperature": 22.333}]
    assert db._mean(entries) == {"temperature": 21.11, "state": "off", "flag": False, "mixed": "x"}


def test_condense_to_one_mean_per_bucket(database):
    h = sensor(database)
    start = 100 * BUCKET
    for minute in range(20):                      # zwei volle Zeitfenster zu je 10 Werten
        database.save_history_entry(h, start + minute * MINUTE, {"temperature": 20 + minute % 10, "humidity": 50})
    before, after = database.condense_history(start + 30 * MINUTE, BUCKET, 5)
    assert (before, after) == (20, 2)
    result = rows(database)
    assert [r["timestamp"] for r in result] == [start + BUCKET // 2, start + BUCKET + BUCKET // 2]
    assert all(r["condensed"] == 1 for r in result)
    assert [json.loads(r["data"]) for r in result] == [{"temperature": 24.5, "humidity": 50}] * 2


def test_recent_values_stay_untouched(database):
    h = sensor(database)
    start = 100 * BUCKET
    for minute in range(30):
        database.save_history_entry(h, start + minute * MINUTE, {"temperature": minute})
    # Grenze mitten im zweiten Fenster: es wird auf den Fensteranfang abgerundet
    before, after = database.condense_history(start + 15 * MINUTE, BUCKET, 5)
    assert (before, after) == (10, 1)
    result = rows(database)
    assert len(result) == 21
    assert sum(r["condensed"] for r in result) == 1
    assert [r["timestamp"] for r in result if not r["condensed"]] == [start + m * MINUTE for m in range(10, 30)]


def test_sensors_are_condensed_separately(database):
    a, b = sensor(database, "dht22", 7), sensor(database, "dht22", 11)
    for minute in range(10):
        database.save_history_entry(a, minute * MINUTE, {"temperature": 10})
        database.save_history_entry(b, minute * MINUTE, {"temperature": 30})
    assert database.condense_history(BUCKET, BUCKET, 5) == (20, 2)
    by_sensor = {r["sensor_hash"]: json.loads(r["data"]) for r in rows(database)}
    assert by_sensor == {a: {"temperature": 10}, b: {"temperature": 30}}


def test_condensing_twice_changes_nothing(database):
    h = sensor(database)
    for minute in range(10):
        database.save_history_entry(h, minute * MINUTE, {"temperature": minute})
    database.condense_history(BUCKET, BUCKET, 5)
    first = rows(database)
    assert database.condense_history(BUCKET, BUCKET, 5) == (0, 0)
    assert rows(database) == first


def test_condensing_works_in_sections(database):
    h = sensor(database)
    # Werte über drei Tage, ein Abschnitt umfasst 36 Fenster (6 Stunden)
    for hour in range(72):
        database.save_history_entry(h, hour * 3_600_000, {"temperature": hour})
    before, after = database.condense_history(3 * DAY, BUCKET, 5)
    assert (before, after) == (72, 72)
    assert all(r["condensed"] for r in rows(database))


def test_condensing_stops_after_the_time_limit(database):
    h = sensor(database)
    for minute in range(10):
        database.save_history_entry(h, minute * MINUTE, {"temperature": minute})
    assert database.condense_history(BUCKET, BUCKET, 0) == (0, 0)
    assert len(rows(database)) == 10


# ---------------------------------------------------------------- automatisch: Poller

@pytest.fixture
def setup(client, add_device, database):
    add_device("gpioout", {"pin": 11})
    sensor_id = add_device("dht22", {"pin": 7}).get_json()["id"]
    return sensor_id


def test_poller_measures_sensors_and_never_switches_outputs(setup, system, database):
    system.scripts["dht22.py"] = {"temperature": 21.5, "humidity": 45.0}
    poller.poll_once()
    assert system.commands("pinctrl") == []
    history = database.load_history(sensor_id="dht22")
    assert [e["values"] for e in history] == [{"temperature": 21.5, "humidity": 45.0}]
    assert database.load_history(sensor_id="gpioout") == []


def test_measurement_errors_do_not_enter_the_history(setup, system, database, monkeypatch):
    monkeypatch.setattr(poller.time, "sleep", lambda seconds: None)     # Wiederholungen ohne Pause
    system.scripts["dht22.py"] = {"error": "Sensor antwortet nicht"}
    poller.poll_once()
    assert database.load_history() == []
    script_runs = [c for c in system.calls if c[1:2] and c[1].endswith("dht22.py")]
    assert len(script_runs) == 3        # retries: 2


def test_cleanup_deletes_and_condenses_automatically(database):
    h = sensor(database)
    now = int(time.time() * 1000)
    very_old = now - 731 * DAY
    old = (now - 40 * DAY) // BUCKET * BUCKET
    for ts in (very_old, very_old + MINUTE):
        database.save_history_entry(h, ts, {"temperature": 1})
    for minute in range(10):
        database.save_history_entry(h, old + minute * MINUTE, {"temperature": 20 + minute})
    database.save_history_entry(h, now - DAY, {"temperature": 30})
    poller.cleanup()
    result = rows(database)
    assert [r["timestamp"] for r in result] == [old + BUCKET // 2, now - DAY]
    assert json.loads(result[0]["data"]) == {"temperature": 24.5}
    assert [r["condensed"] for r in result] == [1, 0]


def test_cleanup_runs_at_most_once_per_hour(database, monkeypatch):
    calls = []
    monkeypatch.setattr(poller, "delete_history_older_than", lambda cutoff: calls.append(cutoff) or 0)
    poller.cleanup()
    poller.cleanup()
    assert len(calls) == 1
