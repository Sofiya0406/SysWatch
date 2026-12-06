-- Optional: the app creates all of this automatically on first run.
-- Use this file if you want to create the database by hand in MySQL Workbench.

CREATE DATABASE IF NOT EXISTS syswatch CHARACTER SET utf8mb4;
USE syswatch;

CREATE TABLE IF NOT EXISTS metrics (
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
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS process_log (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    recorded_at DATETIME NOT NULL,
    pid INT NOT NULL,
    name VARCHAR(255) NOT NULL,
    cpu_percent FLOAT NOT NULL,
    mem_percent FLOAT NOT NULL,
    status VARCHAR(32) NOT NULL,
    INDEX idx_process_time (recorded_at),
    INDEX idx_process_name (name)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS alerts (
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
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS settings (
    name VARCHAR(50) PRIMARY KEY,
    value VARCHAR(100) NOT NULL
) ENGINE=InnoDB;

INSERT IGNORE INTO settings (name, value) VALUES
    ('cpu_warn', '80'),  ('cpu_crit', '95'),
    ('mem_warn', '80'),  ('mem_crit', '92'),
    ('disk_warn', '85'), ('disk_crit', '95');
