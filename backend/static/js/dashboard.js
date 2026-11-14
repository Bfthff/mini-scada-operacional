const REFRESH_MS = 3000;
let chart = null;
const pontosConhecidos = new Set();

function formatarUnidade(ponto) {
  if (ponto.includes('temp')) return '°C';
  if (ponto.includes('tensao')) return 'V';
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

document.getElementById('seletor-ponto').addEventListener('change', atualizarGrafico);

async function loop() {
  await atualizarPontos();
  await atualizarGrafico();
}

loop();
setInterval(loop, REFRESH_MS);
