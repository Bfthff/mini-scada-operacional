# Mini-SCADA — Sistema de Supervisão, Telemetria e Alarmes

Sistema SCADA (*Supervisory Control and Data Acquisition*) em escala didática e modular para aquisição de telemetria em campo via **MQTT**, avaliação de **alarmes operacionais**, armazenamento em **historiador de séries temporais (SQLite)** e supervisão em tempo real por meio de uma **IHM Web (Interface Homem-Máquina)**.

O projeto suporta dois modos intercambiáveis na camada de campo (RTU): um **simulador de sensores em Python** para desenvolvimento e validação ponta a ponta sem hardware, e um **firmware para ESP32** pronto para integração com sensores físicos.

> - **Site Público (GitHub Pages — 100% gratuito e permanente):** https://bfthff.github.io/mini-scada-operacional/
> - **Backend Live com MQTT + Flask (Railway):** https://mini-scada-web-production.up.railway.app

---

## 1. O que o sistema faz

1. **Aquisição de Telemetria (`scada/<ponto>/data`)**: Dispositivos de campo (ESP32 ou simulador) publicam leituras periódicas de **6 pontos** (`temp_01`, `tensao_01`, `angulo_sol`, `angulo_placa`, `potencia_solar` e `erro_pid`) em tópicos MQTT padronizados.
2. **Controle PI/PID em Malha Fechada (Rastreador Solar)**: O controlador discreto (`backend/core/pid.py` e `esp32_scada.ino`) calcula a velocidade angular para um motor de passo NEMA 17 (`0,45°/passo`, `15°–165°`), ajustando o ângulo de ataque da placa fotovoltaica à posição do Sol e maximizando a potência gerada pela Lei do Cosseno de Lambert.
3. **Processamento e Supervisão em Tempo Real**: Um driver MQTT em *background* consome `scada/#`, atualiza o estado em memória e encaminha telecomandos em `scada/pid/cmd`.
4. **Motor de Alarmes**: Cada leitura é comparada contra limites operacionais (`min`, `max`) configurados no catálogo de pontos (`temp_01`: `10.0–60.0 °C`; `tensao_01`: `200.0–240.0 V`; `erro_pid`: `-10.0–10.0 °`, entre outros), classificando o ponto como `normal` ou `alarme`.
5. **Historiador (*Historian*)**: Todas as leituras são persistidas com timestamp ISO-8601 no banco SQLite (`scada.db`), indexadas por ponto e ordem de chegada para consulta de séries temporais.
6. **IHM Web Sinótica**: Painel web em modo escuro industrial com diagrama SVG animado do rastreador solar, controles de sintonia `Kp`/`Ki`/`Kd`, simulação de perturbação (vento), cards de status em tempo real e gráficos históricos via Chart.js.

---

## 2. Arquitetura do Sistema

### Fluxo de Dados

```mermaid
flowchart LR
    subgraph Campo ["Camada de Campo (RTU)"]
        ESP["ESP32<br/>(esp32_scada.ino)"]
        SIM["Simulador Python<br/>(simulate_sensors.py)"]
    end

    subgraph Transporte ["Transporte Pub/Sub"]
        BROKER["Broker MQTT<br/>(Mosquitto :1883)<br/>tópico: scada/+/data"]
    end

    subgraph SCADA ["Servidor SCADA (backend/)"]
        MQTT["Driver MQTT<br/>(infrastructure/mqtt_client.py)"]
        ALARM["Motor de Alarmes<br/>(core/alarms.py)"]
        CAT["Catálogo de Pontos<br/>(config.py)"]
        STATE["Cache Tempo Real<br/>(core/state.py)"]
        HIST["Historiador SQLite<br/>(infrastructure/historian.py)"]
        API["API REST + IHM<br/>(api/routes.py)"]
    end

    subgraph Operacao ["Operação"]
        IHM["Dashboard Web<br/>(Navegador :5000)"]
    end

    ESP -->|publish| BROKER
    SIM -->|publish| BROKER
    BROKER -->|subscribe| MQTT
    MQTT --> ALARM
    CAT --> ALARM
    CAT --> STATE
    MQTT --> STATE
    ALARM --> STATE
    MQTT --> HIST
    STATE -->|GET /api/pontos| API
    HIST -->|GET /api/historico/ponto| API
    CAT -->|GET /api/catalogo| API
    API -->|HTTP/JSON| IHM
```

