/* SysWatch shared helpers. Polls /api/live and broadcasts "sw:live" to each page. */
const SW = {
  thresholds: { cpu_warn: 80, cpu_crit: 95, mem_warn: 80, mem_crit: 92, disk_warn: 85, disk_crit: 95 },
  last: null,

  async api(url, options) {
    const res = await fetch(url, options);
    let data = null;
    try { data = await res.json(); } catch (e) { /* not JSON */ }
    if (!res.ok) throw new Error((data && data.error) || `Request failed (${res.status})`);
    return data;
  },

  esc(text) {
    const d = document.createElement('div');
    d.textContent = text == null ? '' : String(text);
    return d.innerHTML;
  },

  pct(v) { return `${Number(v).toFixed(1)}%`; },

  bytes(b) {
    const units = ['B', 'KB', 'MB', 'GB', 'TB'];
    let i = 0, n = Number(b);
    while (n >= 1024 && i < units.length - 1) { n /= 1024; i++; }
    return `${n.toFixed(i > 1 ? 1 : 0)} ${units[i]}`;
  },

  rate(kbps) {
    return kbps < 1024 ? `${kbps.toFixed(1)} KB/s` : `${(kbps / 1024).toFixed(2)} MB/s`;
  },

  uptime(s) {
    const d = Math.floor(s / 86400), h = Math.floor((s % 86400) / 3600), m = Math.floor((s % 3600) / 60);
    return d ? `${d}d ${h}h ${m}m` : h ? `${h}h ${m}m` : `${m}m`;
  },

  time(iso) {
    const d = new Date(iso);
    return d.toLocaleString([], { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit', second: '2-digit' });
  },

  level(metric, value) {
    const t = SW.thresholds;
    if (value >= t[`${metric}_crit`]) return 'crit';
    if (value >= t[`${metric}_warn`]) return 'warn';
    return 'ok';
  },

  cssVar(name) { return getComputedStyle(document.documentElement).getPropertyValue(name).trim(); },

  toast(message, kind = 'info') {
    const box = document.getElementById('toasts');
    const el = document.createElement('div');
    el.className = `toast ${kind === 'error' ? 'error' : ''}`;
    el.textContent = message;
    box.appendChild(el);
    setTimeout(() => el.remove(), 4500);
  },

  /* Chart.js helper */
  chart(canvasId, datasets, { max = 100, unit = '%' } = {}) {
    const canvas = document.getElementById(canvasId);
    if (!canvas) return null;
    if (typeof Chart === 'undefined') {
      canvas.parentElement.innerHTML = '<p class="muted">Charts need an internet connection to load Chart.js.</p>';
      return null;
    }
    Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
    Chart.defaults.color = SW.cssVar('--muted');
    return new Chart(canvas, {
      type: 'line',
      data: { labels: [], datasets: datasets.map(d => ({
        label: d.label, data: [], borderColor: d.color, backgroundColor: d.color + '22',
        borderWidth: 2, pointRadius: 0, tension: 0.3, fill: d.fill ?? false,
      })) },
      options: {
        responsive: true, maintainAspectRatio: false, animation: false,
        interaction: { mode: 'index', intersect: false },
        plugins: { legend: { position: 'bottom', labels: { boxWidth: 12, usePointStyle: true } } },
        scales: {
          x: { grid: { display: false }, ticks: { maxTicksLimit: 7, maxRotation: 0 } },
          y: { min: 0, max, grid: { color: '#E8EDF3' }, ticks: { callback: v => `${v}${unit}` } },
        },
      },
    });
  },
};

/* ----- sidebar menu on small screens ---------------------------------------- */
(function () {
  const btn = document.getElementById('menu-btn');
  const side = document.getElementById('sidebar');
  if (!btn) return;
  btn.addEventListener('click', () => {
    const open = side.classList.toggle('open');
    btn.setAttribute('aria-expanded', open);
  });
  document.getElementById('content').addEventListener('click', () => {
    side.classList.remove('open');
    btn.setAttribute('aria-expanded', 'false');
  });
})();

/* ----- live polling ---------------------------------------------------------- */
(function () {
  const connPill = document.getElementById('conn-pill');
  const dbPill = document.getElementById('db-pill');
  const sideDb = document.getElementById('side-db');
  const badge = document.getElementById('alert-badge');

  function setPill(el, state, text) {
    el.dataset.state = state;
    const label = el.querySelector('span');
    if (text && label) label.textContent = text;
  }

  function render(d) {
    document.querySelectorAll('[data-live="uptime"]').forEach(e => e.textContent = SW.uptime(d.uptime_s));
    document.querySelectorAll('[data-live="clock"]').forEach(e => e.textContent = new Date().toLocaleTimeString());
    document.querySelectorAll('[data-live="process_count"]').forEach(e => e.textContent = d.process_count);
    document.querySelectorAll('[data-live="net_recv"]').forEach(e => e.textContent = SW.rate(d.net_recv_kbps));
    document.querySelectorAll('[data-live="net_sent"]').forEach(e => e.textContent = SW.rate(d.net_sent_kbps));

    setPill(dbPill, d.db ? 'ok' : 'bad', d.db ? 'MySQL connected' : 'MySQL offline');
    sideDb.textContent = d.db ? 'Connected' : 'Offline';
    if (d.open_alerts > 0) { badge.hidden = false; badge.textContent = d.open_alerts; } else { badge.hidden = true; }
  }

  async function tick() {
    try {
      const d = await SW.api('/api/live');
      if (!d.timestamp) return;               // sampler still warming up
      SW.thresholds = d.thresholds || SW.thresholds;
      SW.last = d;
      setPill(connPill, 'ok', 'Live');
      render(d);
      document.dispatchEvent(new CustomEvent('sw:live', { detail: d }));
    } catch (err) {
      setPill(connPill, 'bad', 'Server not reachable');
    }
  }
  tick();
  setInterval(tick, 2000);
})();
