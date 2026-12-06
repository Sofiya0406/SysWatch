/* Dashboard: KPI cards, live charts, per-core bars, busiest processes. */
(function () {
  const POINTS = 60;
  const live = SW.chart('chart-live', [
    { label: 'CPU', color: SW.cssVar('--accent'), fill: true },
    { label: 'Memory', color: '#3B5B92' },
  ]);
  const net = SW.chart('chart-net', [
    { label: 'Download', color: SW.cssVar('--accent'), fill: true },
    { label: 'Upload', color: '#3B5B92' },
  ], { max: undefined, unit: '' });
  if (net) { net.options.scales.y.max = undefined; net.options.scales.y.suggestedMax = 50; }

  function push(chart, label, values) {
    if (!chart) return;
    chart.data.labels.push(label);
    chart.data.datasets.forEach((ds, i) => ds.data.push(values[i]));
    if (chart.data.labels.length > POINTS) {
      chart.data.labels.shift();
      chart.data.datasets.forEach(ds => ds.data.shift());
    }
    chart.update('none');
  }

  function kpi(name, value, text, sub, level) {
    const el = document.querySelector(`[data-kpi="${name}"]`);
    el.dataset.level = level;
    el.querySelector('[data-v]').textContent = text;
    el.querySelector('[data-bar]').style.width = `${Math.min(value, 100)}%`;
    el.querySelector('[data-sub]').textContent = sub;
  }

  let coresBuilt = 0;
  function renderCores(list) {
    const box = document.getElementById('cores');
    if (coresBuilt !== list.length) {
      box.innerHTML = list.map((_, i) =>
        `<div class="core"><span>Core ${i}</span><div class="meter"><span data-core="${i}"></span></div><span data-core-v="${i}">0%</span></div>`
      ).join('');
      document.getElementById('core-count').textContent = `${list.length} logical`;
      coresBuilt = list.length;
    }
    list.forEach((v, i) => {
      const bar = box.querySelector(`[data-core="${i}"]`);
      bar.style.width = `${v}%`;
      bar.closest('.meter').dataset.level = SW.level('cpu', v);
      box.querySelector(`[data-core-v="${i}"]`).textContent = `${Math.round(v)}%`;
    });
  }

  document.addEventListener('sw:live', e => {
    const d = e.detail;
    const label = new Date().toLocaleTimeString([], { minute: '2-digit', second: '2-digit' });

    const freq = d.cpu_freq_mhz ? `, ${d.cpu_freq_mhz} MHz` : '';
    kpi('cpu', d.cpu_percent, SW.pct(d.cpu_percent), `${d.cpu_cores.length} logical cores${freq}`, SW.level('cpu', d.cpu_percent));
    kpi('mem', d.mem_percent, SW.pct(d.mem_percent), `${SW.bytes(d.mem_used)} of ${SW.bytes(d.mem_total)} in use`, SW.level('mem', d.mem_percent));
    kpi('disk', d.disk_percent, SW.pct(d.disk_percent), `${SW.bytes(d.disk_total - d.disk_used)} free of ${SW.bytes(d.disk_total)}`, SW.level('disk', d.disk_percent));
    const netPct = Math.min(d.net_recv_kbps / 10240 * 100, 100);   // bar scale: 10 MB/s
    kpi('net', netPct, SW.rate(d.net_recv_kbps), `Upload ${SW.rate(d.net_sent_kbps)}`, 'ok');

    push(live, label, [d.cpu_percent, d.mem_percent]);
    push(net, label, [d.net_recv_kbps, d.net_sent_kbps]);
    renderCores(d.cpu_cores);
  });

  SW.api('/api/system').then(s => {
    const rows = [
      ['Computer name', s.hostname], ['Operating system', s.os], ['Architecture', s.architecture],
      ['Processor cores', `${s.cores_physical} physical, ${s.cores_logical} logical`],
      ['Installed memory', `${s.ram_total_gb} GB`], ['Last boot', s.boot_time], ['Python version', s.python],
    ];
    document.getElementById('sysinfo').innerHTML = rows.map(([k, v]) => `<div><dt>${SW.esc(k)}</dt><dd>${SW.esc(v)}</dd></div>`).join('');
  }).catch(() => {});

  async function loadTop() {
    try {
      const data = await SW.api('/api/processes?sort=cpu&limit=6');
      document.getElementById('top-procs').innerHTML = data.rows.map(r => `
        <tr><td>${SW.esc(r.name)}</td><td>${r.pid}</td><td class="num">${r.cpu.toFixed(1)}%</td><td class="num">${r.mem_mb.toFixed(0)} MB</td></tr>`).join('')
        || '<tr><td colspan="4" class="empty-cell">No processes found</td></tr>';
    } catch (err) { /* keep last view */ }
  }
  loadTop();
  setInterval(loadTop, 4000);
})();
