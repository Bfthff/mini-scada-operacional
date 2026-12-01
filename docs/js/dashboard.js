const SIM_TICK_MS = 500;
const AMBIENTE_DIVISOR = 6; // 6 * 500ms = 3s para temperatura e tensão
const HISTORICO_LIMITE = 50;
const ALARM_LOG_LIMITE = 8;
const PRELOAD_AMOSTRAS = 25;

const GRAUS_POR_PASSO = 0.45;
const ANGULO_MIN = 15.0;
const ANGULO_MAX = 165.0;
const VEL_ANGULAR_MAX = 18.0;
const DEADBAND_GRAUS = 0.45;
const LIMITE_INTEGRAL = 25.0;
const POTENCIA_NOMINAL_W = 500.0;
const VEL_SOL_GRAUS_S = 1.2;

const PRESETS_PID = {
  pid: { kp: 0.30, ki: 0.04, kd: 0.04 },
  pi: { kp: 0.30, ki: 0.04, kd: 0.00 },
  p: { kp: 0.35, ki: 0.00, kd: 0.00 },
  subamortecido: { kp: 1.20, ki: 0.25, kd: 0.00 },
};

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
  angulo_sol: {
    ponto: 'angulo_sol',
    nome: 'Ângulo do Sol — Setpoint',
    unidade: '°',
    tipo: 'analogico',
    limites: { min: 15.0, max: 165.0 },
  },
  angulo_placa: {
    ponto: 'angulo_placa',
    nome: 'Ângulo da Placa — Motor de Passo',
    unidade: '°',
    tipo: 'analogico',
    limites: { min: 15.0, max: 165.0 },
  },
  potencia_solar: {
    ponto: 'potencia_solar',
    nome: 'Potência Solar Gerada',
    unidade: 'W',
    tipo: 'analogico',
    limites: { min: 50.0, max: 550.0 },
  },
  erro_pid: {
    ponto: 'erro_pid',
    nome: 'Erro Angular PID',
    unidade: '°',
    tipo: 'analogico',
    limites: { min: -10.0, max: 10.0 },
  },
};

const estadoPontos = {};
const historicoPontos = {
  temp_01: [],
  tensao_01: [],
  angulo_sol: [],
  angulo_placa: [],
  potencia_solar: [],
  erro_pid: [],
};
const logAlarmes = [];

const pidState = {
  kp: 0.30,
  ki: 0.04,
  kd: 0.04,
  integral: 0.0,
  erroAnterior: null,
  modo: 'auto',
  solAuto: true,
  anguloSol: 45.0,
  anguloSolManual: 45.0,
  direcaoSol: 1.0,
  setpointManual: 90.0,
  anguloPlaca: 90.0,
  ultimoPassos: 0,
  passosTotais: 0,
  erroAngular: -45.0,
  potenciaGerada: 0.0,
  potenciaFixa: 0.0,
};

let chart = null;
let pausado = false;
let tempoSimulado = 0;
let tickContador = 0;

function clamp(valor, minimo, maximo) {
  return Math.max(minimo, Math.min(maximo, valor));
}

function formatarHora(dateObj) {
  return dateObj.toTimeString().slice(0, 8);
}

function avaliarAlarme(pontoId, valor) {
  const cfg = CATALOGO_PONTOS[pontoId];
  if (!cfg || !cfg.limites) return 'normal';
  if (valor < cfg.limites.min || valor > cfg.limites.max) return 'alarme';
  return 'normal';
}

function gerarValorAmbiente(cfg, t, forcarPico = false) {
  const oscilacao = Math.sin(t / 20.0) * (cfg.ruido / 2.0);
  const ruido = (Math.random() * 2 - 1) * cfg.ruido;
  let valor = cfg.base + oscilacao + ruido;

  if (forcarPico || Math.random() < cfg.chance_pico) {
    valor = cfg.pico + (Math.random() * 4 - 2);
  }

  return Number(valor.toFixed(2));
}

function calcularPID(setpoint, medicao, dt) {
  if (dt <= 0) return 0.0;
  const erro = setpoint - medicao;
  if (Math.abs(erro) <= DEADBAND_GRAUS) {
    pidState.erroAnterior = erro;
    return 0.0;
  }

  const p = pidState.kp * erro;
  const d = pidState.erroAnterior === null ? 0.0 : pidState.kd * ((erro - pidState.erroAnterior) / dt);
  pidState.erroAnterior = erro;

  const integralCandidata = clamp(pidState.integral + erro * dt, -LIMITE_INTEGRAL, LIMITE_INTEGRAL);
  const saidaCandidata = p + (pidState.ki * integralCandidata) + d;

  if (Math.abs(saidaCandidata) <= VEL_ANGULAR_MAX || (erro * saidaCandidata) < 0) {
    pidState.integral = integralCandidata;
  }

  const saida = p + (pidState.ki * pidState.integral) + d;
  return clamp(saida, -VEL_ANGULAR_MAX, VEL_ANGULAR_MAX);
}

