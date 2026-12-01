"""Worker opcional de simulação interna para ambientes PaaS sem RTU externa."""

import math
import random
import threading
import time
import uuid

import paho.mqtt.client as mqtt

from config import MQTT_BROKER, MQTT_PORT, SIMULADOR_INTERVALO
from core.pid import rastreador_solar

PONTOS_SIMULADOS = [
    {"topico": "scada/temp_01/data", "base": 25.0, "ruido": 8.0, "chance_pico": 0.12, "pico": 68.0},
    {"topico": "scada/tensao_01/data", "base": 220.0, "ruido": 5.0, "chance_pico": 0.08, "pico": 252.0},
]


def _gerar_valor(ponto: dict, t: float) -> float:
    """Gera leitura simulada com oscilação senoidal, ruído e picos ocasionais de alarme."""
    oscilacao = math.sin(t / 20.0) * (ponto["ruido"] / 2)
    ruido = random.uniform(-ponto["ruido"], ponto["ruido"])
    valor = ponto["base"] + oscilacao + ruido

    if random.random() < ponto["chance_pico"]:
        valor = ponto["pico"] + random.uniform(-2, 2)

    return round(valor, 2)


def _loop_simulador() -> None:
    """Publica leituras periódicas e telemetria do rastreador solar PID via MQTT."""
    t = 0.0
    intervalo = max(0.5, SIMULADOR_INTERVALO)

    while True:
        client = mqtt.Client(client_id=f"scada_sim_{uuid.uuid4().hex[:8]}")
        try:
            client.connect(MQTT_BROKER, MQTT_PORT, keepalive=60)
            client.loop_start()
            print(
                f"[SIMULADOR] Publicando em {MQTT_BROKER}:{MQTT_PORT} "
                f"a cada {intervalo}s"
            )

            while True:
                for ponto in PONTOS_SIMULADOS:
                    valor = _gerar_valor(ponto, t)
                    info = client.publish(ponto["topico"], str(valor))
                    if info.rc != mqtt.MQTT_ERR_SUCCESS:
                        raise ConnectionError(f"Falha ao publicar (rc={info.rc})")

                estado_solar = rastreador_solar.passo_simulacao(intervalo)
                telemetria_solar = {
                    "scada/angulo_sol/data": estado_solar["angulo_sol"],
                    "scada/angulo_placa/data": estado_solar["angulo_placa"],
                    "scada/potencia_solar/data": estado_solar["potencia_gerada"],
                    "scada/erro_pid/data": estado_solar["erro_angular"],
                }
                for topico, valor in telemetria_solar.items():
                    info = client.publish(topico, str(valor))
                    if info.rc != mqtt.MQTT_ERR_SUCCESS:
                        raise ConnectionError(f"Falha ao publicar (rc={info.rc})")

                t += intervalo
                time.sleep(intervalo)
        except Exception as exc:
            print(f"[SIMULADOR] Erro de conexão ({exc}), reconectando em 3s...")
            time.sleep(3)
        finally:
            try:
                client.loop_stop()
                client.disconnect()
            except Exception:
                pass


def iniciar_worker_simulador() -> threading.Thread:
    """Inicia o simulador embutido em uma thread daemon separada."""
    thread_sim = threading.Thread(
        target=_loop_simulador,
        name="simulator-worker",
        daemon=True,
    )
    thread_sim.start()
    return thread_sim
