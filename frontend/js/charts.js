'use strict';
setActiveNav('charts');

const serverSelect = document.getElementById('chart-server');
const rangeSelect = document.getElementById('range-select');
const container = document.getElementById('charts-container');

async function loadServers() {
  const servers = await api('/api/servers');
  serverSelect.innerHTML =
    '<option value="">-- 서버 선택 --</option>' +
    servers.map((s) => `<option value="${s.id}">${escapeHtml(s.name)}</option>`).join('');
}

function toNumber(value) {
  const n = Number(value);
  return isNaN(n) ? null : n;
}

function renderSeries(batch) {
  container.innerHTML = '';
  const withPoints = batch.monitors.filter((m) => m.points.length > 0);

  if (!withPoints.length) {
    container.innerHTML =
      '<div class="alert alert-info">해당 기간에 수집된 데이터가 없습니다.</div>';
    return;
  }

  for (const monitor of withPoints) {
    const numeric = monitor.points.every((p) => toNumber(p.value) !== null);
    const card = document.createElement('div');
    card.className = 'card mb-4';
    card.innerHTML = `<div class="card-header"><h5 class="mb-0">${escapeHtml(
      monitor.name
    )} <code class="small ms-2">${escapeHtml(monitor.xpath)}</code></h5></div>
      <div class="card-body"><div class="chart-root" style="min-height:260px"></div></div>`;
    container.appendChild(card);

    const options = {
      chart: { type: 'line', height: 260, animations: { enabled: false } },
      series: [
        {
          name: monitor.name,
          data: monitor.points.map((p) => ({
            x: new Date(p.t).getTime(),
            y: numeric ? toNumber(p.value) : 1,
            meta: p.value,
          })),
        },
      ],
      xaxis: { type: 'datetime', labels: { datetimeUTC: false } },
      tooltip: {
        custom: ({ dataPointIndex, w }) => {
          const point = w.globals.initialSeries[0].data[dataPointIndex];
          const raw = point.meta != null ? point.meta : point.y;
          return `<div class="p-2">${new Date(point.x).toLocaleString()}<br><b>${escapeHtml(
            String(raw)
          )}</b></div>`;
        },
      },
      stroke: { curve: 'straight', width: 2 },
    };
    new ApexCharts(card.querySelector('.chart-root'), options).render();
  }
}

async function loadCharts() {
  const serverId = serverSelect.value;
  if (!serverId) return;
  container.innerHTML = '<span class="text-muted">로딩 중...</span>';
  try {
    const batch = await api(
      `/api/servers/${serverId}/monitors/values?hours=${rangeSelect.value}`
    );
    renderSeries(batch);
  } catch (e) {
    container.innerHTML = `<div class="alert alert-danger">${escapeHtml(e.message)}</div>`;
  }
}

serverSelect.addEventListener('change', loadCharts);
rangeSelect.addEventListener('change', loadCharts);

loadServers().catch((e) => showToast(e.message, 'danger'));
