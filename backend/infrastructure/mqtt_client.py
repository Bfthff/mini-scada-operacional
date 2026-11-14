"""Driver de aquisição MQTT em background (Subscriber) do Mini-SCADA."""

import threading
import time

import paho.mqtt.client as mqtt

from config import MQTT_BROKER, MQTT_CLIENT_ID, MQTT_PORT, MQTT_TOPICO_BASE
from core.alarms import avaliar_alarme
from core.state import estado_scada
from infrastructure.historian import salvar_leitura


def on_connect(client, userdata, flags, rc) -> None:
    """Callback disparado ao estabelecer conexão com o broker MQTT."""
    print(f"[MQTT] Conectado ao broker (rc={rc}), assinando '{MQTT_TOPICO_BASE}'")
    client.subscribe(MQTT_TOPICO_BASE)


def on_message(client, userdata, msg) -> None:
    """Processa mensagens no formato scada/<ponto>/data, avalia alarmes e persiste histórico."""
    try:
        partes = msg.topic.split("/")
        if len(partes) != 3 or partes[0] != "scada" or partes[2] != "data" or not partes[1]:
            return

        ponto = partes[1]
        valor = float(msg.payload.decode())
        status = avaliar_alarme(ponto, valor)

        estado_scada.atualizar_ponto(ponto, valor, status)
        salvar_leitura(ponto, valor)

        if status == "alarme":
            print(f"[ALARME] {ponto} = {valor}")

    except Exception as exc:
        print(f"[MQTT] Erro processando mensagem: {exc}")


def iniciar_mqtt() -> None:
    """Mantém o loop de conexão MQTT resiliente com reconexão automática."""
    client = mqtt.Client(client_id=MQTT_CLIENT_ID)
    client.on_connect = on_connect
    client.on_message = on_message

    while True:
        try:
            client.connect(MQTT_BROKER, MQTT_PORT, keepalive=60)
            client.loop_forever()
        except Exception as exc:
            print(f"[MQTT] Falha ao conectar ({exc}), tentando novamente em 3s...")
            time.sleep(3)


def iniciar_worker_mqtt() -> threading.Thread:
    """Inicia o driver MQTT em uma thread daemon separada do servidor HTTP."""
    thread_mqtt = threading.Thread(
        target=iniciar_mqtt,
        name="mqtt-worker",
        daemon=True,
    )
    thread_mqtt.start()
    return thread_mqtt
