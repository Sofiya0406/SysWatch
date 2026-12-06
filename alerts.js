/* Alerts page: alert log and limit settings. */
(function () {
  const body = document.getElementById('alert-body');
  const onlyOpen = document.getElementById('only-open');
  const form = document.getElementById('limits');
  const names = { cpu: 'CPU', mem: 'Memory', disk: 'Disk' };

  async function load() {
    try {
      const data = await SW.api(`/api/alerts${onlyOpen.checked ? '?open=1' : ''}`);
      document.getElementById('alerts-db').hidden = data.db;
      body.innerHTML = data.alerts.map(a => `
        <tr>
          <td>${SW.time(a.created_at)}</td>
          <td><span class="sev ${a.acknowledged ? 'sev-done' : 'sev-' + a.severity}">${a.acknowledged ? 'Done' : a.severity === 'critical' ? 'Critical' : 'Warning'}</span></td>
          <td>${SW.esc(a.message)}</td>
          <td class="num">${a.acknowledged ? '' : `<button class="btn btn-quiet btn-sm" data-ack="${a.id}">Acknowledge</button>`}</td>
        </tr>`).join('') || `<tr><td colspan="4" class="empty-cell">${onlyOpen.checked ? 'No unacknowledged alerts.' : 'No alerts yet. They appear here when a limit is crossed.'}</td></tr>`;
    } catch (err) {
      SW.toast(err.message, 'error');
    }
  }

  async function loadLimits() {
    try {
      const s = await SW.api('/api/settings');
      Object.entries(s).forEach(([k, v]) => { if (form.elements[k]) form.elements[k].value = v; });
    } catch (err) { /* defaults stay blank */ }
  }

  body.addEventListener('click', async e => {
    const btn = e.target.closest('[data-ack]');
    if (!btn) return;
    await SW.api(`/api/alerts/${btn.dataset.ack}/ack`, { method: 'POST' });
    load();
  });

  document.getElementById('ack-all').addEventListener('click', async () => {
    await SW.api('/api/alerts/ack-all', { method: 'POST' });
    SW.toast('All alerts acknowledged.');
    load();
  });

  onlyOpen.addEventListener('change', load);

  form.addEventListener('submit', async e => {
    e.preventDefault();
    const payload = {};
    for (const el of form.elements) if (el.name) payload[el.name] = el.value;
    try {
      await SW.api('/api/settings', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload),
      });
      SW.toast('Limits saved.');
    } catch (err) {
      SW.toast(err.message, 'error');
    }
  });

  load();
  loadLimits();
  setInterval(load, 10000);
})();