Visão simplificada em ASCII:

```text
┌───────────────────────────┐       MQTT publish       ┌─────────────────┐
│ ESP32 ou Simulador Python │ ───────────────────────▶ │ Broker Mosquitto│
│   (scada/<ponto>/data)    │                          │   (TCP :1883)   │
└───────────────────────────┘                          └────────┬────────┘
                                                                │ subscribe (scada/#)
                                                                ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                       Servidor SCADA (Flask + Python)                   │
│                                                                         │
│   Driver MQTT ──▶ Motor de Alarmes ──▶ Cache em Memória (Estado Atual)  │
│        │                                        │                       │
│        ▼                                        ▼                       │
│   Historiador SQLite (Séries Temporais) ──▶ API REST & IHM Web (:5000)  │
└─────────────────────────────────────────────────────────────────────────┘
```

### Estrutura de Diretórios

```text
mini-scada/
├── .gitignore
├── Procfile                          # Comando de inicialização WSGI (Railway / PaaS)
├── README.md
├── render.yaml                       # Blueprint de deploy automático no Render
├── requirements.txt                  # Dependências Python do projeto
├── run.py                            # Orquestrador para rodar toda a pilha em 1 terminal
├── backend/
│   ├── app.py                        # Ponto de entrada (Application Factory e bootstrap MQTT)
│   ├── config.py                     # Configurações de ambiente e Catálogo de Pontos (Tag Database)
│   ├── requirements.txt              # Dependências Python do backend
│   ├── wsgi.py                       # Entrypoint WSGI para produção (Gunicorn)
│   ├── core/                         # Camada de Domínio SCADA
│   │   ├── __init__.py
│   │   ├── alarms.py                 # Motor de avaliação de regras de alarme (limites min/max)
│   │   ├── pid.py                    # Controlador PI/PID discreto e simulador solar (motor de passo)
│   │   └── state.py                  # Cache thread-safe do estado atual dos pontos
│   ├── infrastructure/               # Camada de Infraestrutura (Persistência e Rede)
│   │   ├── __init__.py
│   │   ├── historian.py              # Repositório SQLite de séries temporais (Historian)
│   │   ├── mqtt_client.py            # Driver de aquisição MQTT em background (Subscriber)
│   │   └── simulator_worker.py       # Simulador interno opcional para deploy em nuvem
│   ├── api/                          # Camada de Exposição HTTP / REST
│   │   ├── __init__.py
│   │   └── routes.py                 # Blueprint Flask das rotas da IHM e endpoints REST
│   ├── static/                       # Ativos estáticos da Interface Homem-Máquina (IHM)
│   │   ├── css/
│   │   │   └── dashboard.css         # Estilos visuais do painel sinótico
│   │   └── js/
│   │       └── dashboard.js          # Cliente JS (polling REST, cards e Chart.js)
│   └── templates/
│       └── index.html                # Template HTML da IHM Web
├── simulator/
│   └── simulate_sensors.py           # Simulador de RTU/sensores de campo via MQTT (com CLI)
├── docs/                             # Versão estática pública para GitHub Pages
│   ├── .nojekyll
│   ├── index.html
│   ├── css/dashboard.css
│   └── js/dashboard.js
└── firmware/
    └── esp32_scada/
        └── esp32_scada.ino           # Firmware Arduino/ESP32 (RTU física)
```

---

## 3. Decisões de Arquitetura e Paralelo com SCADA Industrial

A divisão em camadas (`config`, `core`, `infrastructure`, `api`, `static`/`templates`) foi estruturada para refletir os componentes clássicos de uma estação mestre SCADA, mantendo baixo acoplamento e facilidade de evolução:

### 3.1. Catálogo Centralizado de Pontos (*Tag Database*)
Em sistemas SCADA industriais, cada grandeza física monitorada é modelada como um **Ponto** (*Tag*). Em vez de espalhar nomes amigáveis, unidades de engenharia e limites de alarme entre backend e frontend, o arquivo `backend/config.py` centraliza essas definições em `CATALOGO_PONTOS` (`temp_01`, `tensao_01`).
- Caso um dispositivo passe a publicar um ponto ainda não catalogado em `scada/<novo_ponto>/data`, a função `obter_metadados_ponto` aplica um *fallback* seguro (inferindo unidade quando aplicável e mantendo limites desabilitados), permitindo descoberta dinâmica sem interromper a supervisão.

