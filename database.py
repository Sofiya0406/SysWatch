"""MySQL access layer. Every function fails safely if MySQL is offline,
so the live pages keep working even when the database is not available."""
import time
from contextlib import contextmanager
from datetime import datetime, timedelta
from functools import wraps

import mysql.connector
from mysql.connector import Error, pooling

from config import Config

DEFAULT_SETTINGS = {
    "cpu_warn": 80, "cpu_crit": 95,
    "mem_warn": 80, "mem_crit": 92,
    "disk_warn": 85, "disk_crit": 95,
}

SCHEMA = [
    """CREATE TABLE IF NOT EXISTS metrics (
        id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
        recorded_at DATETIME NOT NULL,
        cpu_percent FLOAT NOT NULL,
        mem_percent FLOAT NOT NULL,
        mem_used_mb INT NOT NULL,
        swap_percent FLOAT NOT NULL,
        disk_percent FLOAT NOT NULL,
        net_sent_kbps FLOAT NOT NULL,
        net_recv_kbps FLOAT NOT NULL,
        process_count INT NOT NULL,
        INDEX idx_metrics_time (recorded_at)
    ) ENGINE=InnoDB""",
    """CREATE TABLE IF NOT EXISTS process_log (
        id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
        recorded_at DATETIME NOT NULL,
        pid INT NOT NULL,
        name VARCHAR(255) NOT NULL,
        cpu_percent FLOAT NOT NULL,
        mem_percent FLOAT NOT NULL,
        status VARCHAR(32) NOT NULL,
        INDEX idx_process_time (recorded_at),
        INDEX idx_process_name (name)
    ) ENGINE=InnoDB""",
    """CREATE TABLE IF NOT EXISTS alerts (
        id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
        created_at DATETIME NOT NULL,
        metric VARCHAR(20) NOT NULL,
        severity ENUM('warning','critical') NOT NULL,
        value FLOAT NOT NULL,
        threshold FLOAT NOT NULL,
        message VARCHAR(255) NOT NULL,
        acknowledged TINYINT(1) NOT NULL DEFAULT 0,
        INDEX idx_alerts_time (created_at),
        INDEX idx_alerts_ack (acknowledged)
    ) ENGINE=InnoDB""",
    """CREATE TABLE IF NOT EXISTS settings (
        name VARCHAR(50) PRIMARY KEY,
        value VARCHAR(100) NOT NULL
    ) ENGINE=InnoDB""",
]

_pool = None
_ok = False
_settings_cache = {"at": 0, "data": None}


def _server_config():
    return {
        "host": Config.DB_HOST,
        "port": Config.DB_PORT,
        "user": Config.DB_USER,
        "password": Config.DB_PASSWORD,
    }


def is_connected():
    return _ok


def last_error():
    return _last_error


_last_error = ""


def init_db():
    """Create the database, tables and default settings. Returns True on success."""
    global _pool, _ok, _last_error
    try:
        boot = mysql.connector.connect(connection_timeout=5, **_server_config())
        cur = boot.cursor()
        cur.execute(
            f"CREATE DATABASE IF NOT EXISTS `{Config.DB_NAME}` CHARACTER SET utf8mb4"
        )
        cur.close()
        boot.close()

        _pool = pooling.MySQLConnectionPool(
            pool_name="syswatch_pool",
            pool_size=8,
            database=Config.DB_NAME,
            connection_timeout=5,
            **_server_config(),
        )
        with connection() as conn:
            cur = conn.cursor()
            for statement in SCHEMA:
                cur.execute(statement)
            for key, value in DEFAULT_SETTINGS.items():
                cur.execute(
                    "INSERT IGNORE INTO settings (name, value) VALUES (%s, %s)",
                    (key, str(value)),
                )
            conn.commit()
            cur.close()
        _ok = True
        _last_error = ""
        print(f"[database] Connected to MySQL database '{Config.DB_NAME}'.")
        return True
    except Error as exc:
        _ok = False
        _last_error = str(exc)
        print(f"[database] Could not connect to MySQL: {exc}")
        return False


