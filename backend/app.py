"""
Mini-SCADA — Backend
------------------------------------
Assina os tópicos MQTT publicados pelo ESP32 (ou pelo simulador),
grava o histórico em SQLite, avalia regras de alarme simples
e expõe endpoints REST consumidos pelo dashboard.

Uso:
    pip install -r requirements.txt
    python app.py
"""

import sqlite3
import threading
import time
from datetime import datetime, timedelta

import paho.mqtt.client as mqtt
from flask import Flask, jsonify, render_template

# ---------- CONFIGURAÇÃO ----------
MQTT_BROKER = "localhost"
MQTT_PORT = 1883
MQTT_TOPICO_BASE = "scada/#"
DB_PATH = "scada.db"

# Regras de alarme: { sufixo_do_topico: (limite_minimo, limite_maximo) }
REGRAS_ALARME = {
    "temp_01": (10.0, 60.0),
    "tensao_01": (200.0, 240.0),
}

# Nomes amigáveis para exibir no dashboard
NOMES_PONTOS = {
    "temp_01": "Temperatura — Painel 01",
    "tensao_01": "Tensão — Linha 01",
}

app = Flask(__name__)

# Cache em memória do último valor de cada ponto (evita bater no banco a cada request)
estado_pontos = {}
lock = threading.Lock()


# ---------- BANCO DE DADOS ----------
def init_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS leituras (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ponto TEXT NOT NULL,
            valor REAL NOT NULL,
            timestamp TEXT NOT NULL
        )
    """)
    conn.commit()
    conn.close()


def salvar_leitura(ponto, valor):
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        "INSERT INTO leituras (ponto, valor, timestamp) VALUES (?, ?, ?)",
        (ponto, valor, datetime.now().isoformat()),
    )
    conn.commit()
    conn.close()


def buscar_historico(ponto, limite=50):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.execute(
        "SELECT valor, timestamp FROM leituras WHERE ponto = ? "
        "ORDER BY id DESC LIMIT ?",
        (ponto, limite),
    )
    linhas = cur.fetchall()
    conn.close()
    # devolve em ordem cronológica (mais antigo primeiro) para o gráfico
    return [{"valor": v, "timestamp": ts} for v, ts in reversed(linhas)]


# ---------- AVALIAÇÃO DE ALARME ----------
def avaliar_alarme(ponto, valor):
    limites = REGRAS_ALARME.get(ponto)
    if not limites:
        return "normal"
    minimo, maximo = limites
    if valor < minimo or valor > maximo:
        return "alarme"
    return "normal"


# ---------- MQTT ----------
def on_connect(client, userdata, flags, rc):
    print(f"[MQTT] Conectado ao broker (rc={rc}), assinando '{MQTT_TOPICO_BASE}'")
    client.subscribe(MQTT_TOPICO_BASE)


def on_message(client, userdata, msg):
    try:
        # tópico esperado: scada/<ponto>/data
        partes = msg.topic.split("/")
        if len(partes) != 3:
            return
        ponto = partes[1]
        valor = float(msg.payload.decode())

        status = avaliar_alarme(ponto, valor)

        with lock:
            estado_pontos[ponto] = {
                "ponto": ponto,
                "nome": NOMES_PONTOS.get(ponto, ponto),
                "valor": valor,
                "status": status,
                "atualizado_em": datetime.now().strftime("%H:%M:%S"),
            }

        salvar_leitura(ponto, valor)

        if status == "alarme":
            print(f"[ALARME] {ponto} = {valor}")

    except Exception as e:
        print(f"[MQTT] Erro processando mensagem: {e}")


def iniciar_mqtt():
    client = mqtt.Client(client_id="scada_backend")
    client.on_connect = on_connect
    client.on_message = on_message

    while True:
        try:
            client.connect(MQTT_BROKER, MQTT_PORT, keepalive=60)
            client.loop_forever()
        except Exception as e:
            print(f"[MQTT] Falha ao conectar ({e}), tentando novamente em 3s...")
            time.sleep(3)


# ---------- ROTAS ----------
@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/pontos")
def api_pontos():
    with lock:
        return jsonify(list(estado_pontos.values()))


@app.route("/api/historico/<ponto>")
def api_historico(ponto):
    return jsonify(buscar_historico(ponto))


if __name__ == "__main__":
    init_db()

    thread_mqtt = threading.Thread(target=iniciar_mqtt, daemon=True)
    thread_mqtt.start()

    app.run(host="0.0.0.0", port=5000, debug=True, use_reloader=False)
