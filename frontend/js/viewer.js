'use strict';
setActiveNav('viewer');

const LARGE_FILE_LIMIT = 10 * 1024 * 1024;
let currentFile = null;

const serverSelect = document.getElementById('server-select');
const fileSelect = document.getElementById('file-select');
const treeContainer = document.getElementById('tree-container');
const rawView = document.getElementById('raw-view');

async function loadServers() {
  const servers = await api('/api/servers');
  serverSelect.innerHTML =
    '<option value="">-- 서버 선택 --</option>' +
    servers.map((s) => `<option value="${s.id}">${escapeHtml(s.name)}</option>`).join('');
}

async function loadFiles() {
  const serverId = serverSelect.value;
  fileSelect.innerHTML = '<option value="">-- 파일 선택 --</option>';
  fileSelect.disabled = true;
  currentFile = null;
  treeContainer.innerHTML = '<span class="text-muted">파일을 선택하세요.</span>';
  rawView.textContent = '파일을 선택하세요.';
  if (!serverId) return;

  const files = await api(`/api/files?server_id=${serverId}`);
  if (!files.length) {
    fileSelect.innerHTML = '<option value="">수집된 파일이 없습니다</option>';
    return;
  }
  fileSelect.innerHTML =
    '<option value="">-- 파일 선택 --</option>' +
    files
      .map(
        (f) =>
          `<option value="${f.id}" data-size="${f.size}">${escapeHtml(
            f.remote_name
          )} (${fmtTime(f.fetched_at)})</option>`
      )
      .join('');
  fileSelect.disabled = false;
}

function renderTree(node) {
  const hasChildren = node.children && node.children.length > 0;
  const attrs = Object.entries(node.attrs || {})
    .map(([k, v]) => ` <span class="text-warning">${escapeHtml(k)}="${escapeHtml(v)}"</span>`)
    .join('');
  const text = node.text
    ? ` <span class="text-success">${escapeHtml(node.text)}</span>`
    : '';
  const inner = hasChildren
    ? `<ul class="ps-4 list-unstyled border-start ms-2" style="border-color:#e0e6ff !important;">${node.children.map(renderTree).join('')}</ul>`
    : '';
  const badge = `<span class="badge bg-label-primary fs-6">${node.tag}</span>`;
  const xpath = escapeHtml(node.xpath);
  const btn = `<button class="btn btn-register btn-outline-primary ms-2" data-xpath="${xpath}" title="이 경로(${xpath}) 전체를 모니터링 등록 — 모든 하위 Unit/Block 수집">등록</button>`;
  if (hasChildren) {
    return `<li class="mb-1">
      <div class="tree-row d-flex align-items-center">
        <details open class="flex-grow-1">
          <summary class="tree-summary py-1" title="${xpath}">${badge}${attrs}${text} <small class="tree-xpath text-muted ms-1">${xpath}</small> ${btn}</summary>
          ${inner}
        </details>
      </div>
    </li>`;
  }
  return `<li class="mb-1">
    <div class="tree-row d-flex align-items-center ps-1">
      <span class="flex-grow-1 py-1" title="${xpath}">${badge}${attrs}${text} <small class="tree-xpath text-muted ms-1">${xpath}</small> ${btn}</span>
    </div>
  </li>`;
}

async function loadFileDetail() {
  const option = fileSelect.selectedOptions[0];
  const fileId = fileSelect.value;
  if (!fileId) return;
  const size = Number(option ? option.dataset.size : 0);
  currentFile = { id: Number(fileId), serverId: Number(serverSelect.value) };

  if (size > LARGE_FILE_LIMIT) {
    treeContainer.innerHTML =
      '<div class="alert alert-warning mb-0">파일이 큽니다(10MB 초과) — raw 탭을 이용하세요.</div>';
  } else {
    treeContainer.innerHTML = '<span class="text-muted">로딩 중...</span>';
    try {
      const tree = await api(`/api/files/${fileId}/tree`);
      treeContainer.innerHTML = `<ul class="tree-root ps-2 list-unstyled">${renderTree(tree)}</ul>`;
    } catch (e) {
      treeContainer.innerHTML = `<div class="alert alert-danger mb-0">${escapeHtml(
        e.message
      )}</div>`;
    }
  }

  rawView.textContent = '로딩 중...';
  try {
    const response = await fetch(`/api/files/${fileId}/raw`);
    if (!response.ok) {
      const detail = await response.json().catch(() => null);
      throw new Error(detail && detail.detail ? detail.detail : `요청 실패 (${response.status})`);
    }
    rawView.textContent = await response.text();
  } catch (e) {
    rawView.textContent = e.message;
  }
}

function openRegisterModal(xpath) {
  if (!currentFile) {
    showToast('먼저 파일을 선택하세요.', 'warning');
    return;
  }
  document.getElementById('reg-xpath').value = xpath;
  document.getElementById('reg-xpath-display').value = xpath;
  // 힌트: 인덱스 없는 경로이므로 해당 태그 전체가 수집됩니다
  document.getElementById('reg-xpath-display').title = '해당 경로의 모든 노드가 수집됩니다 (예: /server/unit → 모든 unit)';
  new bootstrap.Modal(document.getElementById('registerModal')).show();
}

async function saveRegistration() {
  const xpath = document.getElementById('reg-xpath').value;
  const name = document.getElementById('reg-name').value.trim();
  const interval = Number(document.getElementById('reg-interval').value) || 60;
  if (!name) {
    showToast('항목 이름을 입력하세요.', 'warning');
    return;
  }
  try {
    await api('/api/monitors', {
      method: 'POST',
      body: JSON.stringify({
        name,
        server_id: currentFile.serverId,
        xpath,
        interval_seconds: interval,
      }),
    });
    bootstrap.Modal.getInstance(document.getElementById('registerModal')).hide();
    document.getElementById('reg-name').value = '';
    showToast(`모니터링 등록 완료: ${name} → ${xpath} (전체)`);
  } catch (e) {
    showToast(e.message, 'danger');
  }
}

serverSelect.addEventListener('change', loadFiles);
fileSelect.addEventListener('change', loadFileDetail);
treeContainer.addEventListener('click', (event) => {
  const btn = event.target.closest('.btn-register');
  if (btn) {
    event.preventDefault();
    event.stopPropagation();
    openRegisterModal(btn.dataset.xpath);
  }
});
document.getElementById('btn-register-save').addEventListener('click', saveRegistration);
document.getElementById('btn-tree').addEventListener('click', () => {
  if (fileSelect.value) loadFileDetail();
});
document.getElementById('btn-raw').addEventListener('click', () => {
  if (fileSelect.value) loadFileDetail();
});

loadServers().catch((e) => showToast(e.message, 'danger'));