@contextmanager
def connection():
    if _pool is None:
        raise Error("Database is not initialised")
    conn = _pool.get_connection()
    try:
        yield conn
    finally:
        conn.close()


def guarded(default):
    """Return `default` instead of raising when MySQL is unavailable."""

    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            global _ok, _last_error
            try:
                result = fn(*args, **kwargs)
                _ok = True
                return result
            except Error as exc:
                _ok = False
                _last_error = str(exc)
                print(f"[database] {fn.__name__} failed: {exc}")
                return default
        return wrapper

    return decorator


def _fetch_all(sql, params=None):
    with connection() as conn:
        cur = conn.cursor(dictionary=True)
        cur.execute(sql, params or ())
        rows = cur.fetchall()
        cur.close()
        return rows


def _fetch_one(sql, params=None):
    rows = _fetch_all(sql, params)
    return rows[0] if rows else None


def _execute(sql, params=None):
    with connection() as conn:
        cur = conn.cursor()
        cur.execute(sql, params or ())
        conn.commit()
        affected = cur.rowcount
        cur.close()
        return affected


def _f(value, digits=1):
    return round(float(value), digits) if value is not None else 0.0


# ---------------------------------------------------------------- writes
@guarded(None)
def insert_metric(m):
    _execute(
        """INSERT INTO metrics (recorded_at, cpu_percent, mem_percent, mem_used_mb,
               swap_percent, disk_percent, net_sent_kbps, net_recv_kbps, process_count)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
        (
            datetime.now(), m["cpu_percent"], m["mem_percent"],
            int(m["mem_used"] / 1048576), m["swap_percent"], m["disk_percent"],
            m["net_sent_kbps"], m["net_recv_kbps"], m["process_count"],
        ),
    )


@guarded(None)
def insert_process_snapshot(rows):
    now = datetime.now()
    with connection() as conn:
        cur = conn.cursor()
        cur.executemany(
            """INSERT INTO process_log (recorded_at, pid, name, cpu_percent, mem_percent, status)
               VALUES (%s,%s,%s,%s,%s,%s)""",
            [(now, r["pid"], r["name"][:255], r["cpu"], r["mem"], r["status"][:32]) for r in rows],
        )
        conn.commit()
        cur.close()


@guarded(None)
def insert_alert(metric, severity, value, threshold, message):
    _execute(
        """INSERT INTO alerts (created_at, metric, severity, value, threshold, message)
           VALUES (%s,%s,%s,%s,%s,%s)""",
        (datetime.now(), metric, severity, value, threshold, message),
    )


@guarded(None)
def cleanup_old_rows():
    cutoff = datetime.now() - timedelta(days=Config.RETENTION_DAYS)
    for table, column in (("metrics", "recorded_at"), ("process_log", "recorded_at")):
        _execute(f"DELETE FROM {table} WHERE {column} < %s", (cutoff,))


# --------------------------------------------------------------- alerts
@guarded([])
def list_alerts(limit=100, only_open=False):
    where = "WHERE acknowledged = 0" if only_open else ""
    rows = _fetch_all(
        f"SELECT * FROM alerts {where} ORDER BY created_at DESC LIMIT %s", (limit,)
    )
    return [
        {
            "id": r["id"],
            "created_at": r["created_at"].isoformat(timespec="seconds"),
            "metric": r["metric"],
            "severity": r["severity"],
            "value": _f(r["value"]),
            "threshold": _f(r["threshold"]),
            "message": r["message"],
            "acknowledged": bool(r["acknowledged"]),
        }
        for r in rows
    ]


@guarded(0)
def count_open_alerts():
    row = _fetch_one("SELECT COUNT(*) AS n FROM alerts WHERE acknowledged = 0")
    return int(row["n"]) if row else 0


@guarded(0)
def acknowledge_alert(alert_id):
    return _execute("UPDATE alerts SET acknowledged = 1 WHERE id = %s", (alert_id,))


@guarded(0)
def acknowledge_all():
    return _execute("UPDATE alerts SET acknowledged = 1 WHERE acknowledged = 0")


# ------------------------------------------------------------- settings
@guarded(dict(DEFAULT_SETTINGS))
def get_settings():
    cache = _settings_cache
    if cache["data"] and time.time() - cache["at"] < 10:
        return dict(cache["data"])
    data = dict(DEFAULT_SETTINGS)
    for row in _fetch_all("SELECT name, value FROM settings"):
        if row["name"] in data:
            try:
                data[row["name"]] = float(row["value"])
            except ValueError:
                pass
    cache["data"], cache["at"] = data, time.time()
    return dict(data)


@guarded(False)
def save_settings(values):
    for key, value in values.items():
        _execute(
            "INSERT INTO settings (name, value) VALUES (%s, %s) "
            "ON DUPLICATE KEY UPDATE value = VALUES(value)",
            (key, str(value)),
        )
    _settings_cache["data"] = None
    return True


# -------------------------------------------------------------- history
@guarded(None)
def get_history(seconds):
    since = datetime.now() - timedelta(seconds=seconds)
    bucket = max(seconds // 180, Config.SAMPLE_INTERVAL)

    rows = _fetch_all(
        """SELECT FLOOR(UNIX_TIMESTAMP(recorded_at) / %s) * %s AS bucket,
                  AVG(cpu_percent) AS cpu, AVG(mem_percent) AS mem, AVG(disk_percent) AS disk,
                  AVG(net_sent_kbps) AS sent, AVG(net_recv_kbps) AS recv
           FROM metrics WHERE recorded_at >= %s
           GROUP BY bucket ORDER BY bucket""",
        (bucket, bucket, since),
    )
    points = [
        {
            "t": datetime.fromtimestamp(float(r["bucket"])).isoformat(timespec="seconds"),
            "cpu": _f(r["cpu"]), "mem": _f(r["mem"]), "disk": _f(r["disk"]),
            "sent": _f(r["sent"]), "recv": _f(r["recv"]),
        }
        for r in rows
    ]

    s = _fetch_one(
        """SELECT COUNT(*) AS samples, AVG(cpu_percent) AS cpu_avg, MAX(cpu_percent) AS cpu_max,
                  AVG(mem_percent) AS mem_avg, MAX(mem_percent) AS mem_max,
                  AVG(disk_percent) AS disk_avg
           FROM metrics WHERE recorded_at >= %s""",
        (since,),
    ) or {}
    summary = {
        "samples": int(s.get("samples") or 0),
        "cpu_avg": _f(s.get("cpu_avg")), "cpu_max": _f(s.get("cpu_max")),
        "mem_avg": _f(s.get("mem_avg")), "mem_max": _f(s.get("mem_max")),
        "disk_avg": _f(s.get("disk_avg")),
    }

    top = _fetch_all(
        """SELECT name, AVG(cpu_percent) AS cpu_avg, MAX(cpu_percent) AS cpu_max,
                  AVG(mem_percent) AS mem_avg, COUNT(*) AS seen
           FROM process_log WHERE recorded_at >= %s
           GROUP BY name ORDER BY cpu_avg DESC LIMIT 8""",
        (since,),
    )
    top = [
        {"name": r["name"], "cpu_avg": _f(r["cpu_avg"]), "cpu_max": _f(r["cpu_max"]),
         "mem_avg": _f(r["mem_avg"]), "seen": int(r["seen"])}
        for r in top
    ]
    return {"points": points, "summary": summary, "top": top, "bucket_seconds": int(bucket)}


@guarded([])
def export_metrics(seconds):
    since = datetime.now() - timedelta(seconds=seconds)
    return _fetch_all(
        """SELECT recorded_at, cpu_percent, mem_percent, mem_used_mb, swap_percent,
                  disk_percent, net_sent_kbps, net_recv_kbps, process_count
           FROM metrics WHERE recorded_at >= %s ORDER BY recorded_at LIMIT 50000""",
        (since,),
    )
