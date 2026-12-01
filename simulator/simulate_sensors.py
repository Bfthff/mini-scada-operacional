"""
Mini-SCADA — Simulador de RTU / Sensores de Campo e Rastreador Solar PID.

Publica leituras periódicas nos mesmos tópicos MQTT utilizados pelo firmware do
ESP32 (`scada/<ponto>/data`) e recebe comandos PI/PID via `scada/pid/cmd`,
permitindo validar toda a cadeia de aquisição, controle em malha fechada,
alarmes, historiador e IHM sem hardware físico.

Uso:
    python simulator/simulate_sensors.py
    python simulator/simulate_sensors.py --broker localhost --port 1883 --interval 2.0
"""

import argparse
import json
import math
import random
import sys
import time
from datetime import datetime
from pathlib import Path

import paho.mqtt.client as mqtt

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from core.pid import SimuladorRastreadorSolar  # noqa: E402

MQTT_BROKER = "localhost"
MQTT_PORT = 1883
MQTT_TOPICO_PID_CMD = "scada/pid/cmd"
INTERVALO_SEGUNDOS = 2.0

# Cada "ponto" simulado: tópico MQTT, valor base, amplitude de ruído normal
# e probabilidade controlada de gerar um pico fora da faixa (para testar alarmes).
PONTOS = [
    {"topico": "scada/temp_01/data", "base": 25.0, "ruido": 8.0, "chance_pico": 0.12, "pico": 68.0},
    {"topico": "scada/tensao_01/data", "base": 220.0, "ruido": 5.0, "chance_pico": 0.08, "pico": 252.0},
]

sim_solar = SimuladorRastreadorSolar()


def gerar_valor(ponto: dict, t: float) -> float:
    """Gera uma leitura simulada com oscilação senoidal, ruído e picos eventuais."""
    oscilacao = math.sin(t / 20.0) * (ponto["ruido"] / 2)
    ruido = random.uniform(-ponto["ruido"], ponto["ruido"])
    valor = ponto["base"] + oscilacao + ruido

    if random.random() < ponto["chance_pico"]:
        valor = ponto["pico"] + random.uniform(-2, 2)

    return round(valor, 2)


def on_connect(client, userdata, flags, rc) -> None:
    """Assina o tópico de telecomandos PI/PID ao conectar no broker."""
    if rc == 0:
        client.subscribe(MQTT_TOPICO_PID_CMD)
        print(f"[SIMULADOR] Assinando comandos em '{MQTT_TOPICO_PID_CMD}'")


def on_message(client, userdata, msg) -> None:
    """Aplica parâmetros PI/PID ou perturbações recebidas via MQTT."""
    if msg.topic != MQTT_TOPICO_PID_CMD:
        return
    try:
        dados = json.loads(msg.payload.decode())
        estado = sim_solar.configurar(dados)
        print(
            f"[SIMULADOR PID] Comando aplicado: Kp={estado['kp']} Ki={estado['ki']} "
            f"Kd={estado['kd']} modo={estado['modo']} placa={estado['angulo_placa']}°"
        )
    except Exception as exc:
        print(f"[SIMULADOR PID] Erro processando comando: {exc}")


def parse_args() -> argparse.Namespace:
    """Interpreta parâmetros opcionais de linha de comando para conexão e cadência."""
    parser = argparse.ArgumentParser(
        description="Simulador de sensores MQTT e rastreador solar PID (RTU virtual)."
    )
    parser.add_argument(
        "--broker",
        default=MQTT_BROKER,
        help=f"Endereço do broker MQTT (padrão: {MQTT_BROKER})",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=MQTT_PORT,
        help=f"Porta do broker MQTT (padrão: {MQTT_PORT})",
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=INTERVALO_SEGUNDOS,
        help=f"Intervalo entre publicações em segundos (padrão: {INTERVALO_SEGUNDOS})",
    )
    return parser.parse_args()


def main() -> None:
    """Conecta ao broker MQTT e publica leituras contínuas dos pontos simulados."""
    args = parse_args()
    intervalo = max(0.1, args.interval)

    client = mqtt.Client(client_id="simulador_esp32")
    client.on_connect = on_connect
    client.on_message = on_message

    print(f"Conectando ao broker em {args.broker}:{args.port}...")
    client.connect(args.broker, args.port, keepalive=60)
    client.loop_start()
    print(
        "Conectado. Publicando 6 pontos simulados (incluindo rastreador solar PID) a cada "
        f"{intervalo}s (Ctrl+C para parar).\n"
    )

    t = 0.0
    try:
        while True:
            hora = datetime.now().strftime("%H:%M:%S")
            for ponto in PONTOS:
                valor = gerar_valor(ponto, t)
                client.publish(ponto["topico"], str(valor))
                print(f"[{hora}] {ponto['topico']} -> {valor}")

            estado_solar = sim_solar.passo_simulacao(intervalo)
            telemetria_solar = {
                "scada/angulo_sol/data": estado_solar["angulo_sol"],
                "scada/angulo_placa/data": estado_solar["angulo_placa"],
                "scada/potencia_solar/data": estado_solar["potencia_gerada"],
                "scada/erro_pid/data": estado_solar["erro_angular"],
            }
            for topico, valor in telemetria_solar.items():
                client.publish(topico, str(valor))

            print(
                f"[{hora}] solar: sol={estado_solar['angulo_sol']}° "
                f"placa={estado_solar['angulo_placa']}° "
                f"erro={estado_solar['erro_angular']}° "
                f"passos={estado_solar['ultimo_passos']} "
                f"P={estado_solar['potencia_gerada']}W"
            )

            t += intervalo
            time.sleep(intervalo)

    except KeyboardInterrupt:
        print("\nSimulador encerrado.")
    finally:
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    main()