### 3.2. Desacoplamento na Aquisição: MQTT vs. Protocolos Industriais
O transporte entre o campo e o servidor mestre utiliza **MQTT** sobre TCP/IP com modelo *Publish/Subscribe* via Mosquitto.
- **Por que MQTT aqui:** é leve, requer pouca memória no microcontrolador ESP32, desacopla produtores (RTUs) de consumidores (SCADA) e acelera a prototipação IoT.
- **Paralelo industrial:** em plantas industriais, subestações e sistemas de energia elétrica reais, a camada de aquisição costuma operar com protocolos determinísticos e padronizados para telecontrole, como **Modbus RTU/TCP**, **DNP3**, **IEC 61850** ou **OPC UA**. Como o driver de aquisição está isolado em `backend/infrastructure/mqtt_client.py`, a introdução de um novo protocolo de campo não exige alterações nas camadas de domínio (`core/`) ou de API (`api/`).

### 3.3. Separação entre Estado em Tempo Real e Historiador (*Historian*)
O servidor separa explicitamente o **estado atual** da planta do **histórico de séries temporais**:
- **Cache em Tempo Real (`core/state.py`):** a classe `EstadoTempoReal` mantém o último *snapshot* de cada ponto em memória, protegido por `threading.Lock()`. O endpoint `/api/pontos` (consultado pela IHM a cada 3 segundos) lê exclusivamente desse cache, evitando consultas repetitivas ao banco em disco.
- **Historiador (`infrastructure/historian.py`):** o SQLite armazena todas as leituras recebidas para análise de tendências (`/api/historico/<ponto>`), utilizando o índice composto `idx_leituras_ponto_id (ponto, id DESC)` para manter as consultas das últimas leituras rápidas mesmo com crescimento da tabela. Em uma evolução para alta vazão, esta camada pode ser trocada por um banco específico de séries temporais (como InfluxDB ou TimescaleDB) preservando os contratos da API.

### 3.4. Concorrência no Backend (Worker MQTT + Servidor HTTP)
O loop de rede do cliente `paho-mqtt` (`iniciar_mqtt`, com reconexão automática a cada 3 segundos) roda em uma *thread daemon* dedicada (`iniciar_worker_mqtt`), separada do servidor WSGI/HTTP do Flask. Isso garante que a ingestão de telemetria e a geração de logs de alarme continuem operando continuamente independentemente de requisições HTTP na IHM, e que o `use_reloader=False` no `app.py` impeça a inicialização duplicada da conexão MQTT em modo debug.

### 3.5. Intercambialidade Simulador / Hardware (*Virtual RTU*)
Tanto `simulator/simulate_sensors.py` quanto `firmware/esp32_scada/esp32_scada.ino` respeitam exatamente o mesmo contrato de tópicos (`scada/<ponto>/data` para telemetria e `scada/pid/cmd` para telecomandos PI/PID em JSON). Isso permite validar regras de alarme, sintonia de controle, persistência e visualização web antes do comissionamento do hardware físico.

### 3.6. Controle PI/PID do Rastreador Solar (`core/pid.py`)
- **Atuador (Motor de Passo):** modelado para NEMA 17 com microstepping 1/4 (`0,45°/passo`), limites mecânicos entre `15°` e `165°`, velocidade máxima de `18 °/s` e banda morta (*deadband*) de `0,45°` (1 micropasso) para eliminar vibração em regime permanente.
- **Malha de Controle:** controlador discreto com ganhos ajustáveis em tempo real (`Kp = 0.30`, `Ki = 0.04`, `Kd = 0.04`, operando como **PI** quando `Kd = 0`) e anti-windup condicional no integrador.
- **Modelo Fotovoltaico:** calcula a potência gerada pela Lei do Cosseno de Lambert (`P = 500 W * irradiância * cos(θ_sol - θ_placa)`) comparando continuamente contra uma placa fixa a `90°`.

