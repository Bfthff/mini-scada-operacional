"""Controlador PI/PID discreto e simulador de rastreador solar com motor de passo."""

import math
import threading

GRAUS_POR_PASSO = 0.45  # NEMA 17 (1.8°/passo) com microstepping 1/4 = 800 passos/volta
ANGULO_MIN = 15.0
ANGULO_MAX = 165.0
VEL_ANGULAR_MAX = 18.0
DEADBAND_PADRAO = 0.45
POTENCIA_NOMINAL_W = 500.0
VEL_SOL_GRAUS_S = 1.2


def _clamp(valor: float, minimo: float, maximo: float) -> float:
    """Restringe um valor numérico ao intervalo fechado [minimo, maximo]."""
    return max(minimo, min(maximo, valor))


class ControladorPID:
    """Controlador PI/PID discreto com banda morta e anti-windup condicional."""

    def __init__(
        self,
        kp: float = 0.30,
        ki: float = 0.04,
        kd: float = 0.04,
        deadband: float = DEADBAND_PADRAO,
        limite_saida: float = VEL_ANGULAR_MAX,
        limite_integral: float = 25.0,
    ) -> None:
        self.kp = float(kp)
        self.ki = float(ki)
        self.kd = float(kd)
        self.deadband = float(deadband)
        self.limite_saida = float(limite_saida)
        self.limite_integral = float(limite_integral)
        self._integral = 0.0
        self._erro_anterior: float | None = None

    def resetar(self) -> None:
        """Zera os estados internos de memória do controlador."""
        self._integral = 0.0
        self._erro_anterior = None

    def atualizar_ganhos(
        self,
        kp: float | None = None,
        ki: float | None = None,
        kd: float | None = None,
    ) -> None:
        """Atualiza os ganhos Kp, Ki e Kd em tempo de execução."""
        if kp is not None:
            self.kp = max(0.0, float(kp))
        if ki is not None:
            self.ki = max(0.0, float(ki))
            if self.ki == 0.0:
                self._integral = 0.0
        if kd is not None:
            self.kd = max(0.0, float(kd))

    def calcular(self, setpoint: float, medicao: float, dt: float) -> float:
        """Calcula a velocidade angular de comando (°/s) para o motor de passo."""
        if dt <= 0:
            return 0.0

        erro = setpoint - medicao
        if abs(erro) <= self.deadband:
            self._erro_anterior = erro
            return 0.0

        proporcional = self.kp * erro
        derivada = 0.0 if self._erro_anterior is None else (erro - self._erro_anterior) / dt
        termo_d = self.kd * derivada
        self._erro_anterior = erro

        integral_candidata = _clamp(
            self._integral + erro * dt,
            -self.limite_integral,
            self.limite_integral,
        )
        saida_candidata = proporcional + (self.ki * integral_candidata) + termo_d

        # Anti-windup condicional: só integra se a saída não estiver saturando o atuador
        if abs(saida_candidata) <= self.limite_saida or (erro * saida_candidata) < 0:
            self._integral = integral_candidata

        saida = proporcional + (self.ki * self._integral) + termo_d
        return _clamp(saida, -self.limite_saida, self.limite_saida)


