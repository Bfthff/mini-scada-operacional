"""Motor de avaliação de regras de alarme do Mini-SCADA."""

from config import obter_metadados_ponto


def avaliar_alarme(ponto: str, valor: float) -> str:
    """Avalia se o valor medido de um ponto está dentro da faixa operacional configurada."""
    limites = obter_metadados_ponto(ponto).get("limites")
    if not limites:
        return "normal"

    minimo, maximo = limites
    if valor < minimo or valor > maximo:
        return "alarme"
    return "normal"
