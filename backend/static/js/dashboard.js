const REFRESH_MS = 2000;
let chart = null;
const pontosConhecidos = new Set();

const PRESETS_PID = {
  pid: { kp: 0.30, ki: 0.04, kd: 0.04 },
  pi: { kp: 0.30, ki: 0.04, kd: 0.00 },
  p: { kp: 0.35, ki: 0.00, kd: 0.00 },
  subamortecido: { kp: 1.20, ki: 0.25, kd: 0.00 },
};

function formatarUnidade(ponto) {
  if (ponto.includes('temp')) return '°C';
  if (ponto.includes('tensao')) return 'V';
  if (ponto.includes('angulo') || ponto.includes('erro')) return '°';
  if (ponto.includes('potencia')) return 'W';
  return '';
}

function criarElementoTexto(tag, className, texto) {
  const el = document.createElement(tag);
  if (className) el.className = className;
  if (texto !== undefined) el.textContent = texto;
  return el;
}

function criarCardPonto(p) {
  const unidade = p.unidade || formatarUnidade(p.ponto);
  const status = p.status === 'alarme' ? 'alarme' : 'normal';

  const card = criarElementoTexto('div', `card ${status}`);

  const top = criarElementoTexto('div', 'card-top');
  top.appendChild(criarElementoTexto('div', 'card-name', p.nome));
  top.appendChild(criarElementoTexto('div', `status-led ${status}`));
  card.appendChild(top);

  const leituraWrap = document.createElement('div');
  leituraWrap.appendChild(criarElementoTexto('span', 'card-value', Number(p.valor).toFixed(2)));
  leituraWrap.appendChild(criarElementoTexto('span', 'card-unit', unidade));
  card.appendChild(leituraWrap);

  if (p.limites && p.limites.min !== undefined && p.limites.max !== undefined) {
    const sufixoUnidade = unidade ? ` ${unidade}` : '';
    const textoFaixa = `Faixa: ${p.limites.min}–${p.limites.max}${sufixoUnidade}`;
    card.appendChild(criarElementoTexto('div', 'card-range', textoFaixa));
  }

  const footer = criarElementoTexto('div', 'card-footer');
  footer.appendChild(criarElementoTexto('span', '', p.ponto));

  const metaDireita = document.createElement('span');
  metaDireita.appendChild(criarElementoTexto('span', `badge ${status}`, status));
  metaDireita.appendChild(document.createTextNode(`\u00A0${p.atualizado_em}`));
  footer.appendChild(metaDireita);

  card.appendChild(footer);
  return card;
}

function atualizarDiagramaSolar(estado) {
  const cx = 210;
  const cy = 175;
  const raioSol = 130;
  const raioNormal = 72;

  const radSol = (estado.angulo_sol * Math.PI) / 180;
  const sunX = cx - raioSol * Math.cos(radSol);
  const sunY = cy - raioSol * Math.sin(radSol);

  const radPlaca = (estado.angulo_placa * Math.PI) / 180;
  const normX = cx - raioNormal * Math.cos(radPlaca);
  const normY = cy - raioNormal * Math.sin(radPlaca);
  const rotacaoSvg = estado.angulo_placa - 90;

  document.getElementById('svg-sol').setAttribute('transform', `translate(${sunX.toFixed(1)}, ${sunY.toFixed(1)})`);
  const raioEl = document.getElementById('svg-raio-sol');
  raioEl.setAttribute('x2', sunX.toFixed(1));
  raioEl.setAttribute('y2', sunY.toFixed(1));

  const normEl = document.getElementById('svg-normal-placa');
  normEl.setAttribute('x2', normX.toFixed(1));
  normEl.setAttribute('y2', normY.toFixed(1));

  document.getElementById('svg-placa-grupo').setAttribute('transform', `rotate(${rotacaoSvg.toFixed(1)}, ${cx}, ${cy})`);

  document.getElementById('pid-badge-modo').textContent =
    `${estado.modo_controlador} · ${estado.modo.toUpperCase()}`;
  document.getElementById('pid-val-sol').textContent = `${Number(estado.angulo_sol).toFixed(1)}°`;
  document.getElementById('pid-val-placa').textContent = `${Number(estado.angulo_placa).toFixed(1)}°`;
  document.getElementById('pid-val-erro').textContent =
    `${Number(estado.erro_angular).toFixed(2)}° (${estado.ultimo_passos >= 0 ? '+' : ''}${estado.ultimo_passos} passos)`;
  document.getElementById('pid-val-potencia').textContent =
    `${Number(estado.potencia_gerada).toFixed(1)} W (fixa: ${Number(estado.potencia_fixa).toFixed(1)} W)`;

  const setIfIdle = (id, val) => {
    const el = document.getElementById(id);
    if (document.activeElement !== el) el.value = val;
  };

  setIfIdle('slider-kp', estado.kp);
  document.getElementById('label-kp').textContent = Number(estado.kp).toFixed(2);
  setIfIdle('slider-ki', estado.ki);
  document.getElementById('label-ki').textContent = Number(estado.ki).toFixed(2);
  setIfIdle('slider-kd', estado.kd);
  document.getElementById('label-kd').textContent = Number(estado.kd).toFixed(2);

  setIfIdle('select-pid-modo', estado.modo);
  document.getElementById('chk-sol-auto').checked = Boolean(estado.sol_auto);
  setIfIdle('slider-sol', Math.round(estado.angulo_sol));
  document.getElementById('label-sol').textContent = `${Math.round(estado.angulo_sol)}°`;
  setIfIdle('slider-setpoint-manual', Math.round(estado.setpoint_manual));
  document.getElementById('label-setpoint-manual').textContent = `${Math.round(estado.setpoint_manual)}°`;
  document.getElementById('grupo-setpoint-manual').classList.toggle('hidden', estado.modo !== 'manual');
}

