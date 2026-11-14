"""Ponto de entrada WSGI para servidores de produção (Gunicorn / Render / Railway)."""

import sys
from pathlib import Path

BACKEND_DIR = str(Path(__file__).resolve().parent)
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app import app, iniciar_servicos_background  # noqa: E402

iniciar_servicos_background()
