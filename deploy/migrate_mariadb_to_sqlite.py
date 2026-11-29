#!/usr/bin/env python3
# Copyright (C) 2026 thr-developer
# SPDX-License-Identifier: GPL-3.0-only
"""Übernimmt Messwerte aus der bisherigen MariaDB nach SQLite. MariaDB bleibt unverändert.

Dienst vorher anhalten, als Benutzer der älteren Fassung im Repo starten:
    venv/bin/python deploy/migrate_mariadb_to_sqlite.py
Anmeldung wie bisher: db_config.local.json, db_config.json, sonst Linux-Benutzer.
Braucht pymysql (Paket python3-pymysql). Bricht ab, wenn die Zieldatei schon Messwerte enthält.
"""
import json
import os
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
import db  # noqa: E402

BLOCK = 5000


def mariadb():
    import pymysql
    config = {"unix_socket": "/run/mysqld/mysqld.sock", "user": "gpio-app", "database": "sensors"}
    for name in ("db_config.local.json", "db_config.json"):
        path = os.path.join(BASE, name)
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                config = json.load(f)
            break
    allowed = ("unix_socket", "host", "port", "user", "password", "database")
    return pymysql.connect(charset="utf8mb4", **{k: v for k, v in config.items() if k in allowed})


def rows(cursor, sql, *args):
    cursor.execute(sql, args)
    return cursor.fetchall()


def summary(execute):
    return tuple(execute("SELECT COUNT(*), COALESCE(MIN(timestamp), 0), COALESCE(MAX(timestamp), 0), "
                         "COALESCE(SUM(condensed), 0) FROM history_ms"))


def main():
    target = db.DB_FILE
    if os.path.exists(target):
        check = db.open_file(target)
        if check.execute("SELECT 1 FROM sqlite_master WHERE name = 'history_ms'").fetchone() and \
                check.execute("SELECT 1 FROM history_ms LIMIT 1").fetchone():
            sys.exit(f"{target} enthält schon Messwerte, nichts geändert.")
        check.close()
    part = target + ".neu"
    for suffix in ("", "-wal", "-shm"):
        if os.path.exists(part + suffix):
            os.remove(part + suffix)

    source = mariadb()
    cursor = source.cursor()
    # Ein fester Stand, auch wenn nebenbei noch geschrieben würde.
    cursor.execute("START TRANSACTION WITH CONSISTENT SNAPSHOT")
    new = db.open_file(part)
    db.create_tables(new)
    with new:
        new.executemany("INSERT INTO sensors (sensor_hash, sensor_id, pin1, pin2) VALUES (?, ?, ?, ?)",
                        rows(cursor, "SELECT sensor_hash, sensor_id, pin1, pin2 FROM sensors"))
    last = 0
    while True:
        block = rows(cursor, "SELECT id, timestamp, sensor_hash, data, condensed FROM history_ms "
                             "WHERE id > %s ORDER BY id LIMIT %s", last, BLOCK)
        if not block:
            break
        with new:
            new.executemany("INSERT INTO history_ms (id, timestamp, sensor_hash, data, condensed) "
                            "VALUES (?, ?, ?, ?, ?)", block)
        last = block[-1][0]
        print(f"bis Nummer {last} übernommen", flush=True)

    def mysql_row(sql):
        cursor.execute(sql)
        return [int(v) for v in cursor.fetchone()]

    old, done = summary(mysql_row), summary(lambda sql: new.execute(sql).fetchone())
    source.rollback()
    if old != done:
        new.close()
        sys.exit(f"Prüfung fehlgeschlagen: MariaDB {old}, SQLite {done}. Die Zieldatei wurde nicht angelegt.")
    new.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchall()
    new.execute("PRAGMA journal_mode=DELETE").fetchall()
    new.close()
    for suffix in ("-wal", "-shm"):
        if os.path.exists(target + suffix):
            os.remove(target + suffix)
    os.replace(part, target)
    print(f"FERTIG: {done[0]} Messwerte in {target}. MariaDB ist unverändert.")


if __name__ == "__main__":
    main()
