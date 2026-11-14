"""Cache em memória thread-safe com o último estado conhecido de cada ponto."""

import threading
from datetime import datetime

from config import obter_metadados_ponto


class EstadoTempoReal:
    """Mantém o snapshot atual dos pontos supervisionados em memória (Real-Time Tag Cache)."""

    def __init__(self) -> None:
        self._pontos: dict[str, dict] = {}
        self._lock = threading.Lock()

    def atualizar_ponto(self, ponto: str, valor: float, status: str) -> dict:
        """Atualiza o estado atual de um ponto com seus metadados e timestamp."""
        metadados = obter_metadados_ponto(ponto)
        limites_tupla = metadados.get("limites")
        limites_formatados = (
            {"min": limites_tupla[0], "max": limites_tupla[1]}
            if limites_tupla is not None
            else None
        )

        snapshot = {
            "ponto": ponto,
            "nome": metadados["nome"],
            "unidade": metadados["unidade"],
            "tipo": metadados["tipo"],
            "valor": valor,
            "status": status,
            "limites": limites_formatados,
            "atualizado_em": datetime.now().strftime("%H:%M:%S"),
        }

        with self._lock:
            self._pontos[ponto] = snapshot
            return dict(snapshot)

    def listar_pontos(self) -> list[dict]:
        """Retorna uma cópia da lista com o último estado de todos os pontos ativos."""
        with self._lock:
            return [dict(item) for item in self._pontos.values()]

    def obter_ponto(self, ponto: str) -> dict | None:
        """Retorna o estado atual de um ponto específico, ou None se ainda não recebido."""
        with self._lock:
            item = self._pontos.get(ponto)
            return dict(item) if item is not None else None


estado_scada = EstadoTempoReal()