async function enviarComandoPid(payload) {
  try {
    const resp = await fetch('/api/pid', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!resp.ok) return;
    const estado = await resp.json();
    atualizarDiagramaSolar(estado);
  } catch (e) {
    // erro tratado no ciclo de polling
  }
}

async function atualizarEstadoPid() {
  try {
    const resp = await fetch('/api/pid');
    if (!resp.ok) return;
    const estado = await resp.json();
    atualizarDiagramaSolar(estado);
  } catch (e) {
    // erro tratado em atualizarPontos
  }
}

async function atualizarPontos() {
  try {
    const resp = await fetch('/api/pontos');
    const pontos = await resp.json();

    document.getElementById('status-conexao').textContent =
      pontos.length > 0 ? `${pontos.length} ponto(s) ativo(s)` : 'aguardando dados...';

    if (pontos.length === 0) return;

    const grid = document.getElementById('grid-pontos');
    grid.innerHTML = '';

    pontos.forEach(p => {
      grid.appendChild(criarCardPonto(p));

      if (!pontosConhecidos.has(p.ponto)) {
        pontosConhecidos.add(p.ponto);
        const opt = document.createElement('option');
        opt.value = p.ponto;
        opt.textContent = p.nome;
        document.getElementById('seletor-ponto').appendChild(opt);
      }
    });
  } catch (e) {
    document.getElementById('status-conexao').textContent = 'erro ao conectar ao backend';
  }
}

async function atualizarGrafico() {
  const select = document.getElementById('seletor-ponto');
  const ponto = select.value;
  if (!ponto) return;

  const resp = await fetch(`/api/historico/${encodeURIComponent(ponto)}`);
  const dados = await resp.json();

  const labels = dados.map(d => d.timestamp.split('T')[1]?.slice(0, 8) || '');
  const valores = dados.map(d => d.valor);

  const ctx = document.getElementById('grafico-historico').getContext('2d');

  if (chart) {
    chart.data.labels = labels;
    chart.data.datasets[0].label = ponto;
    chart.data.datasets[0].data = valores;
    chart.update();
    return;
  }

  chart = new Chart(ctx, {
    type: 'line',
    data: {
      labels: labels,
      datasets: [{
        label: ponto,
        data: valores,
        borderColor: '#00D9A0',
        backgroundColor: 'rgba(0, 217, 160, 0.08)',
        borderWidth: 2,
        pointRadius: 0,
        tension: 0.3,
        fill: true,
      }]
    },
    options: {
      responsive: true,
      animation: false,
      plugins: { legend: { display: false } },
      scales: {
        x: { ticks: { color: '#6B7785', font: { family: 'IBM Plex Mono', size: 10 } }, grid: { color: '#161D26' } },
        y: { ticks: { color: '#6B7785', font: { family: 'IBM Plex Mono', size: 10 } }, grid: { color: '#161D26' } },
      }
    }
  });
}

function registrarEventosPid() {
  document.querySelectorAll('[data-preset]').forEach(btn => {
    btn.addEventListener('click', () => {
      const preset = PRESETS_PID[btn.dataset.preset];
      if (preset) enviarComandoPid(preset);
    });
  });

  ['kp', 'ki', 'kd'].forEach(param => {
    const slider = document.getElementById(`slider-${param}`);
    slider.addEventListener('input', () => {
      document.getElementById(`label-${param}`).textContent = Number(slider.value).toFixed(2);
    });
    slider.addEventListener('change', () => {
      enviarComandoPid({ [param]: Number(slider.value) });
    });
  });

  document.getElementById('select-pid-modo').addEventListener('change', e => {
    enviarComandoPid({ modo: e.target.value });
  });

  document.getElementById('chk-sol-auto').addEventListener('change', e => {
    enviarComandoPid({ sol_auto: e.target.checked });
  });

  const sliderSol = document.getElementById('slider-sol');
  sliderSol.addEventListener('input', () => {
    document.getElementById('label-sol').textContent = `${sliderSol.value}°`;
  });
  sliderSol.addEventListener('change', () => {
    enviarComandoPid({ sol_auto: false, angulo_sol_manual: Number(sliderSol.value) });
  });

  const sliderManual = document.getElementById('slider-setpoint-manual');
  sliderManual.addEventListener('input', () => {
    document.getElementById('label-setpoint-manual').textContent = `${sliderManual.value}°`;
  });
  sliderManual.addEventListener('change', () => {
    enviarComandoPid({ modo: 'manual', setpoint_manual: Number(sliderManual.value) });
  });

  document.getElementById('btn-perturbacao').addEventListener('click', () => {
    enviarComandoPid({ perturbacao: 15.0 });
  });

  document.getElementById('btn-reset-pid').addEventListener('click', () => {
    enviarComandoPid({ resetar: true });
  });
}

document.getElementById('seletor-ponto').addEventListener('change', atualizarGrafico);
registrarEventosPid();

async function loop() {
  await Promise.all([atualizarPontos(), atualizarEstadoPid()]);
  await atualizarGrafico();
}

loop();
setInterval(loop, REFRESH_MS);
