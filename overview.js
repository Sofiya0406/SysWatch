/* Overview page: animate the three live gauges. */
document.addEventListener('sw:live', e => {
  const d = e.detail;
  const values = { cpu: d.cpu_percent, mem: d.mem_percent, disk: d.disk_percent };
  const CIRC = 326.7;
  document.querySelectorAll('[data-gauge]').forEach(el => {
    const key = el.dataset.gauge;
    const v = values[key];
    el.dataset.level = SW.level(key, v);
    el.querySelector('.gauge-value').style.strokeDashoffset = CIRC * (1 - Math.min(v, 100) / 100);
    el.querySelector('strong').textContent = `${Math.round(v)}%`;
  });
});
