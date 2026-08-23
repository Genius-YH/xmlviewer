'use strict';
setActiveNav('dashboard');

const tbody = document.getElementById('monitors-tbody');
let servers = [];

async function loadDashboard() {
  const [monitors, serverList] = await Promise.all([api('/api/monitors'), api('/api/servers')]);
  servers = serverList;
  const serverName = (id) => {
    const s = servers.find((x) => x.id === id);
    return s ? s.name : `#${id}`;
  };

  if (!monitors.length) {
    tbody.innerHTML =
      '<tr><td colspan="8" class="text-muted">등록된 모니터링 항목이 없습니다. XML 뷰어에서 노드를 클릭해 등록하세요.</td></tr>';
    return;
  }

  tbody.innerHTML = monitors
    .map(
      (m) => `<tr data-id="${m.id}">
        <td>${escapeHtml(m.name)}</td>
        <td>${escapeHtml(serverName(m.server_id))}</td>
        <td><code class="small">${escapeHtml(m.xpath)}</code></td>
        <td>${m.interval_seconds}</td>
        <td class="cell-value">${m.last_value == null ? '-' : escapeHtml(m.last_value)}</td>
        <td>${fmtTime(m.last_checked_at)}</td>
        <td>
          <div class="form-check form-switch">
            <input class="form-check-input act-toggle" type="checkbox" ${
              m.enabled ? 'checked' : ''
            } />
          </div>
        </td>
        <td>
          <div class="btn-group btn-group-sm">
            <button class="btn btn-outline-success act-collect"><i class="bx bx-download"></i> 수집</button>
            <button class="btn btn-outline-danger act-del"><i class="bx bx-trash"></i></button>
          </div>
        </td>
      </tr>`
    )
    .join('');
}

tbody.addEventListener('click', async (event) => {
  const row = event.target.closest('tr[data-id]');
  if (!row) return;
  const id = row.dataset.id;

  if (event.target.closest('.act-collect')) {
    try {
      const result = await api(`/api/monitors/${id}/collect-now`, { method: 'POST' });
      if (result.value == null) {
        showToast('매칭된 값이 없습니다.', 'warning');
      } else {
        showToast(`수집 완료: ${result.value}`);
      }
      loadDashboard();
    } catch (e) {
      showToast(e.message, 'danger');
    }
  } else if (event.target.closest('.act-del')) {
    if (!confirm('이 모니터링 항목과 수집 기록을 삭제할까요?')) return;
    try {
      await api(`/api/monitors/${id}`, { method: 'DELETE' });
      showToast('삭제되었습니다.');
      loadDashboard();
    } catch (e) {
      showToast(e.message, 'danger');
    }
  }
});

tbody.addEventListener('change', async (event) => {
  const toggle = event.target.closest('.act-toggle');
  if (!toggle) return;
  const row = toggle.closest('tr[data-id]');
  try {
    await api(`/api/monitors/${row.dataset.id}`, {
      method: 'PATCH',
      body: JSON.stringify({ enabled: toggle.checked }),
    });
    showToast(toggle.checked ? '모니터링이 활성화되었습니다.' : '모니터링이 중지되었습니다.', 'info');
  } catch (e) {
    toggle.checked = !toggle.checked;
    showToast(e.message, 'danger');
  }
});

document.getElementById('btn-refresh').addEventListener('click', loadDashboard);

loadDashboard().catch((e) => showToast(e.message, 'danger'));
setInterval(loadDashboard, 30000);