class SimuladorRastreadorSolar:
    """Simula a planta fotovoltaica + motor de passo em malha fechada sob controle PI/PID."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.pid = ControladorPID()

        self.modo = "auto"  # "auto" (segue o Sol) ou "manual" (segue setpoint_manual)
        self.sol_auto = True
        self.angulo_sol = 45.0
        self.angulo_sol_manual = 45.0
        self._direcao_sol = 1.0

        self.setpoint_manual = 90.0
        self.angulo_placa = 90.0
        self.passos_totais = 0
        self.ultimo_passos = 0

        self.erro_angular = 0.0
        self.saida_pid = 0.0
        self.potencia_gerada = 0.0
        self.potencia_fixa = 0.0
        self.eficiencia_rastreamento = 100.0
        self.ganho_vs_fixa_pct = 0.0

        self._recalcular_metricas_energia(setpoint=self.angulo_sol)

    def _obter_setpoint(self) -> float:
        if self.modo == "manual":
            return self.setpoint_manual
        return self.angulo_sol

    def _recalcular_metricas_energia(self, setpoint: float) -> None:
        self.erro_angular = round(setpoint - self.angulo_placa, 2)

        # Elevação solar modula a irradiância disponível; Lei do Cosseno define o ângulo de ataque
        irradiancia = max(0.25, math.sin(math.radians(self.angulo_sol)))
        fator_ataque = max(0.0, math.cos(math.radians(self.angulo_sol - self.angulo_placa)))
        fator_fixa = max(0.0, math.cos(math.radians(self.angulo_sol - 90.0)))

        self.potencia_gerada = round(POTENCIA_NOMINAL_W * irradiancia * fator_ataque, 2)
        self.potencia_fixa = round(POTENCIA_NOMINAL_W * irradiancia * fator_fixa, 2)

        fator_eficiencia = max(0.0, math.cos(math.radians(self.angulo_sol - self.angulo_placa)))
        self.eficiencia_rastreamento = round(fator_eficiencia * 100.0, 1)

        if self.potencia_fixa > 0.1:
            ganho = ((self.potencia_gerada - self.potencia_fixa) / self.potencia_fixa) * 100.0
            self.ganho_vs_fixa_pct = round(ganho, 1)
        else:
            self.ganho_vs_fixa_pct = 0.0

    def passo_simulacao(self, dt: float) -> dict:
        """Avança o movimento solar, calcula o PID, quantiza passos e atualiza a potência."""
        with self._lock:
            dt_efetivo = max(0.05, float(dt))

            if self.sol_auto:
                self.angulo_sol += self._direcao_sol * VEL_SOL_GRAUS_S * dt_efetivo
                if self.angulo_sol >= ANGULO_MAX:
                    self.angulo_sol = ANGULO_MAX
                    self._direcao_sol = -1.0
                elif self.angulo_sol <= ANGULO_MIN:
                    self.angulo_sol = ANGULO_MIN
                    self._direcao_sol = 1.0
                self.angulo_sol = round(self.angulo_sol, 2)
                self.angulo_sol_manual = self.angulo_sol
            else:
                self.angulo_sol = round(
                    _clamp(self.angulo_sol_manual, ANGULO_MIN, ANGULO_MAX),
                    2,
                )

            setpoint = self._obter_setpoint()
            comando_vel = self.pid.calcular(setpoint, self.angulo_placa, dt_efetivo)

            max_delta = VEL_ANGULAR_MAX * dt_efetivo
            delta_desejado = _clamp(comando_vel * dt_efetivo, -max_delta, max_delta)
            passos = int(round(delta_desejado / GRAUS_POR_PASSO))

            novo_angulo = _clamp(
                self.angulo_placa + passos * GRAUS_POR_PASSO,
                ANGULO_MIN,
                ANGULO_MAX,
            )
            passos_efetivos = int(round((novo_angulo - self.angulo_placa) / GRAUS_POR_PASSO))

            self.angulo_placa = round(self.angulo_placa + passos_efetivos * GRAUS_POR_PASSO, 2)
            self.ultimo_passos = passos_efetivos
            self.passos_totais += abs(passos_efetivos)
            self.saida_pid = round(comando_vel, 2)

            self._recalcular_metricas_energia(setpoint)
            return self._serializar_estado(setpoint)

    def aplicar_perturbacao(self, delta_graus: float = 15.0) -> dict:
        """Aplica um deslocamento externo na placa (ex.: rajada de vento) para testar rejeição PID."""
        with self._lock:
            deslocamento = float(delta_graus)
            if self.angulo_placa + deslocamento > ANGULO_MAX:
                deslocamento = -abs(deslocamento)
            elif self.angulo_placa + deslocamento < ANGULO_MIN:
                deslocamento = abs(deslocamento)

            self.angulo_placa = round(
                _clamp(self.angulo_placa + deslocamento, ANGULO_MIN, ANGULO_MAX),
                2,
            )
            self._recalcular_metricas_energia(self._obter_setpoint())
            return self._serializar_estado(self._obter_setpoint())

    def configurar(self, dados: dict) -> dict:
        """Atualiza parâmetros do controlador, modo de operação, posição solar ou perturbação."""
        if not isinstance(dados, dict):
            return self.obter_estado()

        with self._lock:
            self.pid.atualizar_ganhos(
                kp=dados.get("kp"),
                ki=dados.get("ki"),
                kd=dados.get("kd"),
            )

            if "modo" in dados and dados["modo"] in ("auto", "manual"):
                self.modo = dados["modo"]

            if "sol_auto" in dados:
                self.sol_auto = bool(dados["sol_auto"])

            if "angulo_sol_manual" in dados and dados["angulo_sol_manual"] is not None:
                self.angulo_sol_manual = round(
                    _clamp(float(dados["angulo_sol_manual"]), ANGULO_MIN, ANGULO_MAX),
                    2,
                )
                if not self.sol_auto:
                    self.angulo_sol = self.angulo_sol_manual

            if "setpoint_manual" in dados and dados["setpoint_manual"] is not None:
                self.setpoint_manual = round(
                    _clamp(float(dados["setpoint_manual"]), ANGULO_MIN, ANGULO_MAX),
                    2,
                )

            if dados.get("resetar"):
                self.pid.resetar()

            if "perturbacao" in dados and dados["perturbacao"] is not None:
                deslocamento = float(dados["perturbacao"])
                if self.angulo_placa + deslocamento > ANGULO_MAX:
                    deslocamento = -abs(deslocamento)
                elif self.angulo_placa + deslocamento < ANGULO_MIN:
                    deslocamento = abs(deslocamento)
                self.angulo_placa = round(
                    _clamp(self.angulo_placa + deslocamento, ANGULO_MIN, ANGULO_MAX),
                    2,
                )

            setpoint = self._obter_setpoint()
            self._recalcular_metricas_energia(setpoint)
            return self._serializar_estado(setpoint)

    def obter_estado(self) -> dict:
        """Retorna um snapshot completo e thread-safe do estado do rastreador solar."""
        with self._lock:
            return self._serializar_estado(self._obter_setpoint())

    def sincronizar_telemetria(self, ponto: str, valor: float) -> None:
        """Atualiza métricas do rastreador a partir de telemetria MQTT recebida de RTU externa."""
        mapa = {
            "angulo_sol": "angulo_sol",
            "angulo_placa": "angulo_placa",
            "potencia_solar": "potencia_gerada",
            "erro_pid": "erro_angular",
        }
        atributo = mapa.get(ponto)
        if not atributo:
            return

        with self._lock:
            setattr(self, atributo, round(float(valor), 2))
            if ponto in ("angulo_sol", "angulo_placa"):
                self._recalcular_metricas_energia(self._obter_setpoint())

    def _serializar_estado(self, setpoint: float) -> dict:
        return {
            "kp": round(self.pid.kp, 3),
            "ki": round(self.pid.ki, 3),
            "kd": round(self.pid.kd, 3),
            "modo_controlador": "PI" if self.pid.kd == 0.0 else "PID",
            "modo": self.modo,
            "sol_auto": self.sol_auto,
            "angulo_sol": self.angulo_sol,
            "angulo_sol_manual": self.angulo_sol_manual,
            "setpoint": round(setpoint, 2),
            "setpoint_manual": self.setpoint_manual,
            "angulo_placa": self.angulo_placa,
            "erro_angular": self.erro_angular,
            "saida_pid": self.saida_pid,
            "ultimo_passos": self.ultimo_passos,
            "passos_totais": self.passos_totais,
            "graus_por_passo": GRAUS_POR_PASSO,
            "potencia_gerada": self.potencia_gerada,
            "potencia_fixa": self.potencia_fixa,
            "eficiencia_rastreamento": self.eficiencia_rastreamento,
            "ganho_vs_fixa_pct": self.ganho_vs_fixa_pct,
        }


rastreador_solar = SimuladorRastreadorSolar()
