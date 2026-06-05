"""Run script for DengueInsight Flask API (Fase 2)."""

from __future__ import annotations

import logging
import os
import socket
from typing import Iterable

from src.api import create_app
from src.config import API_DEBUG, API_HOST, API_PORT

app = create_app()
logger = logging.getLogger(__name__)


def _parse_candidate_ports() -> list[int]:
    """Build a prioritized list of candidate ports for local API execution."""
    candidates: list[int] = []

    env_port = os.getenv("API_PORT")
    if env_port:
        try:
            candidates.append(int(env_port))
        except ValueError:
            logger.warning("Variavel API_PORT invalida: %s", env_port)

    candidates.extend([API_PORT, 5055, 8000, 8080, 5001])

    seen: set[int] = set()
    ordered_unique: list[int] = []
    for port in candidates:
        if 1 <= port <= 65535 and port not in seen:
            ordered_unique.append(port)
            seen.add(port)

    return ordered_unique


def _should_try_next_port(exc: OSError) -> bool:
    """Check if startup error is compatible with a retry on another port."""
    winerror = getattr(exc, "winerror", None)
    return winerror in {10013, 10048} or exc.errno in {13, 98}


def _can_bind_port(host: str, port: int) -> tuple[bool, OSError | None]:
    """Check whether host:port is bindable before starting Flask."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.bind((host, port))
        return True, None
    except OSError as exc:
        return False, exc
    finally:
        sock.close()


def _select_startup_port(ports: Iterable[int]) -> int:
    """Return first available port from candidates."""
    for port in ports:
        ok, error = _can_bind_port(API_HOST, port)
        if ok:
            return port
        if error is not None and _should_try_next_port(error):
            logger.warning(
                "Porta %s indisponivel (%s). Tentando outra porta.",
                port,
                error,
            )
            continue
        if error is not None:
            raise error

    raise RuntimeError("Nenhuma porta disponivel para iniciar a API.")


if __name__ == "__main__":
    selected_port = _select_startup_port(_parse_candidate_ports())
    logger.info("Iniciando API em http://%s:%s", API_HOST, selected_port)
    app.run(host=API_HOST, port=selected_port, debug=API_DEBUG)
