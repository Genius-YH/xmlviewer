'use strict';
setActiveNav('ftp');

const tbody = document.getElementById('server-tbody');

async function loadServers() {
  const servers = await api('/api/servers');
  if (!servers.length) {
    tbody.innerHTML =
      '<tr><td colspan="7" class="text-muted">등록된 서버가 없습니다. [서버 추가] 버튼으로 등록하세요.</td></tr>';
    return;
  }
  tbody.innerHTML = servers
    .map(
      (s) => `<tr data-id="${s.id}">
        <td>${escapeHtml(s.name)}</td>
        <td>${escapeHtml(s.host)}</td>
        <td>${s.port}</td>
        <td>${s.use_tls ? '<span class="badge bg-success">FTPS</span>' : '-'}</td>
        <td>${escapeHtml(s.remote_dir)}</td>
        <td>${s.active ? '<span class="badge bg-primary">활성</span>' : '<span class="badge bg-secondary">중지</span>'}</td>
        <td>
          <div class="btn-group btn-group-sm">
            <button class="btn btn-outline-info act-test"><i class="bx bx-plug"></i> 테스트</button>
            <button class="btn btn-outline-primary act-edit"><i class="bx bx-edit"></i></button>
            <button class="btn btn-outline-danger act-del"><i class="bx bx-trash"></i></button>
          </div>
        </td>
      </tr>`
    )
    .join('');
}

function openModal(server) {
  document.getElementById('server-modal-title').textContent = server ? '서버 수정' : '서버 추가';
  document.getElementById('srv-id').value = server ? server.id : '';
  document.getElementById('srv-name').value = server ? server.name : '';
  document.getElementById('srv-host').value = server ? server.host : '';
  document.getElementById('srv-port').value = server ? server.port : 21;
  document.getElementById('srv-user').value = server ? server.username : '';
  document.getElementById('srv-pass').value = '';
  document.getElementById('srv-dir').value = server ? server.remote_dir : '/';
  document.getElementById('srv-tls').checked = server ? server.use_tls : false;
  document.getElementById('srv-active').checked = server ? server.active : true;
  new bootstrap.Modal(document.getElementById('serverModal')).show();
}

async function saveServer() {
  const id = document.getElementById('srv-id').value;
  const payload = {
    name: document.getElementById('srv-name').value.trim(),
    host: document.getElementById('srv-host').value.trim(),
    port: Number(document.getElementById('srv-port').value) || 21,
    username: document.getElementById('srv-user').value,
    use_tls: document.getElementById('srv-tls').checked,
    remote_dir: document.getElementById('srv-dir').value || '/',
    active: document.getElementById('srv-active').checked,
  };
  const password = document.getElementById('srv-pass').value;
  try {
    if (id) {
      if (password) payload.password = password;
      await api(`/api/servers/${id}`, { method: 'PATCH', body: JSON.stringify(payload) });
      showToast('서버 정보가 수정되었습니다.');
    } else {
      payload.password = password;
      await api('/api/servers', { method: 'POST', body: JSON.stringify(payload) });
      showToast('서버가 등록되었습니다.');
    }
    bootstrap.Modal.getInstance(document.getElementById('serverModal')).hide();
    loadServers();
  } catch (e) {
    showToast(e.message, 'danger');
  }
}

tbody.addEventListener('click', async (event) => {
  const row = event.target.closest('tr[data-id]');
  if (!row) return;
  const id = row.dataset.id;

  if (event.target.closest('.act-test')) {
    showToast('연결 테스트 중...', 'info');
    try {
      const result = await api(`/api/servers/${id}/test`, { method: 'POST' });
      showToast(result.message, result.ok ? 'success' : 'danger');
    } catch (e) {
      showToast(e.message, 'danger');
    }
  } else if (event.target.closest('.act-edit')) {
    const servers = await api('/api/servers');
    openModal(servers.find((s) => String(s.id) === id));
  } else if (event.target.closest('.act-del')) {
    if (!confirm('이 서버와 관련 데이터(수집 파일/모니터링/기록)를 모두 삭제할까요?')) return;
    try {
      await api(`/api/servers/${id}`, { method: 'DELETE' });
      showToast('삭제되었습니다.');
      loadServers();
    } catch (e) {
      showToast(e.message, 'danger');
    }
  }
});

document.getElementById('btn-add-server').addEventListener('click', () => openModal(null));
document.getElementById('btn-server-save').addEventListener('click', saveServer);

loadServers().catch((e) => showToast(e.message, 'danger'));