function recalcularEnergiaSolar() {
  const setpoint = pidState.modo === 'manual' ? pidState.setpointManual : pidState.anguloSol;
  pidState.erroAngular = Number((setpoint - pidState.anguloPlaca).toFixed(2));

  const radSol = (pidState.anguloSol * Math.PI) / 180;
  const radDiff = ((pidState.anguloSol - pidState.anguloPlaca) * Math.PI) / 180;
  const radFixa = ((pidState.anguloSol - 90.0) * Math.PI) / 180;

  const irradiancia = Math.max(0.25, Math.sin(radSol));
  const fatorAtaque = Math.max(0.0, Math.cos(radDiff));
  const fatorFixa = Math.max(0.0, Math.cos(radFixa));

  pidState.potenciaGerada = Number((POTENCIA_NOMINAL_W * irradiancia * fatorAtaque).toFixed(2));
  pidState.potenciaFixa = Number((POTENCIA_NOMINAL_W * irradiancia * fatorFixa).toFixed(2));
}

function passoRastreadorSolar(dt) {
  if (pidState.solAuto) {
    pidState.anguloSol += pidState.direcaoSol * VEL_SOL_GRAUS_S * dt;
    if (pidState.anguloSol >= ANGULO_MAX) {
      pidState.anguloSol = ANGULO_MAX;
      pidState.direcaoSol = -1.0;
    } else if (pidState.anguloSol <= ANGULO_MIN) {
      pidState.anguloSol = ANGULO_MIN;
      pidState.direcaoSol = 1.0;
    }
    pidState.anguloSol = Number(pidState.anguloSol.toFixed(2));
    pidState.anguloSolManual = pidState.anguloSol;
  } else {
    pidState.anguloSol = Number(clamp(pidState.anguloSolManual, ANGULO_MIN, ANGULO_MAX).toFixed(2));
  }

  const setpoint = pidState.modo === 'manual' ? pidState.setpointManual : pidState.anguloSol;
  const comandoVel = calcularPID(setpoint, pidState.anguloPlaca, dt);

  const maxDelta = VEL_ANGULAR_MAX * dt;
  const delta = clamp(comandoVel * dt, -maxDelta, maxDelta);
  const passos = Math.round(delta / GRAUS_POR_PASSO);

  const novoAngulo = clamp(pidState.anguloPlaca + passos * GRAUS_POR_PASSO, ANGULO_MIN, ANGULO_MAX);
  const passosEfetivos = Math.round((novoAngulo - pidState.anguloPlaca) / GRAUS_POR_PASSO);

  pidState.anguloPlaca = Number((pidState.anguloPlaca + passosEfetivos * GRAUS_POR_PASSO).toFixed(2));
  pidState.ultimoPassos = passosEfetivos;
  pidState.passosTotais += Math.abs(passosEfetivos);

  recalcularEnergiaSolar();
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

function renderizarDiagramaSolar() {
  const cx = 210;
  const cy = 175;
  const raioSol = 130;
  const raioNormal = 72;

  const radSol = (pidState.anguloSol * Math.PI) / 180;
  const sunX = cx - raioSol * Math.cos(radSol);
  const sunY = cy - raioSol * Math.sin(radSol);

  const radPlaca = (pidState.anguloPlaca * Math.PI) / 180;
  const normX = cx - raioNormal * Math.cos(radPlaca);
  const normY = cy - raioNormal * Math.sin(radPlaca);
  const rotacaoSvg = pidState.anguloPlaca - 90;

  document.getElementById('svg-sol').setAttribute('transform', `translate(${sunX.toFixed(1)}, ${sunY.toFixed(1)})`);
  const raioEl = document.getElementById('svg-raio-sol');
  raioEl.setAttribute('x2', sunX.toFixed(1));
  raioEl.setAttribute('y2', sunY.toFixed(1));

  const normEl = document.getElementById('svg-normal-placa');
  normEl.setAttribute('x2', normX.toFixed(1));
  normEl.setAttribute('y2', normY.toFixed(1));

  document.getElementById('svg-placa-grupo').setAttribute('transform', `rotate(${rotacaoSvg.toFixed(1)}, ${cx}, ${cy})`);

  const tipoControlador = pidState.kd === 0 ? 'PI' : 'PID';
  document.getElementById('pid-badge-modo').textContent = `${tipoControlador} · ${pidState.modo.toUpperCase()}`;
  document.getElementById('pid-val-sol').textContent = `${pidState.anguloSol.toFixed(1)}°`;
  document.getElementById('pid-val-placa').textContent = `${pidState.anguloPlaca.toFixed(1)}°`;
  document.getElementById('pid-val-erro').textContent =
    `${pidState.erroAngular.toFixed(2)}° (${pidState.ultimoPassos >= 0 ? '+' : ''}${pidState.ultimoPassos} passos)`;
  document.getElementById('pid-val-potencia').textContent =
    `${pidState.potenciaGerada.toFixed(1)} W (fixa: ${pidState.potenciaFixa.toFixed(1)} W)`;

  const setIfIdle = (id, val) => {
    const el = document.getElementById(id);
    if (document.activeElement !== el) el.value = val;
  };

  setIfIdle('slider-kp', pidState.kp);
  document.getElementById('label-kp').textContent = pidState.kp.toFixed(2);
  setIfIdle('slider-ki', pidState.ki);
  document.getElementById('label-ki').textContent = pidState.ki.toFixed(2);
  setIfIdle('slider-kd', pidState.kd);
  document.getElementById('label-kd').textContent = pidState.kd.toFixed(2);

  setIfIdle('select-pid-modo', pidState.modo);
  document.getElementById('chk-sol-auto').checked = pidState.solAuto;
  setIfIdle('slider-sol', Math.round(pidState.anguloSol));
  document.getElementById('label-sol').textContent = `${Math.round(pidState.anguloSol)}°`;
  setIfIdle('slider-setpoint-manual', Math.round(pidState.setpointManual));
  document.getElementById('label-setpoint-manual').textContent = `${Math.round(pidState.setpointManual)}°`;
  document.getElementById('grupo-setpoint-manual').classList.toggle('hidden', pidState.modo !== 'manual');
}

function renderizarGrafico() {
  const select = document.getElementById('seletor-ponto');
  const pontoId = select.value;
  if (!pontoId || !historicoPontos[pontoId]) return;

  const dados = historicoPontos[pontoId];
  const labels = dados.map(d => d.hora);
  const valores = dados.map(d => d.valor);

  const datasets = [{
    label: CATALOGO_PONTOS[pontoId].nome,
    data: valores,
    borderColor: '#00D9A0',
    backgroundColor: 'rgba(0, 217, 160, 0.08)',
    borderWidth: 2,
    pointRadius: 0,
    tension: 0.3,
    fill: true,
  }];

  if (pontoId === 'angulo_placa') {
    datasets.push({
      label: 'Setpoint (Sol)',
      data: historicoPontos.angulo_sol.map(d => d.valor),
      borderColor: '#FFC84B',
      borderDash: [5, 4],
      borderWidth: 1.5,
      pointRadius: 0,
      tension: 0.3,
      fill: false,
    });
  }

  const ctx = document.getElementById('grafico-historico').getContext('2d');

  if (chart) {
    chart.data.labels = labels;
    chart.data.datasets = datasets;
    chart.update();
    return;
  }

  chart = new Chart(ctx, {
    type: 'line',
    data: {
      labels: labels,
      datasets: datasets,
    },
    options: {
      responsive: true,
      animation: false,
      plugins: {
        legend: {
          display: true,
          labels: { color: '#6B7785', font: { family: 'IBM Plex Mono', size: 10 } },
        },
      },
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
        'Nenhum alarme registrado nesta sessão. Clique em "Simular Alarme" ou "Perturbação".'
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
  select.value = 'angulo_placa';
}

function registrarTelemetriaSolar(timestampDate) {
  registrarLeitura('angulo_sol', pidState.anguloSol, timestampDate);
  registrarLeitura('angulo_placa', pidState.anguloPlaca, timestampDate);
  registrarLeitura('potencia_solar', pidState.potenciaGerada, timestampDate);
  registrarLeitura('erro_pid', pidState.erroAngular, timestampDate);
}

function preCarregarHistorico() {
  const agoraMs = Date.now();
  const dt = SIM_TICK_MS / 1000;
  for (let i = 0; i < PRELOAD_AMOSTRAS; i += 1) {
    const ts = new Date(agoraMs - (PRELOAD_AMOSTRAS - 1 - i) * SIM_TICK_MS);
    if (i % AMBIENTE_DIVISOR === 0) {
      registrarLeitura('temp_01', gerarValorAmbiente(CATALOGO_PONTOS.temp_01, tempoSimulado, false), ts);
      registrarLeitura('tensao_01', gerarValorAmbiente(CATALOGO_PONTOS.tensao_01, tempoSimulado, false), ts);
    }
    passoRastreadorSolar(dt);
    registrarTelemetriaSolar(ts);
    tempoSimulado += dt;
  }
}

function executarCicloAquisicao() {
  if (pausado) return;
  const agora = new Date();
  const dt = SIM_TICK_MS / 1000;
  tickContador += 1;

  if (tickContador % AMBIENTE_DIVISOR === 0) {
    registrarLeitura('temp_01', gerarValorAmbiente(CATALOGO_PONTOS.temp_01, tempoSimulado, false), agora);
    registrarLeitura('tensao_01', gerarValorAmbiente(CATALOGO_PONTOS.tensao_01, tempoSimulado, false), agora);
  }

  passoRastreadorSolar(dt);
  registrarTelemetriaSolar(agora);
  tempoSimulado += dt;

  renderizarPontos();
  renderizarDiagramaSolar();
  renderizarGrafico();
  renderizarLogAlarmes();
}

function simularAlarmeAgora() {
  const select = document.getElementById('seletor-ponto');
  const pontoId = select.value || 'temp_01';
  const cfg = CATALOGO_PONTOS[pontoId];
  if (!cfg) return;

  if (pontoId === 'temp_01' || pontoId === 'tensao_01') {
    const valorPico = gerarValorAmbiente(cfg, tempoSimulado, true);
    registrarLeitura(pontoId, valorPico, new Date());
  } else {
    aplicarPerturbacao(18.0);
    return;
  }

  renderizarPontos();
  renderizarGrafico();
  renderizarLogAlarmes();
}

function aplicarPerturbacao(deltaGraus) {
  let delta = deltaGraus;
  if (pidState.anguloPlaca + delta > ANGULO_MAX) delta = -Math.abs(delta);
  if (pidState.anguloPlaca + delta < ANGULO_MIN) delta = Math.abs(delta);

  pidState.anguloPlaca = Number(clamp(pidState.anguloPlaca + delta, ANGULO_MIN, ANGULO_MAX).toFixed(2));
  recalcularEnergiaSolar();
  registrarTelemetriaSolar(new Date());

  renderizarPontos();
  renderizarDiagramaSolar();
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

function registrarEventosPid() {
  document.querySelectorAll('[data-preset]').forEach(btn => {
    btn.addEventListener('click', () => {
      const preset = PRESETS_PID[btn.dataset.preset];
      if (!preset) return;
      pidState.kp = preset.kp;
      pidState.ki = preset.ki;
      pidState.kd = preset.kd;
      if (pidState.ki === 0) pidState.integral = 0;
      renderizarDiagramaSolar();
    });
  });

  ['kp', 'ki', 'kd'].forEach(param => {
    const slider = document.getElementById(`slider-${param}`);
    slider.addEventListener('input', () => {
      pidState[param] = Number(slider.value);
      if (param === 'ki' && pidState.ki === 0) pidState.integral = 0;
      renderizarDiagramaSolar();
    });
  });

  document.getElementById('select-pid-modo').addEventListener('change', e => {
    pidState.modo = e.target.value;
    recalcularEnergiaSolar();
    renderizarDiagramaSolar();
  });

  document.getElementById('chk-sol-auto').addEventListener('change', e => {
    pidState.solAuto = e.target.checked;
    renderizarDiagramaSolar();
  });

  document.getElementById('slider-sol').addEventListener('input', e => {
    pidState.solAuto = false;
    pidState.anguloSolManual = Number(e.target.value);
    pidState.anguloSol = pidState.anguloSolManual;
    recalcularEnergiaSolar();
    renderizarDiagramaSolar();
  });

  document.getElementById('slider-setpoint-manual').addEventListener('input', e => {
    pidState.modo = 'manual';
    pidState.setpointManual = Number(e.target.value);
    recalcularEnergiaSolar();
    renderizarDiagramaSolar();
  });

  document.getElementById('btn-perturbacao').addEventListener('click', () => {
    aplicarPerturbacao(15.0);
  });

  document.getElementById('btn-reset-pid').addEventListener('click', () => {
    pidState.integral = 0.0;
    pidState.erroAnterior = null;
    renderizarDiagramaSolar();
  });
}

document.getElementById('seletor-ponto').addEventListener('change', renderizarGrafico);
document.getElementById('btn-simular-alarme').addEventListener('click', simularAlarmeAgora);
document.getElementById('btn-pausar').addEventListener('click', alternarPausa);
registrarEventosPid();

inicializarSeletor();
preCarregarHistorico();
renderizarPontos();
renderizarDiagramaSolar();
renderizarGrafico();
renderizarLogAlarmes();
setInterval(executarCicloAquisicao, SIM_TICK_MS);
