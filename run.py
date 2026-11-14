"""
Mini-SCADA — Orquestrador de execução em único terminal.

Inicia automaticamente o broker Mosquitto (caso não esteja escutando),
o simulador de sensores (opcional via `--no-sim`) e o servidor backend Flask,
encerrando todos os processos filhos de forma limpa ao receber Ctrl+C.

Uso:
    python run.py
    python run.py --interval 1.0
    python run.py --no-sim
"""

import argparse
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
BACKEND_DIR = ROOT_DIR / "backend"
SIMULATOR_PATH = ROOT_DIR / "simulator" / "simulate_sensors.py"

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import app  # noqa: E402
from config import DEBUG, HOST, MQTT_BROKER, MQTT_PORT, PORT  # noqa: E402
from infrastructure.historian import init_db  # noqa: E402
from infrastructure.mqtt_client import iniciar_worker_mqtt  # noqa: E402


def porta_aberta(host: str, port: int) -> bool:
    """Verifica se existe um serviço escutando no host e porta especificados."""
    try:
        with socket.create_connection((host, port), timeout=0.5):
            return True
    except OSError:
        return False


def localizar_mosquitto() -> str | None:
    """Localiza o executável do Mosquitto no PATH ou nos caminhos padrão do Windows."""
    executavel = shutil.which("mosquitto")
    if executavel:
        return executavel

    if os.name == "nt":
        candidatos = [
            Path(r"C:\Program Files\mosquitto\mosquitto.exe"),
            Path(r"C:\Program Files (x86)\mosquitto\mosquitto.exe"),
        ]
        for caminho in candidatos:
            if caminho.is_file():
                return str(caminho)

    return None


def iniciar_mosquitto(
    host: str,
    port: int,
    processos: list[tuple[str, subprocess.Popen]],
) -> None:
    """Garante que o broker MQTT esteja ativo, iniciando o Mosquitto se necessário."""
    if porta_aberta(host, port):
        print(f"[ORQUESTRADOR] Broker MQTT já está ativo em {host}:{port}")
        return

    mosquitto_bin = localizar_mosquitto()
    if not mosquitto_bin:
        raise RuntimeError(
            "Executável 'mosquitto' não encontrado no PATH nem em C:\\Program Files\\mosquitto."
        )

    print(f"[ORQUESTRADOR] Iniciando broker Mosquitto ({mosquitto_bin})...")
    proc = subprocess.Popen(
        [mosquitto_bin],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    processos.append(("Mosquitto", proc))

    prazo = time.monotonic() + 5.0
    while time.monotonic() < prazo:
        if porta_aberta(host, port):
            print(f"[ORQUESTRADOR] Broker MQTT pronto em {host}:{port}")
            return
        if proc.poll() is not None:
            raise RuntimeError(
                f"Mosquitto encerrou prematuramente com código {proc.returncode}."
            )
        time.sleep(0.2)

    raise RuntimeError(f"Tempo esgotado aguardando Mosquitto abrir a porta {port}.")


def iniciar_simulador(
    broker: str,
    port: int,
    intervalo: float,
    processos: list[tuple[str, subprocess.Popen]],
) -> None:
    """Inicia o simulador de sensores em subprocesso filho."""
    print(f"[ORQUESTRADOR] Iniciando simulador de sensores (intervalo={intervalo}s)...")
    proc = subprocess.Popen(
        [
            sys.executable,
            "-u",
            str(SIMULATOR_PATH),
            "--broker",
            broker,
            "--port",
            str(port),
            "--interval",
            str(intervalo),
        ]
    )
    processos.append(("Simulador", proc))


def encerrar_processos(processos: list[tuple[str, subprocess.Popen]]) -> None:
    """Encerra todos os subprocessos filhos abertos pelo orquestrador."""
    for nome, proc in reversed(processos):
        if proc.poll() is not None:
            continue
        print(f"[ORQUESTRADOR] Encerrando {nome}...")
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


def parse_args() -> argparse.Namespace:
    """Interpreta os argumentos da linha de comando do orquestrador."""
    parser = argparse.ArgumentParser(
        description="Inicia toda a pilha do Mini-SCADA em um único terminal."
    )
    parser.add_argument(
        "--no-sim",
        action="store_true",
        help="Não inicia o simulador de sensores (use quando conectar um ESP32 físico).",
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=2.0,
        help="Intervalo em segundos entre publicações do simulador (padrão: 2.0).",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=PORT,
        help=f"Porta HTTP do servidor Flask (padrão: {PORT}).",
    )
    return parser.parse_args()


def main() -> None:
    """Orquestra a inicialização e o encerramento coordenado dos serviços."""
    args = parse_args()
    processos: list[tuple[str, subprocess.Popen]] = []

    try:
        iniciar_mosquitto(MQTT_BROKER, MQTT_PORT, processos)

        if not args.no_sim:
            iniciar_simulador(MQTT_BROKER, MQTT_PORT, args.interval, processos)
        else:
            print("[ORQUESTRADOR] Simulador desabilitado (--no-sim). Aguardando RTU externa.")

        init_db()
        iniciar_worker_mqtt()
        print(f"[ORQUESTRADOR] Iniciando servidor SCADA em http://localhost:{args.port}")
        app.run(host=HOST, port=args.port, debug=DEBUG, use_reloader=False)
    except KeyboardInterrupt:
        print("\n[ORQUESTRADOR] Interrupção solicitada pelo usuário.")
    except RuntimeError as exc:
        print(f"[ORQUESTRADOR] Erro: {exc}", file=sys.stderr)
        sys.exit(1)
    finally:
        encerrar_processos(processos)


if __name__ == "__main__":
    main()
