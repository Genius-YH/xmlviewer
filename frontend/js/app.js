/* 공통 유틸리티: API 호출, 토스트, HTML 이스케이프, 시간 포맷 */
'use strict';

async function api(path, options = {}) {
  const opts = { headers: {}, ...options };
  if (opts.body !== undefined && typeof opts.body === 'string') {
    opts.headers['Content-Type'] = 'application/json';
  }
  const response = await fetch(path, opts);
  if (response.status === 204) return null;
  let data = null;
  try {
    data = await response.json();
  } catch (e) {
    data = null;
  }
  if (!response.ok) {
    const detail = data && data.detail ? String(data.detail) : `요청 실패 (${response.status})`;
    throw new Error(detail);
  }
  return data;
}

function escapeHtml(text) {
  const div = document.createElement('div');
  div.textContent = text == null ? '' : String(text);
  return div.innerHTML;
}

function showToast(message, type = 'success') {
  const colors = {
    success: 'bg-success',
    danger: 'bg-danger',
    warning: 'bg-warning text-dark',
    info: 'bg-info text-dark',
  };
  const area = document.getElementById('toast-area');
  if (!area) {
    alert(message);
    return;
  }
  const wrapper = document.createElement('div');
  wrapper.className = 'toast align-items-center border-0 ' + (colors[type] || colors.info);
  wrapper.setAttribute('role', 'alert');
  wrapper.innerHTML =
    '<div class="d-flex"><div class="toast-body">' + escapeHtml(message) +
    '</div><button type="button" class="btn-close btn-close-white me-2 m-auto" data-bs-dismiss="toast"></button></div>';
  if ((colors[type] || '').includes('text-dark')) {
    wrapper.querySelector('.btn-close').classList.remove('btn-close-white');
  }
  area.appendChild(wrapper);
  const toast = new bootstrap.Toast(wrapper, { delay: 4000 });
  toast.show();
  wrapper.addEventListener('hidden.bs.toast', () => wrapper.remove());
}

function fmtTime(iso) {
  if (!iso) return '-';
  const d = new Date(iso);
  if (isNaN(d.getTime())) return '-';
  return d.toLocaleString();
}

function setActiveNav(pageId) {
  document.querySelectorAll('#layout-menu .menu-link[data-page]').forEach((a) => {
    a.closest('.menu-item').classList.toggle('active', a.dataset.page === pageId);
  });
}
