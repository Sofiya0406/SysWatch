"""System monitoring with psutil: live readings, process list and a background sampler."""
import os
import platform
import socket
import threading
import time
from datetime import datetime

import psutil

import database as db
from config import Config

CPU_COUNT = psutil.cpu_count(logical=True) or 1
PROTECTED_PIDS = {0, 1, 4}

_latest = {}
_latest_lock = threading.Lock()
_proc_lock = threading.Lock()
_prev_net = None
_last_alert = {}
_started = False

PROCESS_ATTRS = [
    "pid", "name", "username", "status", "cpu_percent",
    "memory_percent", "memory_info", "num_threads",
]


def _disk_root():
    return os.path.abspath(os.sep)


# ------------------------------------------------------------------ readings
def collect():
    """Take one reading of CPU, memory, disk and network."""
    global _prev_net
    now = time.time()

    vm = psutil.virtual_memory()
    swap = psutil.swap_memory()
    disk = psutil.disk_usage(_disk_root())
    net = psutil.net_io_counters()

    sent_kbps = recv_kbps = 0.0
    if _prev_net:
        elapsed = max(now - _prev_net[0], 0.001)
        sent_kbps = max(net.bytes_sent - _prev_net[1], 0) / elapsed / 1024
        recv_kbps = max(net.bytes_recv - _prev_net[2], 0) / elapsed / 1024
    _prev_net = (now, net.bytes_sent, net.bytes_recv)

    try:
        freq = psutil.cpu_freq()
        freq_mhz = round(freq.current) if freq else None
    except Exception:
        freq_mhz = None

    return {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "cpu_percent": psutil.cpu_percent(interval=None),
        "cpu_cores": psutil.cpu_percent(interval=None, percpu=True),
        "cpu_freq_mhz": freq_mhz,
        "mem_percent": vm.percent,
        "mem_used": vm.used,
        "mem_total": vm.total,
        "swap_percent": swap.percent,
        "disk_percent": disk.percent,
        "disk_used": disk.used,
        "disk_total": disk.total,
        "net_sent_kbps": round(sent_kbps, 1),
        "net_recv_kbps": round(recv_kbps, 1),
        "process_count": len(psutil.pids()),
        "uptime_s": int(now - psutil.boot_time()),
    }


def latest():
    with _latest_lock:
        return dict(_latest)


def system_info():
    vm = psutil.virtual_memory()
    return {
        "hostname": socket.gethostname(),
        "os": f"{platform.system()} {platform.release()}",
        "architecture": platform.machine(),
        "processor": platform.processor() or platform.machine(),
        "cores_physical": psutil.cpu_count(logical=False) or CPU_COUNT,
        "cores_logical": CPU_COUNT,
        "ram_total_gb": round(vm.total / 1024 ** 3, 1),
        "boot_time": datetime.fromtimestamp(psutil.boot_time()).strftime("%d %b %Y, %H:%M"),
        "python": platform.python_version(),
    }


# ----------------------------------------------------------------- processes
def list_processes(sort="cpu", query="", limit=150):
    rows = []
    with _proc_lock:
        for proc in psutil.process_iter(PROCESS_ATTRS, ad_value=None):
            info = proc.info
            pid = info.get("pid")
            if not pid:
                continue
            mem = info.get("memory_info")
            rows.append({
                "pid": pid,
                "name": info.get("name") or "unknown",
                "user": (info.get("username") or "-").split("\\")[-1],
                "status": info.get("status") or "-",
                "cpu": round((info.get("cpu_percent") or 0.0) / CPU_COUNT, 1),
                "mem": round(info.get("memory_percent") or 0.0, 1),
                "mem_mb": round(mem.rss / 1048576, 1) if mem else 0.0,
                "threads": info.get("num_threads") or 0,
                "protected": pid in PROTECTED_PIDS or pid == os.getpid(),
            })

    total = len(rows)
    if query:
        q = query.strip().lower()
        rows = [r for r in rows if q in r["name"].lower() or q in str(r["pid"])]

    sort_keys = {
        "cpu": lambda r: r["cpu"],
        "mem": lambda r: r["mem_mb"],
        "name": lambda r: r["name"].lower(),
        "pid": lambda r: r["pid"],
    }
    key = sort_keys.get(sort, sort_keys["cpu"])
    rows.sort(key=key, reverse=sort not in ("name", "pid"))
    return {"total": total, "count": len(rows), "rows": rows[:limit]}


def terminate_process(pid):
    """Ask a process to stop. Raises PermissionError / LookupError with a readable message."""
    if pid in PROTECTED_PIDS or pid == os.getpid():
        raise PermissionError("This process is protected and cannot be ended from here.")
    try:
        proc = psutil.Process(pid)
        name = proc.name()
        proc.terminate()
        return name
    except psutil.NoSuchProcess:
        raise LookupError("That process has already exited.")
    except psutil.AccessDenied:
        raise PermissionError(
            "Access denied. Start the app with administrator rights to end this process."
        )


# -------------------------------------------------------------------- alerts
def _check_alerts(m):
    settings = db.get_settings()
    checks = (
        ("cpu", "CPU usage", m["cpu_percent"]),
        ("mem", "Memory usage", m["mem_percent"]),
        ("disk", "Disk usage", m["disk_percent"]),
    )
    now = time.time()
    for key, label, value in checks:
        warn, crit = settings[f"{key}_warn"], settings[f"{key}_crit"]
        severity = threshold = None
        if value >= crit:
            severity, threshold = "critical", crit
        elif value >= warn:
            severity, threshold = "warning", warn
        if not severity:
            continue
        if now - _last_alert.get((key, severity), 0) < Config.ALERT_COOLDOWN:
            continue
        _last_alert[(key, severity)] = now
        db.insert_alert(
            key, severity, round(value, 1), threshold,
            f"{label} reached {value:.1f}% (limit {threshold:.0f}%)",
        )


# ------------------------------------------------------------ background loop
def _loop():
    psutil.cpu_percent(interval=None)
    psutil.cpu_percent(interval=None, percpu=True)
    list_processes()  # primes per-process CPU counters
    time.sleep(0.6)

    last_db = last_proc = last_clean = last_retry = 0.0
    while True:
        try:
            reading = collect()
            with _latest_lock:
                _latest.clear()
                _latest.update(reading)

            now = time.time()
            if not db.is_connected():
                if now - last_retry > 30:
                    last_retry = now
                    db.init_db()
            else:
                if now - last_db >= Config.SAMPLE_INTERVAL:
                    last_db = now
                    db.insert_metric(reading)
                    _check_alerts(reading)
                if now - last_proc >= Config.PROCESS_SNAPSHOT_EVERY:
                    last_proc = now
                    top = list_processes(sort="cpu", limit=5)["rows"]
                    db.insert_process_snapshot(top)
                if now - last_clean >= 3600:
                    last_clean = now
                    db.cleanup_old_rows()
        except Exception as exc:  # keep the sampler alive no matter what
            print(f"[monitor] sampler error: {exc}")
        time.sleep(Config.LIVE_INTERVAL)


def start():
    global _started
    if _started:
        return
    _started = True
    threading.Thread(target=_loop, name="sampler", daemon=True).start()
    # Wait briefly so the first page load already has data.
    for _ in range(30):
        if latest():
            break
        time.sleep(0.1)
