"""Configurações da aplicação e Catálogo de Pontos (Tag Database) do Mini-SCADA."""

import os
import uuid
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

# ---------- BROKER MQTT ----------
MQTT_BROKER = os.getenv("MQTT_BROKER", "localhost")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
MQTT_TOPICO_BASE = os.getenv("MQTT_TOPICO_BASE", "scada/#")
MQTT_TOPICO_PID_CMD = os.getenv("MQTT_TOPICO_PID_CMD", "scada/pid/cmd")
# Sufixo único evita colisão de sessão em brokers públicos (ex.: broker.hivemq.com)
MQTT_CLIENT_ID = os.getenv("MQTT_CLIENT_ID", f"scada_backend_{uuid.uuid4().hex[:8]}")

# ---------- HISTORIADOR (SQLite) ----------
DB_PATH = os.getenv("SCADA_DB_PATH", str(BASE_DIR / "scada.db"))
HISTORICO_LIMITE_PADRAO = 50
HISTORICO_LIMITE_MAX = 500

# ---------- SERVIDOR HTTP (Flask / PaaS) ----------
HOST = os.getenv("FLASK_HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", os.getenv("FLASK_PORT", "5000")))
DEBUG = os.getenv("FLASK_DEBUG", "true").lower() in ("1", "true", "yes")

# ---------- SIMULADOR INTERNO (OPCIONAL PARA DEPLOY CLOUD) ----------
SIMULADOR_INTERNO = os.getenv("SIMULADOR_INTERNO", "false").lower() in ("1", "true", "yes")
SIMULADOR_INTERVALO = max(0.5, float(os.getenv("SIMULADOR_INTERVALO", "2.0")))

# ---------- CATÁLOGO DE PONTOS (TAG DATABASE) ----------
# Define metadados de engenharia e limites operacionais de cada tag supervisionada.
CATALOGO_PONTOS = {
    "temp_01": {
        "nome": "Temperatura — Painel 01",
        "unidade": "°C",
        "tipo": "analogico",
        "limites": (10.0, 60.0),
    },
    "tensao_01": {
        "nome": "Tensão — Linha 01",
        "unidade": "V",
        "tipo": "analogico",
        "limites": (200.0, 240.0),
    },
    "angulo_sol": {
        "nome": "Ângulo do Sol — Setpoint",
        "unidade": "°",
        "tipo": "analogico",
        "limites": (15.0, 165.0),
    },
    "angulo_placa": {
        "nome": "Ângulo da Placa — Motor de Passo",
        "unidade": "°",
        "tipo": "analogico",
        "limites": (15.0, 165.0),
    },
    "potencia_solar": {
        "nome": "Potência Solar Gerada",
        "unidade": "W",
        "tipo": "analogico",
        "limites": (50.0, 550.0),
    },
    "erro_pid": {
        "nome": "Erro Angular PID",
        "unidade": "°",
        "tipo": "analogico",
        "limites": (-10.0, 10.0),
    },
}


def _inferir_unidade(ponto: str) -> str:
    """Infere a unidade de engenharia pelo identificador do ponto quando não catalogado."""
    nome_lower = ponto.lower()
    if "temp" in nome_lower:
        return "°C"
    if "tensao" in nome_lower:
        return "V"
    if "angulo" in nome_lower or "erro" in nome_lower:
        return "°"
    if "potencia" in nome_lower:
        return "W"
    return ""


def obter_metadados_ponto(ponto: str) -> dict:
    """Retorna os metadados configurados no catálogo ou um fallback seguro para novos pontos."""
    if ponto in CATALOGO_PONTOS:
        return dict(CATALOGO_PONTOS[ponto])

    return {
        "nome": ponto,
        "unidade": _inferir_unidade(ponto),
        "tipo": "analogico",
        "limites": None,
    }
