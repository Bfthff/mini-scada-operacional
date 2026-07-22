"""
Mini-SCADA — Simulador de sensores
------------------------------------
Faz exatamente o que o ESP32 vai fazer: publica leituras periódicas
nos mesmos tópicos MQTT. Use isso para validar todo o resto do sistema
(backend + dashboard) antes de ter o hardware físico em mãos.

Uso:
    pip install paho-mqtt
    python simulate_sensors.py
"""

import time
import random
import math
from datetime import datetime

import paho.mqtt.client as mqtt

MQTT_BROKER = "localhost"
MQTT_PORT = 1883
INTERVALO_SEGUNDOS = 0.1

# Cada "ponto" simulado: nome do tópico, valor base, amplitude de ruído normal,
# e probabilidade de gerar um pico fora da faixa (para testar alarmes).
PONTOS = [
    {"topico": "scada/temp_01/data", "base": 25.0, "ruido": 8.0, "chance_pico": 0.9, "pico": 100.0},
    {"topico": "scada/tensao_01/data", "base": 220.0, "ruido": 5.0, "chance_pico": 0.05, "pico": 260.0},
]


def gerar_valor(ponto, t):
    # leve oscilação senoidal para parecer mais realista, + ruído aleatório
    oscilacao = math.sin(t / 20.0) * (ponto["ruido"] / 2)
    ruido = random.uniform(-ponto["ruido"], ponto["ruido"])
    valor = ponto["base"] + oscilacao + ruido

    if random.random() < ponto["chance_pico"]:
        valor = ponto["pico"] + random.uniform(-2, 2)

    return round(valor, 2)


def main():
    client = mqtt.Client(client_id="simulador_esp32")
    print(f"Conectando ao broker em {MQTT_BROKER}:{MQTT_PORT}...")
    client.connect(MQTT_BROKER, MQTT_PORT, keepalive=60)
    client.loop_start()
    print("Conectado. Publicando leituras simuladas a cada "
          f"{INTERVALO_SEGUNDOS}s (Ctrl+C para parar).\n")

    t = 0
    try:
        while True:
            for ponto in PONTOS:
                valor = gerar_valor(ponto, t)
                client.publish(ponto["topico"], str(valor))
                hora = datetime.now().strftime("%H:%M:%S")
                print(f"[{hora}] {ponto['topico']} -> {valor}")

            t += INTERVALO_SEGUNDOS
            time.sleep(INTERVALO_SEGUNDOS)

    except KeyboardInterrupt:
        print("\nSimulador encerrado.")
    finally:
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    main()
