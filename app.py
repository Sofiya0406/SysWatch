"""SysWatch: System-Level Application for Resource and Process Monitoring."""
import csv
import io
from datetime import datetime

from flask import Flask, Response, jsonify, render_template, request

import database as db
import monitor
from config import Config

app = Flask(__name__)
app.config.from_object(Config)

# ---- Edit these details: they appear on the Overview and About pages ----------
PROJECT = {
    "title": "System-Level Application for Resource and Process Monitoring",
    "short": "SysWatch",
    "student": "S. Sofiya",
    "register_no": "192521248",
    "department": "Department of Computer Science and Engineering",
    "university": "Your University Name",
    "guide": "Your Guide's Name",
    "year": "2026",
}

RANGES = {"1h": 3600, "6h": 21600, "24h": 86400, "7d": 604800}


@app.context_processor
def inject_globals():
    return {"project": PROJECT, "now_year": datetime.now().year}


# --------------------------------------------------------------------- pages
@app.route("/")
def overview():
    return render_template("index.html")


@app.route("/dashboard")
def dashboard():
    return render_template("dashboard.html")


@app.route("/processes")
def processes():
    return render_template("processes.html")


@app.route("/history")
def history():
    return render_template("history.html")


@app.route("/alerts")
def alerts():
    return render_template("alerts.html")


@app.route("/about")
def about():
    return render_template("about.html")


# ----------------------------------------------------------------------- API
@app.route("/api/live")
def api_live():
    data = monitor.latest()
    data["db"] = db.is_connected()
    data["open_alerts"] = db.count_open_alerts() if db.is_connected() else 0
    data["thresholds"] = db.get_settings() if db.is_connected() else dict(db.DEFAULT_SETTINGS)
    return jsonify(data)


@app.route("/api/system")
def api_system():
    return jsonify(monitor.system_info())


@app.route("/api/status")
def api_status():
    return jsonify({"db": db.is_connected(), "error": db.last_error()})


@app.route("/api/processes")
def api_processes():
    sort = request.args.get("sort", "cpu")
    query = request.args.get("q", "")
    try:
        limit = min(max(int(request.args.get("limit", 150)), 1), 500)
    except ValueError:
        limit = 150
    return jsonify(monitor.list_processes(sort=sort, query=query, limit=limit))


@app.route("/api/processes/<int:pid>/terminate", methods=["POST"])
def api_terminate(pid):
    try:
        name = monitor.terminate_process(pid)
        return jsonify({"ok": True, "message": f"Sent stop signal to {name} (PID {pid})."})
    except LookupError as exc:
        return jsonify({"error": str(exc)}), 404
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403


@app.route("/api/history")
def api_history():
    seconds = RANGES.get(request.args.get("range", "1h"), RANGES["1h"])
    data = db.get_history(seconds) if db.is_connected() else None
    if data is None:
        return jsonify({"db": False, "error": db.last_error()})
    data["db"] = True
    return jsonify(data)


@app.route("/api/export/metrics.csv")
def api_export():
    seconds = RANGES.get(request.args.get("range", "24h"), RANGES["24h"])
    rows = db.export_metrics(seconds)
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow([
        "recorded_at", "cpu_percent", "mem_percent", "mem_used_mb", "swap_percent",
        "disk_percent", "net_sent_kbps", "net_recv_kbps", "process_count",
    ])
    for r in rows:
        writer.writerow([
            r["recorded_at"].isoformat(sep=" "), r["cpu_percent"], r["mem_percent"],
            r["mem_used_mb"], r["swap_percent"], r["disk_percent"],
            r["net_sent_kbps"], r["net_recv_kbps"], r["process_count"],
        ])
    return Response(
        buffer.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=syswatch_metrics.csv"},
    )


@app.route("/api/alerts")
def api_alerts():
    only_open = request.args.get("open") == "1"
    return jsonify({
        "db": db.is_connected(),
        "alerts": db.list_alerts(limit=100, only_open=only_open),
    })


@app.route("/api/alerts/<int:alert_id>/ack", methods=["POST"])
def api_ack(alert_id):
    db.acknowledge_alert(alert_id)
    return jsonify({"ok": True})


@app.route("/api/alerts/ack-all", methods=["POST"])
def api_ack_all():
    db.acknowledge_all()
    return jsonify({"ok": True})


@app.route("/api/settings", methods=["GET", "POST"])
def api_settings():
    if request.method == "GET":
        return jsonify(db.get_settings() if db.is_connected() else dict(db.DEFAULT_SETTINGS))

    payload = request.get_json(silent=True) or {}
    clean = {}
    for key in db.DEFAULT_SETTINGS:
        try:
            value = float(payload[key])
        except (KeyError, TypeError, ValueError):
            return jsonify({"error": f"Enter a number for {key.replace('_', ' ')}."}), 400
        if not 1 <= value <= 100:
            return jsonify({"error": "Limits must be between 1 and 100."}), 400
        clean[key] = value
    for metric in ("cpu", "mem", "disk"):
        if clean[f"{metric}_crit"] < clean[f"{metric}_warn"]:
            return jsonify({"error": "A critical limit cannot be lower than its warning limit."}), 400
    if not db.is_connected() or not db.save_settings(clean):
        return jsonify({"error": "MySQL is not connected, so the limits could not be saved."}), 503
    return jsonify({"ok": True, "settings": clean})


@app.errorhandler(404)
def not_found(_):
    if request.path.startswith("/api/"):
        return jsonify({"error": "Not found"}), 404
    return render_template("index.html"), 404


if __name__ == "__main__":
    print("\n  SysWatch is starting...")
    db.init_db()
    monitor.start()
    print(f"  Open http://{Config.HOST}:{Config.PORT} in your browser.\n")
    app.run(host=Config.HOST, port=Config.PORT, debug=False, threaded=True)
