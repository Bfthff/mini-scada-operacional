const REFRESH_MS = 3000;
const HISTORICO_LIMITE = 50;
const ALARM_LOG_LIMITE = 8;
const PRELOAD_AMOSTRAS = 20;

const CATALOGO_PONTOS = {
  temp_01: {
    ponto: 'temp_01',
    nome: 'Temperatura — Painel 01',
    unidade: '°C',
    tipo: 'analogico',
    limites: { min: 10.0, max: 60.0 },
    base: 25.0,
    ruido: 8.0,
    chance_pico: 0.12,
    pico: 68.0,
  },
  tensao_01: {
    ponto: 'tensao_01',
    nome: 'Tensão — Linha 01',
    unidade: 'V',
    tipo: 'analogico',
    limites: { min: 200.0, max: 240.0 },
    base: 220.0,
    ruido: 5.0,
    chance_pico: 0.08,
    pico: 252.0,
  },
};

const estadoPontos = {};
const historicoPontos = {
  temp_01: [],
  tensao_01: [],
};
const logAlarmes = [];

let chart = null;
let pausado = false;
let tempoSimulado = 0;

function formatarHora(dateObj) {
  return dateObj.toTimeString().slice(0, 8);
}

function avaliarAlarme(pontoId, valor) {
  const cfg = CATALOGO_PONTOS[pontoId];
  if (!cfg || !cfg.limites) return 'normal';
  if (valor < cfg.limites.min || valor > cfg.limites.max) return 'alarme';
  return 'normal';
}

function gerarValor(cfg, t, forcarPico = false) {
  const oscilacao = Math.sin(t / 20.0) * (cfg.ruido / 2.0);
  const ruido = (Math.random() * 2 - 1) * cfg.ruido;
  let valor = cfg.base + oscilacao + ruido;

  if (forcarPico || Math.random() < cfg.chance_pico) {
    valor = cfg.pico + (Math.random() * 4 - 2);
  }

  return Number(valor.toFixed(2));
}

function criarElementoTexto(tag, className, texto) {
  const el = document.createElement(tag);
  if (className) el.className = className;
  if (texto !== undefined) el.textContent = texto;
  return el;
}

function registrarLeitura(pontoId, valor, timestampDate) {
  const cfg = CATALOGO_PONTOS[pontoId];
  const status = avaliarAlarme(pontoId, valor);
  const hora = formatarHora(timestampDate);

  estadoPontos[pontoId] = {
    ponto: cfg.ponto,
    nome: cfg.nome,
    unidade: cfg.unidade,
    tipo: cfg.tipo,
    valor: valor,
    status: status,
    limites: cfg.limites,
    atualizado_em: hora,
  };

  const serie = historicoPontos[pontoId];
  serie.push({ valor: valor, hora: hora });
  if (serie.length > HISTORICO_LIMITE) {
    serie.shift();
  }

  if (status === 'alarme') {
    logAlarmes.unshift({
      ponto: cfg.ponto,
      nome: cfg.nome,
      valor: valor,
      unidade: cfg.unidade,
      limites: cfg.limites,
      hora: hora,
    });
    if (logAlarmes.length > ALARM_LOG_LIMITE) {
      logAlarmes.pop();
    }
  }
}

