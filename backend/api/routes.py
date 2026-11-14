"""Rotas web da IHM e endpoints REST de supervisão e histórico."""

from flask import Blueprint, jsonify, render_template, request

from config import CATALOGO_PONTOS, HISTORICO_LIMITE_MAX, HISTORICO_LIMITE_PADRAO
from core.state import estado_scada
from infrastructure.historian import buscar_historico

scada_bp = Blueprint("scada", __name__)


@scada_bp.route("/")
def index():
    """Renderiza a página principal da Interface Homem-Máquina (IHM)."""
    return render_template("index.html")


@scada_bp.route("/api/pontos")
def api_pontos():
    """Retorna o estado atual em memória de todos os pontos recebidos."""
    return jsonify(estado_scada.listar_pontos())


@scada_bp.route("/api/historico/<ponto>")
def api_historico(ponto: str):
    """Retorna a série temporal recente de um ponto a partir do historiador."""
    limite_solicitado = request.args.get("limite", type=int)
    if limite_solicitado is None:
        limite = HISTORICO_LIMITE_PADRAO
    else:
        limite = max(1, min(limite_solicitado, HISTORICO_LIMITE_MAX))

    return jsonify(buscar_historico(ponto, limite=limite))


@scada_bp.route("/api/catalogo")
def api_catalogo():
    """Retorna o catálogo configurado de pontos, unidades e limites operacionais."""
    return jsonify(CATALOGO_PONTOS)
