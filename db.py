# Copyright (C) 2026 thr-developer
# SPDX-License-Identifier: GPL-3.0-only
"""Messwerte in SQLite. Jeder Thread hat eine eigene Verbindung."""
import hashlib
import json
import os
import sqlite3
import threading
import time
from datetime import datetime

DB_FILE = os.environ.get("GPIO_APP_DB", "/var/lib/gpio-app/messwerte.db")
MAX_HISTORY_ROWS = 20000

_local = threading.local()
_setup_lock = threading.Lock()
_write_lock = threading.Lock()      # Schreiben nacheinander, Lesen läuft daneben weiter


def open_file(path):
    conn = sqlite3.connect(path, timeout=15)
    conn.row_factory = sqlite3.Row
    # Muss vor der ersten Tabelle stehen: freier Platz lässt sich später stückweise zurückgeben.
    # WAL bleibt in der Datei gespeichert, jeder weitere Wechsel würde nur stören.
    with _setup_lock:
        conn.execute("PRAGMA auto_vacuum=INCREMENTAL")
        if conn.execute("PRAGMA journal_mode").fetchone()[0] != "wal":
            conn.execute("PRAGMA journal_mode=WAL").fetchall()
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def _connection():
    if getattr(_local, "path", None) != DB_FILE:
        _local.conn = open_file(DB_FILE)
        _local.path = DB_FILE
    return _local.conn


