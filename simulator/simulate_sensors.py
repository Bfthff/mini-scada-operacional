"""
Mini-SCADA — Simulador de RTU / Sensores de Campo.

Publica leituras periódicas nos mesmos tópicos MQTT utilizados pelo firmware do
ESP32 (`scada/<ponto>/data`), permitindo validar toda a cadeia de aquisição,
alarmes, historiador e IHM sem necessidade de hardware físico.

Uso:
    python simulate_sensors.py
    python simulate_sensors.py --broker localhost --port 1883 --interval 2.0
"""

import argparse
import math
import random
import time
from datetime import datetime

import paho.mqtt.client as mqtt

MQTT_BROKER = "localhost"
MQTT_PORT = 1883
INTERVALO_SEGUNDOS = 2.0

# Cada "ponto" simulado: tópico MQTT, valor base, amplitude de ruído normal
# e probabilidade controlada de gerar um pico fora da faixa (para testar alarmes).
PONTOS = [
    {"topico": "scada/temp_01/data", "base": 25.0, "ruido": 8.0, "chance_pico": 0.12, "pico": 68.0},
    {"topico": "scada/tensao_01/data", "base": 220.0, "ruido": 5.0, "chance_pico": 0.08, "pico": 252.0},
]


def gerar_valor(ponto: dict, t: float) -> float:
    """Gera uma leitura simulada com oscilação senoidal, ruído e picos eventuais."""
    oscilacao = math.sin(t / 20.0) * (ponto["ruido"] / 2)
    ruido = random.uniform(-ponto["ruido"], ponto["ruido"])
    valor = ponto["base"] + oscilacao + ruido

    if random.random() < ponto["chance_pico"]:
        valor = ponto["pico"] + random.uniform(-2, 2)

    return round(valor, 2)


def parse_args() -> argparse.Namespace:
    """Interpreta parâmetros opcionais de linha de comando para conexão e cadência."""
    parser = argparse.ArgumentParser(
        description="Simulador de sensores MQTT (RTU virtual) para o Mini-SCADA."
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
    print(f"Conectando ao broker em {args.broker}:{args.port}...")
    client.connect(args.broker, args.port, keepalive=60)
    client.loop_start()
    print(
        "Conectado. Publicando leituras simuladas a cada "
        f"{intervalo}s (Ctrl+C para parar).\n"
    )

    t = 0.0
    try:
        while True:
            for ponto in PONTOS:
                valor = gerar_valor(ponto, t)
                client.publish(ponto["topico"], str(valor))
                hora = datetime.now().strftime("%H:%M:%S")
                print(f"[{hora}] {ponto['topico']} -> {valor}")

            t += intervalo
            time.sleep(intervalo)

    except KeyboardInterrupt:
        print("\nSimulador encerrado.")
    finally:
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    main()