### 3.7. Desacoplamento da IHM Web
HTML (`templates/index.html`), estilos (`static/css/dashboard.css`) e lógica de cliente (`static/js/dashboard.js`) são mantidos em arquivos separados, consumindo metadados e comandos diretamente dos endpoints REST.

---

## 4. API REST e Configuração

### Endpoints Disponíveis

| Método | Rota | Descrição |
| :--- | :--- | :--- |
| `GET` | `/` | Entrega a interface web da IHM (`index.html`). |
| `GET` | `/api/pontos` | Lista o último estado conhecido em memória de todos os pontos recebidos (valor, unidade, limites, status e horário). |
| `GET` | `/api/historico/<ponto>` | Retorna a série temporal em ordem cronológica. Aceita query param `?limite=N` (padrão `50`, máximo `500`). |
| `GET` | `/api/catalogo` | Retorna os metadados configurados em `CATALOGO_PONTOS`. |
| `GET` | `/api/pid` | Retorna o estado completo do rastreador solar (ganhos `Kp`/`Ki`/`Kd`, ângulos, passos, erro e potência). |
| `POST` | `/api/pid` | Atualiza ganhos PI/PID, modo (`auto`/`manual`), posição solar ou aplica perturbação, publicando em `scada/pid/cmd`. |

### Variáveis de Ambiente (Backend)

| Variável | Padrão | Descrição |
| :--- | :--- | :--- |
| `MQTT_BROKER` | `localhost` | Endereço do broker MQTT (local ou em nuvem) |
| `MQTT_PORT` | `1883` | Porta TCP do broker MQTT |
| `MQTT_TOPICO_BASE` | `scada/#` | Tópico assinado pelo driver MQTT |
| `MQTT_TOPICO_PID_CMD` | `scada/pid/cmd` | Tópico de telecomando PI/PID publicado pelo servidor |
| `MQTT_CLIENT_ID` | `scada_backend_<hex>` | Identificador único do cliente MQTT do servidor |
| `SCADA_DB_PATH` | `backend/scada.db` | Caminho do arquivo SQLite do historiador |
| `FLASK_HOST` | `0.0.0.0` | Interface de escuta do servidor HTTP |
| `PORT` / `FLASK_PORT` | `5000` | Porta HTTP do servidor (`PORT` tem prioridade em PaaS) |
| `FLASK_DEBUG` | `true` | Ativa modo debug do Flask (`true`/`false`) |
| `SIMULADOR_INTERNO` | `false` | Inicia o simulador embutido no backend (`true`/`false`) |
| `SIMULADOR_INTERVALO` | `2.0` | Intervalo em segundos do simulador interno |

---

## 5. Como Executar

### Pré-requisitos
- **Python 3.10+**
- **Mosquitto** (Broker MQTT) instalado e ativo na porta `1883`
- *(Opcional, apenas para hardware físico)* **Arduino IDE** ou **PlatformIO** com as bibliotecas `PubSubClient` e `DHT sensor library`

### Modo Simulado (sem hardware ESP32)

1. **Instale as dependências Python** (a partir da raiz do repositório):
   ```bash
   pip install -r requirements.txt
   ```

2. **Execução unificada (1 único terminal — recomendado):**
   ```bash
   python run.py
   ```
   O script [run.py](run.py) detecta se o **Mosquitto** já está escutando na porta `1883` (iniciando-o automaticamente caso necessário), sobe o **simulador de sensores** em segundo plano e inicia o **servidor SCADA** em `http://localhost:5000`. Ao pressionar `Ctrl+C`, todos os processos são encerrados juntos.

   Opções úteis:
   ```bash
   python run.py --interval 1.0   # Altera a cadência do simulador para 1 segundo
   python run.py --no-sim         # Sobe apenas broker + backend (para usar com ESP32 físico)
   ```

3. **Execução manual em terminais separados (opcional):**
   Caso prefira acompanhar os logs de cada serviço isoladamente, execute em 3 terminais a partir da raiz:
   ```bash
   # Terminal 1 — Broker MQTT
   mosquitto

   # Terminal 2 — Servidor SCADA
   python backend/app.py

   # Terminal 3 — Simulador de sensores (RTU Virtual)
   python simulator/simulate_sensors.py --broker localhost --port 1883 --interval 2.0
   ```

