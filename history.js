/* History page: charts and summaries read back from MySQL. */
(function () {
  const hist = SW.chart('chart-hist', [
    { label: 'CPU', color: SW.cssVar('--accent'), fill: true },
    { label: 'Memory', color: '#3B5B92' },
    { label: 'Disk', color: '#B86E00' },
  ]);
  const net = SW.chart('chart-hist-net', [
    { label: 'Download', color: SW.cssVar('--accent'), fill: true },
    { label: 'Upload', color: '#3B5B92' },
  ], { unit: '' });
  if (net) { delete net.options.scales.y.max; net.options.scales.y.suggestedMax = 50; }

  const rangeBox = document.getElementById('range');
  const exportLink = document.getElementById('export');
  let range = '1h';

  function label(iso) {
    const d = new Date(iso);
    return range === '7d' || range === '24h'
      ? d.toLocaleString([], { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' })
      : d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  }

  function fill(chart, labels, series) {
    if (!chart) return;
    chart.data.labels = labels;
    chart.data.datasets.forEach((ds, i) => ds.data = series[i]);
    chart.update();
  }

  async function load() {
    exportLink.href = `/api/export/metrics.csv?range=${range}`;
    try {
      const data = await SW.api(`/api/history?range=${range}`);
      const offline = !data.db;
      document.getElementById('db-empty').hidden = !offline;
      document.getElementById('history-body').style.opacity = offline ? .4 : 1;
      if (offline) return;

      const p = data.points;
      const labels = p.map(x => label(x.t));
      fill(hist, labels, [p.map(x => x.cpu), p.map(x => x.mem), p.map(x => x.disk)]);
      fill(net, labels, [p.map(x => x.recv), p.map(x => x.sent)]);

      const s = data.summary;
      document.getElementById('s-cpu-avg').textContent = SW.pct(s.cpu_avg);
      document.getElementById('s-cpu-max').textContent = SW.pct(s.cpu_max);
      document.getElementById('s-mem-avg').textContent = SW.pct(s.mem_avg);
      document.getElementById('s-samples').textContent = s.samples.toLocaleString();
      document.getElementById('bucket-note').textContent = p.length ? `One point per ${data.bucket_seconds >= 60 ? Math.round(data.bucket_seconds / 60) + ' min' : data.bucket_seconds + ' s'} (average)` : '';

      document.getElementById('top-hist').innerHTML = data.top.map(r => `
        <tr><td>${SW.esc(r.name)}</td><td class="num">${r.cpu_avg.toFixed(1)}%</td><td class="num">${r.cpu_max.toFixed(1)}%</td><td class="num">${r.mem_avg.toFixed(1)}%</td></tr>`).join('')
        || '<tr><td colspan="4" class="empty-cell">No snapshots yet. They are saved once a minute.</td></tr>';
    } catch (err) {
      SW.toast(err.message, 'error');
    }
  }

  rangeBox.addEventListener('click', e => {
    const btn = e.target.closest('button[data-range]');
    if (!btn) return;
    rangeBox.querySelectorAll('button').forEach(b => b.classList.toggle('on', b === btn));
    range = btn.dataset.range;
    load();
  });

  load();
  setInterval(load, 30000);
})();
