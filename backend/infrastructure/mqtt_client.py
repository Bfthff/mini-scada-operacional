"""Driver de aquisição e telecomando MQTT em background do Mini-SCADA."""

import json
import threading
import time

import paho.mqtt.client as mqtt

from config import (
    MQTT_BROKER,
    MQTT_CLIENT_ID,
    MQTT_PORT,
    MQTT_TOPICO_BASE,
    MQTT_TOPICO_PID_CMD,
    SIMULADOR_INTERNO,
)
from core.alarms import avaliar_alarme
from core.pid import rastreador_solar
from core.state import estado_scada
from infrastructure.historian import salvar_leitura

_client_lock = threading.Lock()
_mqtt_client: mqtt.Client | None = None
_mqtt_conectado = False


def on_connect(client, userdata, flags, rc) -> None:
    """Callback disparado ao estabelecer conexão com o broker MQTT."""
    global _mqtt_conectado
    with _client_lock:
        _mqtt_conectado = rc == 0
    print(f"[MQTT] Conectado ao broker (rc={rc}), assinando '{MQTT_TOPICO_BASE}'")
    client.subscribe(MQTT_TOPICO_BASE)


def on_disconnect(client, userdata, rc) -> None:
    """Callback disparado ao desconectar do broker MQTT."""
    global _mqtt_conectado
    with _client_lock:
        _mqtt_conectado = False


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

        if not SIMULADOR_INTERNO and ponto in (
            "angulo_sol",
            "angulo_placa",
            "potencia_solar",
            "erro_pid",
        ):
            rastreador_solar.sincronizar_telemetria(ponto, valor)

        if status == "alarme":
            print(f"[ALARME] {ponto} = {valor}")

    except Exception as exc:
        print(f"[MQTT] Erro processando mensagem: {exc}")


def publicar_comando_pid(payload: dict) -> bool:
    """Publica parâmetros ou comandos de controle PI/PID no tópico de telecomando MQTT."""
    with _client_lock:
        client = _mqtt_client
        conectado = _mqtt_conectado

    if client is None or not conectado:
        return False

    try:
        info = client.publish(MQTT_TOPICO_PID_CMD, json.dumps(payload))
        return info.rc == mqtt.MQTT_ERR_SUCCESS
    except Exception as exc:
        print(f"[MQTT] Erro publicando comando PID: {exc}")
        return False


def iniciar_mqtt() -> None:
    """Mantém o loop de conexão MQTT resiliente com reconexão automática."""
    global _mqtt_client, _mqtt_conectado
    client = mqtt.Client(client_id=MQTT_CLIENT_ID)
    client.on_connect = on_connect
    client.on_disconnect = on_disconnect
    client.on_message = on_message

    with _client_lock:
        _mqtt_client = client

    while True:
        try:
            client.connect(MQTT_BROKER, MQTT_PORT, keepalive=60)
            client.loop_forever()
        except Exception as exc:
            with _client_lock:
                _mqtt_conectado = False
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