4. **Acesse a IHM Web:**
   Abra `http://localhost:5000` no navegador.

### Uso com Hardware Real (ESP32)

1. Abra [esp32_scada.ino](firmware/esp32_scada/esp32_scada.ino) na Arduino IDE.
2. Ajuste `WIFI_SSID`, `WIFI_PASS` e `MQTT_BROKER` (IP da máquina onde o Mosquitto está rodando, ou o endereço do broker em nuvem).
3. Caso utilize um sensor físico (como o DHT22), descomente o bloco de configuração do sensor e substitua o corpo de `lerTemperatura()` / `lerTensao()` pela leitura real dos pinos.
4. Grave o firmware no ESP32 e mantenha o broker MQTT e o backend em execução.

---

## 6. Deploy em Nuvem 24/7 (Render / Railway)

Para disponibilizar o painel em uma URL pública (`https://...`) sem depender do seu computador ligado, o projeto já inclui suporte a produção com **Gunicorn** ([wsgi.py](backend/wsgi.py), [Procfile](Procfile) e [render.yaml](render.yaml)).

**Ambiente em produção (Railway):** https://mini-scada-web-production.up.railway.app

### Como funciona na nuvem
- **Servidor único multi-thread (`--workers 1 --threads 4`):** o Gunicorn executa **1 processo worker** com múltiplas threads HTTP para que todas as requisições compartilhem o mesmo cache em memória (`estado_scada`) e mantenham apenas uma assinatura MQTT por instância.
- **Broker MQTT em nuvem:** o servidor conecta em um broker acessível pela internet (como `broker.hivemq.com` ou uma instância privada no HiveMQ Cloud).
- **Simulador interno opcional (`SIMULADOR_INTERNO=true`):** quando ativado, o próprio backend dispara o `simulator_worker` em segundo plano para manter o dashboard recebendo dados contínuos mesmo sem ESP32 conectado.

> **Dica para produção com ESP32 real:** ao usar um broker público compartilhado como `broker.hivemq.com`, recomenda-se personalizar `MQTT_TOPICO_BASE` (ou migrar para um broker privado gratuito como o HiveMQ Cloud) e ajustar o mesmo tópico/broker no firmware `esp32_scada.ino` para evitar interferência de terceiros.

### Opção A — Deploy no Render (via Blueprint `render.yaml`)
1. Envie as alterações do repositório para o seu GitHub.
2. No painel do **Render** (`https://dashboard.render.com`), clique em **New + → Blueprint**.
3. Conecte o repositório `mini-scada`: o Render detectará automaticamente o arquivo [render.yaml](render.yaml) já configurado com `MQTT_BROKER=broker.hivemq.com` e `SIMULADOR_INTERNO=true`.
4. Clique em **Apply** para publicar e aguarde a URL pública `https://<seu-app>.onrender.com`.

### Opção B — Deploy no Railway (via `Procfile`)
1. No painel do **Railway** (`https://railway.com`), crie um novo projeto a partir do repositório no GitHub (o Railway usará o [Procfile](Procfile) automaticamente).
2. Configure as seguintes variáveis de ambiente no serviço:
   - `MQTT_BROKER=broker.hivemq.com`
   - `MQTT_PORT=1883`
   - `SIMULADOR_INTERNO=true`
   - `SIMULADOR_INTERVALO=3.0`
   - `FLASK_DEBUG=false`
3. Gere o domínio público em **Settings → Networking → Generate Domain**.

### Opção C — Demonstração Estática Gratuita (GitHub Pages em `docs/`)
Para acesso público permanente sem custo de servidor nem expiração de créditos, a pasta [docs/](docs/) contém uma versão estática da IHM Web com RTU simulada no navegador (`temp_01` e `tensao_01` a cada 3 s, motor de alarmes, gráfico histórico e simulação manual de picos):
1. No repositório do GitHub, acesse **Settings → Pages**.
2. Em **Build and deployment**, selecione **Deploy from a branch**, branch `main` e pasta `/docs`.
3. Acesse a URL pública gerada: https://bfthff.github.io/mini-scada-operacional/
