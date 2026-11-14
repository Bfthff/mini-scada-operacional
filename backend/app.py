"""
Mini-SCADA — Ponto de entrada do servidor SCADA.

Inicializa a aplicação Flask (Application Factory), garante a criação do
esquema do historiador SQLite e dispara os workers de aquisição MQTT (e
simulador interno quando configurado via ambiente).

Uso:
    python backend/app.py
"""

import sys
import threading
from pathlib import Path

from flask import Flask

BACKEND_DIR = str(Path(__file__).resolve().parent)
if BACKEND_DIR not in sys.path:
    # Permite executar tanto via `python backend/app.py` quanto `cd backend && python app.py`
    sys.path.insert(0, BACKEND_DIR)

from api.routes import scada_bp  # noqa: E402
from config import DEBUG, HOST, PORT, SIMULADOR_INTERNO  # noqa: E402
from infrastructure.historian import init_db  # noqa: E402
from infrastructure.mqtt_client import iniciar_worker_mqtt  # noqa: E402
from infrastructure.simulator_worker import iniciar_worker_simulador  # noqa: E402

_boot_lock = threading.Lock()
_servicos_iniciados = False


def create_app() -> Flask:
    """Cria e configura a instância Flask registrando as rotas da IHM e API REST."""
    flask_app = Flask(__name__)
    flask_app.register_blueprint(scada_bp)
    return flask_app


def iniciar_servicos_background() -> None:
    """Inicializa banco, driver MQTT e simulador interno uma única vez por processo."""
    global _servicos_iniciados
    with _boot_lock:
        if _servicos_iniciados:
            return
        init_db()
        iniciar_worker_mqtt()
        if SIMULADOR_INTERNO:
            iniciar_worker_simulador()
        _servicos_iniciados = True


app = create_app()


if __name__ == "__main__":
    iniciar_servicos_background()
    app.run(host=HOST, port=PORT, debug=DEBUG, use_reloader=False)
