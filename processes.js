/* Process manager: search, sort, auto-refresh and stop a process. */
(function () {
  const body = document.getElementById('proc-body');
  const count = document.getElementById('proc-count');
  const q = document.getElementById('q');
  const sort = document.getElementById('sort');
  const pauseBtn = document.getElementById('pause');
  let paused = false;
  let timer = null;

  async function load() {
    if (paused) return;
    try {
      const params = new URLSearchParams({ sort: sort.value, q: q.value, limit: 150 });
      const data = await SW.api(`/api/processes?${params}`);
      count.textContent = data.count === data.total
        ? `${data.total} processes running`
        : `${data.count} of ${data.total} processes match`;
      body.innerHTML = data.rows.map(r => `
        <tr>
          <td title="${SW.esc(r.name)}">${SW.esc(r.name)}</td>
          <td>${r.pid}</td>
          <td>${SW.esc(r.user)}</td>
          <td>${SW.esc(r.status)}</td>
          <td class="num" data-level="${SW.level('cpu', r.cpu)}"><span class="cell-bar"><i style="width:${Math.min(r.cpu, 100)}%"></i></span>${r.cpu.toFixed(1)}%</td>
          <td class="num">${r.mem.toFixed(1)}%</td>
          <td class="num">${r.mem_mb.toFixed(0)} MB</td>
          <td class="num">${r.threads}</td>
          <td class="num"><button class="btn btn-danger" data-pid="${r.pid}" data-name="${SW.esc(r.name)}" ${r.protected ? 'disabled title="Protected process"' : ''}>End process</button></td>
        </tr>`).join('') || '<tr><td colspan="9" class="empty-cell">No process matches your search.</td></tr>';
    } catch (err) {
      count.textContent = err.message;
    }
  }

  function schedule() { clearInterval(timer); timer = setInterval(load, 3000); }

  let debounce;
  q.addEventListener('input', () => { clearTimeout(debounce); debounce = setTimeout(load, 250); });
  sort.addEventListener('change', load);

  pauseBtn.addEventListener('click', () => {
    paused = !paused;
    pauseBtn.setAttribute('aria-pressed', paused);
    pauseBtn.textContent = paused ? 'Resume updates' : 'Pause updates';
    if (!paused) load();
  });

  body.addEventListener('click', async e => {
    const btn = e.target.closest('button[data-pid]');
    if (!btn) return;
    const { pid, name } = btn.dataset;
    if (!confirm(`End "${name}" (PID ${pid})?\n\nUnsaved work in that program will be lost.`)) return;
    try {
      const res = await SW.api(`/api/processes/${pid}/terminate`, { method: 'POST' });
      SW.toast(res.message);
      setTimeout(load, 600);
    } catch (err) {
      SW.toast(err.message, 'error');
    }
  });

  load();
  schedule();
})();