function criarCardPonto(p) {
  const status = p.status === 'alarme' ? 'alarme' : 'normal';
  const card = criarElementoTexto('div', `card ${status}`);

  const top = criarElementoTexto('div', 'card-top');
  top.appendChild(criarElementoTexto('div', 'card-name', p.nome));
  top.appendChild(criarElementoTexto('div', `status-led ${status}`));
  card.appendChild(top);

  const leituraWrap = document.createElement('div');
  leituraWrap.appendChild(criarElementoTexto('span', 'card-value', Number(p.valor).toFixed(2)));
  leituraWrap.appendChild(criarElementoTexto('span', 'card-unit', p.unidade));
  card.appendChild(leituraWrap);

  if (p.limites) {
    const textoFaixa = `Faixa: ${p.limites.min}–${p.limites.max} ${p.unidade}`;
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

function renderizarPontos() {
  const pontos = Object.values(estadoPontos);
  const grid = document.getElementById('grid-pontos');
  grid.innerHTML = '';

  pontos.forEach(p => {
    grid.appendChild(criarCardPonto(p));
  });

  const statusText = pausado
    ? `${pontos.length} ponto(s) · aquisição pausada`
    : `${pontos.length} ponto(s) ativo(s)`;
  document.getElementById('status-conexao').textContent = statusText;
}

function renderizarGrafico() {
  const select = document.getElementById('seletor-ponto');
  const pontoId = select.value;
  if (!pontoId || !historicoPontos[pontoId]) return;

  const dados = historicoPontos[pontoId];
  const labels = dados.map(d => d.hora);
  const valores = dados.map(d => d.valor);

  const ctx = document.getElementById('grafico-historico').getContext('2d');

  if (chart) {
    chart.data.labels = labels;
    chart.data.datasets[0].label = pontoId;
    chart.data.datasets[0].data = valores;
    chart.update();
    return;
  }

  chart = new Chart(ctx, {
    type: 'line',
    data: {
      labels: labels,
      datasets: [{
        label: pontoId,
        data: valores,
        borderColor: '#00D9A0',
        backgroundColor: 'rgba(0, 217, 160, 0.08)',
        borderWidth: 2,
        pointRadius: 0,
        tension: 0.3,
        fill: true,
      }],
    },
    options: {
      responsive: true,
      animation: false,
      plugins: { legend: { display: false } },
      scales: {
        x: {
          ticks: { color: '#6B7785', font: { family: 'IBM Plex Mono', size: 10 } },
          grid: { color: '#161D26' },
        },
        y: {
          ticks: { color: '#6B7785', font: { family: 'IBM Plex Mono', size: 10 } },
          grid: { color: '#161D26' },
        },
      },
    },
  });
}

function renderizarLogAlarmes() {
  const lista = document.getElementById('lista-alarmes');
  lista.innerHTML = '';

  if (logAlarmes.length === 0) {
    lista.appendChild(
      criarElementoTexto(
        'li',
        'alarm-log-empty',
        'Nenhum alarme registrado nesta sessão. Clique em "Simular Alarme" ou aguarde um pico.'
      )
    );
    return;
  }

  logAlarmes.forEach(item => {
    const li = criarElementoTexto('li', 'alarm-log-item');
    const desc = `[ALARME] ${item.nome} (${item.ponto}): ${item.valor.toFixed(2)} ${item.unidade} — fora de ${item.limites.min}–${item.limites.max} ${item.unidade}`;
    li.appendChild(criarElementoTexto('span', '', desc));
    li.appendChild(criarElementoTexto('span', '', item.hora));
    lista.appendChild(li);
  });
}

function inicializarSeletor() {
  const select = document.getElementById('seletor-ponto');
  Object.values(CATALOGO_PONTOS).forEach(cfg => {
    const opt = document.createElement('option');
    opt.value = cfg.ponto;
    opt.textContent = cfg.nome;
    select.appendChild(opt);
  });
}

function preCarregarHistorico() {
  const agoraMs = Date.now();
  for (let i = 0; i < PRELOAD_AMOSTRAS; i += 1) {
    const ts = new Date(agoraMs - (PRELOAD_AMOSTRAS - 1 - i) * REFRESH_MS);
    Object.values(CATALOGO_PONTOS).forEach(cfg => {
      const valor = gerarValor(cfg, tempoSimulado, false);
      registrarLeitura(cfg.ponto, valor, ts);
    });
    tempoSimulado += REFRESH_MS / 1000;
  }
}

function executarCicloAquisicao() {
  if (pausado) return;
  const agora = new Date();
  Object.values(CATALOGO_PONTOS).forEach(cfg => {
    const valor = gerarValor(cfg, tempoSimulado, false);
    registrarLeitura(cfg.ponto, valor, agora);
  });
  tempoSimulado += REFRESH_MS / 1000;

  renderizarPontos();
  renderizarGrafico();
  renderizarLogAlarmes();
}

function simularAlarmeAgora() {
  const select = document.getElementById('seletor-ponto');
  const pontoId = select.value || 'temp_01';
  const cfg = CATALOGO_PONTOS[pontoId];
  if (!cfg) return;

  const valorPico = gerarValor(cfg, tempoSimulado, true);
  registrarLeitura(pontoId, valorPico, new Date());

  renderizarPontos();
  renderizarGrafico();
  renderizarLogAlarmes();
}

function alternarPausa() {
  pausado = !pausado;
  const btn = document.getElementById('btn-pausar');
  const dot = document.getElementById('pulse-dot');
  btn.textContent = pausado ? 'Retomar' : 'Pausar';
  dot.classList.toggle('paused', pausado);
  renderizarPontos();
}

document.getElementById('seletor-ponto').addEventListener('change', renderizarGrafico);
document.getElementById('btn-simular-alarme').addEventListener('click', simularAlarmeAgora);
document.getElementById('btn-pausar').addEventListener('click', alternarPausa);

inicializarSeletor();
preCarregarHistorico();
renderizarPontos();
renderizarGrafico();
renderizarLogAlarmes();
setInterval(executarCicloAquisicao, REFRESH_MS);