def create_tables(conn):
    with conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS sensors (
                sensor_hash TEXT PRIMARY KEY,
                sensor_id TEXT NOT NULL,
                pin1 INTEGER NOT NULL,
                pin2 INTEGER
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS history_ms (
                id INTEGER PRIMARY KEY,
                timestamp INTEGER NOT NULL,
                sensor_hash TEXT NOT NULL REFERENCES sensors(sensor_hash) ON DELETE CASCADE,
                data TEXT NOT NULL,
                condensed INTEGER NOT NULL DEFAULT 0
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_hash_time ON history_ms (sensor_hash, timestamp)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_condensed_time ON history_ms (condensed, timestamp)")


def init_db():
    os.makedirs(os.path.dirname(DB_FILE), exist_ok=True)
    create_tables(_connection())


def make_sensor_hash(sensor_id, pin1, pin2=None):
    raw = f"{sensor_id}|{pin1}|{pin2}"
    return hashlib.md5(raw.encode()).hexdigest()


def register_sensor(sensor_hash, sensor_id, pin1, pin2):
    with _write_lock, _connection() as conn:
        conn.execute("""
            INSERT INTO sensors (sensor_hash, sensor_id, pin1, pin2) VALUES (?, ?, ?, ?)
            ON CONFLICT(sensor_hash) DO UPDATE SET
                sensor_id = excluded.sensor_id, pin1 = excluded.pin1, pin2 = excluded.pin2
        """, (sensor_hash, sensor_id, pin1, pin2))


def save_history_entry(sensor_hash, timestamp, values):
    """Speichert einen Messwert, timestamp als Unix-Millisekunden."""
    with _write_lock, _connection() as conn:
        conn.execute("INSERT INTO history_ms (timestamp, sensor_hash, data) VALUES (?, ?, ?)",
                     (int(timestamp), sensor_hash, json.dumps(values)))


def _since_ms(since):
    try:
        return int(since)
    except (ValueError, TypeError):
        pass
    try:
        return int(datetime.fromisoformat(since).timestamp() * 1000)
    except (ValueError, TypeError):
        raise ValueError("`since` muss ein Unix-Millisekunden-Wert oder ein ISO-8601-Text sein.")


def load_history(sensor_id=None, since=None):
    """Verlauf nach Typ. `since`: Unix-Millisekunden (Zahl oder Text) oder ISO-8601."""
    query = """
        SELECT h.timestamp, h.data FROM history_ms h
        JOIN sensors s ON h.sensor_hash = s.sensor_hash WHERE 1=1
    """
    params = []
    if sensor_id:
        query += " AND s.sensor_id = ?"
        params.append(sensor_id)
    if since is not None:
        query += " AND h.timestamp >= ?"
        params.append(_since_ms(since))
    query += " ORDER BY h.timestamp LIMIT ?"
    params.append(MAX_HISTORY_ROWS + 1)
    rows = _connection().execute(query, params).fetchall()
    if len(rows) > MAX_HISTORY_ROWS:
        raise ValueError(f"Mehr als {MAX_HISTORY_ROWS} Werte, bitte mit `since` oder `sensor_id` eingrenzen.")
    return [{"timestamp": row["timestamp"], "values": json.loads(row["data"])} for row in rows]


def load_history_by_hash(sensor_hash, since_ms, max_points):
    """Verlauf eines Geräts, schon in der Datenbank auf höchstens max_points ausgedünnt."""
    conn = _connection()
    count = conn.execute("SELECT COUNT(*) FROM history_ms WHERE sensor_hash = ? AND timestamp >= ?",
                         (sensor_hash, int(since_ms))).fetchone()[0]
    step = max(1, -(-count // max_points))
    rows = conn.execute("""
        SELECT timestamp, data FROM history_ms WHERE id IN (
            SELECT id FROM (
                SELECT id, ROW_NUMBER() OVER (ORDER BY timestamp) AS rn
                FROM history_ms WHERE sensor_hash = ? AND timestamp >= ?
            ) WHERE rn % ? = 0
        ) ORDER BY timestamp
    """, (sensor_hash, int(since_ms), step)).fetchall()
    return [(row["timestamp"], json.loads(row["data"])) for row in rows]


def delete_history_older_than(cutoff_ms):
    """Löscht alle Einträge, deren Zeit (Unix-ms) vor dem Grenzwert liegt."""
    with _write_lock, _connection() as conn:
        return conn.execute("DELETE FROM history_ms WHERE timestamp < ?", (int(cutoff_ms),)).rowcount


def tidy():
    """Gibt freien Platz stückweise zurück und hält die Statistik aktuell."""
    conn = _connection()
    with _write_lock:
        conn.execute("PRAGMA incremental_vacuum(500)").fetchall()
        conn.execute("PRAGMA optimize").fetchall()


def _mean(entries):
    """Mittelwert je Zahlenfeld, bei anderen Feldern der letzte Wert."""
    result = {}
    for name in {key for entry in entries for key in entry}:
        values = [entry[name] for entry in entries if name in entry]
        numbers = [v for v in values if isinstance(v, (int, float)) and not isinstance(v, bool)]
        result[name] = round(sum(numbers) / len(numbers), 2) if len(numbers) == len(values) else values[-1]
    return result


def condense_history(cutoff_ms, bucket_ms, max_seconds):
    """Fasst Werte vor cutoff_ms zu einem Mittelwert je Zeitfenster zusammen.

    Arbeitet in Abschnitten, jeder in einer eigenen Transaktion: Bricht etwas ab, ist ein
    Abschnitt entweder ganz oder gar nicht verdichtet. Liefert (Werte vorher, nachher).
    """
    conn = _connection()
    cutoff_ms = cutoff_ms // bucket_ms * bucket_ms
    chunk_ms = bucket_ms * 36
    before = after = 0
    deadline = time.monotonic() + max_seconds
    while time.monotonic() < deadline:
        first = conn.execute("SELECT MIN(timestamp) FROM history_ms WHERE condensed = 0 AND timestamp < ?",
                             (cutoff_ms,)).fetchone()[0]
        if first is None:
            break
        start = first // bucket_ms * bucket_ms
        end = min(start + chunk_ms, cutoff_ms)
        with _write_lock, conn:
            conn.execute("BEGIN IMMEDIATE")
            groups, ids = {}, []
            for row in conn.execute("""
                    SELECT id, timestamp, sensor_hash, data FROM history_ms
                    WHERE condensed = 0 AND timestamp >= ? AND timestamp < ? ORDER BY timestamp
                    """, (start, end)):
                ids.append((row["id"],))
                data = json.loads(row["data"])
                if isinstance(data, dict):
                    key = (row["sensor_hash"], row["timestamp"] // bucket_ms * bucket_ms)
                    groups.setdefault(key, []).append(data)
            rows = [(bucket + bucket_ms // 2, sensor_hash, json.dumps(_mean(entries)))
                    for (sensor_hash, bucket), entries in groups.items()]
            conn.executemany("INSERT INTO history_ms (timestamp, sensor_hash, data, condensed) VALUES (?, ?, ?, 1)", rows)
            conn.executemany("DELETE FROM history_ms WHERE id = ?", ids)
        before += len(ids)
        after += len(rows)
    return before, after
