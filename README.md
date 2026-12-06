# SysWatch: System-Level Application for Resource and Process Monitoring

A web application that reads CPU, memory, disk, network and process data from the
operating system, shows it live in the browser, stores it in MySQL and raises alerts.

**Stack:** Python 3, Flask, psutil, MySQL, HTML/CSS/JavaScript, Chart.js

## Folder structure

```
syswatch/
├── app.py              Flask app: pages and JSON API
├── monitor.py          psutil readings, process list, background sampler, alert checks
├── database.py         MySQL connection, tables and queries
├── config.py           Reads settings from .env
├── schema.sql          Optional: the tables, if you want to create them by hand
├── requirements.txt    Python package gunicorn
├── .env.example        Copy to .env and add your MySQL password
├── run.bat             Windows shortcut to start the app
├── templates/          HTML pages (Overview, Dashboard, Processes, History, Alerts, About)
└── static/
    ├── css/style.css
    └── js/             One script per page + shared app.js
```

## One-time setup (Windows, VS Code)

1. Install **Python 3.10 or newer** (tick "Add Python to PATH"), **MySQL Server**, and **VS Code**.
2. Unzip this folder to your Desktop, so you have `Desktop\syswatch`.
3. In VS Code choose **File > Open Folder** and select `syswatch`.
4. Open a terminal in VS Code (**Terminal > New Terminal**) and run:

   ```
   python -m venv venv
   venv\Scripts\activate
   pip install -r requirements.txt
   ```

   If PowerShell blocks `activate`, run this once and try again:
   `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`

5. Copy `.env.example` to a new file named `.env` and set your MySQL password:

   ```
   DB_USER=root
   DB_PASSWORD=your_mysql_password
   ```

   The database `syswatch` and all tables are created automatically on first run.

## Run it

```
python app.py
```

Open **http://127.0.0.1:5000** in your browser. (Or double-click `run.bat`.)
Leave the terminal open while you use the site. Press `Ctrl+C` to stop.

## Pages

| Page | What it shows |
|------|---------------|
| Overview | Project summary with live gauges |
| Dashboard | Live CPU, memory, disk, network, per-core load, busiest processes |
| Processes | Search, sort and end processes |
| History | Charts from MySQL for 1 hour to 7 days, top CPU consumers, CSV export |
| Alerts | Alert log and warning/critical limits |
| About the project | Abstract, objectives, modules, technology, database design |

## Personalise it

Open `app.py` and edit the `PROJECT` block near the top: university, guide name,
department and year appear on the Overview and About pages.

## Troubleshooting

- **"MySQL offline" badge:** check that MySQL is running and that `DB_USER` / `DB_PASSWORD`
  in `.env` are correct. The live pages still work without MySQL. The app retries the
  connection every 30 seconds.
- **"Access denied" when ending a process:** run VS Code as administrator, or choose a process
  that belongs to your own user.
- **Charts are empty:** Chart.js and the fonts load from the internet; connect to Wi-Fi.
- **History is empty:** readings are saved every 5 seconds. Wait a minute and refresh.
- **Port already in use:** change `PORT` in `.env`.

## Database tables

`metrics` (usage readings), `process_log` (top processes each minute), `alerts`, `settings`.
Rows older than `RETENTION_DAYS` (default 14) are deleted automatically.

## Note on security

This app can end processes, so keep `HOST=127.0.0.1` (this computer only). Do not expose it
to a network without adding a login.
