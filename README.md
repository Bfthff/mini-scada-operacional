# Mini-SCADA — ESP32 + MQTT + Dashboard

Sistema de supervisão (SCADA simplificado): um ESP32 lê sensores e publica os dados via MQTT, um backend em Python assina esses tópicos, grava o histórico em banco de dados e expõe um dashboard web com leitura em tempo real, alarmes e gráficos.

Este repositório é um **esqueleto funcional pronto para rodar**. A ideia é você entender a arquitetura, rodar com dados simulados primeiro, depois trocar pelo ESP32 físico quando tiver o hardware em mãos.

---

## 1. Arquitetura

```
┌─────────────┐      MQTT (publish)      ┌──────────────┐      ┌──────────────┐
│   ESP32     │ ───────────────────────▶ │  Broker MQTT │ ───▶ │   Backend    │
│ (sensores)  │   tópico: scada/+/data   │  (Mosquitto) │      │ Flask+SQLite │
└─────────────┘                          └──────────────┘      └──────┬───────┘
                                                                       │ HTTP/REST
                                                                       ▼
                                                                ┌──────────────┐
                                                                │  Dashboard   │
                                                                │ (navegador)  │
                                                                └──────────────┘
```

**Por que essa arquitetura é "SCADA de verdade" em miniatura:**
- **Pontos** (points): cada sensor é um "ponto" identificado por tópico MQTT (ex: `scada/temp_01/data`) — é exatamente o conceito de "ponto" que a REIVAX usa para dimensionar licenças.
- **Aquisição**: ESP32 = dispositivo de campo (RTU).
- **Comunicação**: MQTT = protocolo de campo. Na indústria real, normalmente seria Modbus, DNP3 ou IEC 61850 — vale citar isso no README do seu repositório final, mostra que você sabe que MQTT é uma escolha didática, não a única opção.
- **Supervisão**: backend + dashboard = camada SCADA (mestre), que centraliza, armazena e exibe.
- **Alarmes**: thresholds configuráveis que mudam o estado visual do ponto (normal / alarme).

---

## 2. Passo a passo

### Etapa 1 — Ambiente e broker MQTT
Instale o **Mosquitto** (broker MQTT) localmente.
- Linux: `sudo apt install mosquitto mosquitto-clients`
- Windows/Mac: instalador em https://mosquitto.org/download/

Teste com dois terminais:
```bash
mosquitto_sub -h localhost -t "scada/#"
mosquitto_pub -h localhost -t "scada/teste/data" -m "123"
```
Se a mensagem aparecer no terminal que está "ouvindo", o broker está funcionando.

### Etapa 2 — Simulador (rode isso primeiro, sem hardware)
Antes de mexer no ESP32 físico, valide toda a cadeia com o simulador incluso (`simulator/simulate_sensors.py`). Ele se comporta exatamente como o ESP32 vai se comportar: publica leituras periódicas de temperatura e tensão simuladas no broker, com variação realista e picos ocasionais (para gerar alarmes).

### Etapa 3 — Backend (o "mestre" SCADA)
O `backend/app.py`:
- Assina os tópicos MQTT (`scada/#`)
- Grava cada leitura em SQLite (`scada.db`), com timestamp
- Avalia regras de alarme simples (ex: temperatura > 60°C, tensão fora de uma faixa)
- Expõe endpoints REST consumidos pelo dashboard (`/api/pontos`, `/api/historico/<ponto>`)

### Etapa 4 — Dashboard
`backend/templates/index.html`: página única que faz polling nos endpoints REST a cada poucos segundos, mostra os pontos em cards com status (normal/alarme) e um gráfico de histórico por ponto (Chart.js).

### Etapa 5 — Hardware real (quando tiver o ESP32)
Use `firmware/esp32_scada.ino` como base:
- Troque `WIFI_SSID` / `WIFI_PASS` e `MQTT_BROKER` pelos seus dados
- Conecte um sensor real (ex: DHT22 para temperatura) — o código já está estruturado para isso, basta trocar a função `lerTemperatura()` pela leitura real do pino
- Grave o firmware: o ESP32 vai publicar nos mesmos tópicos que o simulador usava, então o backend não precisa mudar nada

### Etapa 6 — Documentar para o repositório
No README final do seu GitHub, inclua:
- Este diagrama de arquitetura (pode redesenhar de forma mais visual)
- Um print ou GIF do dashboard funcionando
- Um parágrafo explicando a analogia com SCADA industrial (pontos, drivers, protocolo de campo)
- Uma observação de que, em ambiente real, o protocolo de campo costuma ser Modbus/DNP3/IEC 61850, e que MQTT foi escolhido aqui por ser leve e adequado a um protótipo IoT — isso demonstra maturidade técnica, não só "fiz funcionar"

---

## 3. O que você vai precisar

**Software (gratuito):**
- Python 3.10+
- Mosquitto (broker MQTT)
- Arduino IDE ou PlatformIO (para gravar o ESP32, quando for usar hardware real)

**Hardware (opcional na primeira fase — comece sem ele):**
- ESP32 (qualquer modelo dev kit)
- Sensor de temperatura DHT22 (barato e fácil de achar) — opcional

**Bibliotecas Python** (já no `requirements.txt`):
- `paho-mqtt`
- `flask`

**Bibliotecas Arduino** (instalar pelo gerenciador de bibliotecas da IDE):
- `PubSubClient` (cliente MQTT)
- `DHT sensor library` (apenas se for usar sensor real)

---

## 4. Como rodar (modo simulado, sem ESP32)

```bash
# Terminal 1 — broker MQTT
mosquitto

# Terminal 2 — backend
cd backend
pip install -r requirements.txt
python app.py

# Terminal 3 — simulador (faz o papel do ESP32)
cd simulator
pip install paho-mqtt
python simulate_sensors.py
```

Depois abra `http://localhost:5000` no navegador.

---

## 5. Ideias de evolução (para destacar ainda mais no repositório)

- Exportar histórico em CSV — dá prática direta com o que a vaga chama de "ferramentas de produtividade baseadas em planilhas"
- Adicionar um segundo tipo de ponto (digital, ligado/desligado) além dos analógicos — mostra que você entende a diferença entre pontos analógicos e digitais, conceito central em SCADA
- Adicionar autenticação básica no dashboard
- Trocar o SQLite por um banco de séries temporais (InfluxDB) — mais avançado, mas impressiona bastante
