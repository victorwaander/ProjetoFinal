"""HTTP routes for DengueInsight API."""

from __future__ import annotations

import logging
import sqlite3
from typing import Any

from flask import Blueprint, jsonify, request

from src.api.services import (
    Pagination,
    get_casos,
    get_casos_por_mes,
    get_casos_por_municipio,
    get_casos_por_uf,
    get_distribuicao_classificacao,
    get_distribuicao_sexo,
    get_filtros,
    get_resumo,
)

logger = logging.getLogger(__name__)
api_blueprint = Blueprint("api", __name__)


class InvalidParameterError(ValueError):
    """Raised when request query parameters are invalid."""


def _parse_int_arg(name: str, default: int | None = None, minimum: int | None = None) -> int | None:
    """Parse positive integer query parameter."""
    raw_value = request.args.get(name)
    if raw_value is None or raw_value == "":
        return default

    try:
        parsed = int(raw_value)
    except ValueError as exc:
        raise InvalidParameterError(f"Parametro '{name}' invalido") from exc

    if minimum is not None and parsed < minimum:
        raise InvalidParameterError(
            f"Parametro '{name}' deve ser maior ou igual a {minimum}"
        )

    return parsed


def _parse_bool_arg(name: str, default: bool = False) -> bool:
    """Parse boolean query parameter from common values."""
    raw_value = request.args.get(name)
    if raw_value is None or raw_value == "":
        return default

    normalized = raw_value.strip().lower()
    if normalized in {"1", "true", "t", "sim", "s", "yes", "y"}:
        return True
    if normalized in {"0", "false", "f", "nao", "não", "n", "no"}:
        return False

    raise InvalidParameterError(f"Parametro '{name}' invalido")


def _extract_common_filters() -> dict[str, Any]:
    """Extract optional filters from query string."""
    filters: dict[str, Any] = {
        "ano": request.args.get("ano"),
        "uf": request.args.get("uf"),
        "municipio": request.args.get("municipio"),
        "sexo": request.args.get("sexo"),
        "classificacao": request.args.get("classificacao"),
    }

    ano = filters.get("ano")
    if ano not in (None, ""):
        try:
            filters["ano"] = int(str(ano))
        except ValueError as exc:
            raise InvalidParameterError("Parametro 'ano' invalido") from exc

    for key in ("uf", "municipio", "sexo", "classificacao"):
        value = filters.get(key)
        if value is not None:
            filters[key] = value.strip()

    return filters


def _handle_route_error(exc: Exception) -> tuple[object, int]:
    """Translate route exceptions to standard JSON responses."""
    if isinstance(exc, InvalidParameterError):
        return jsonify({"error": str(exc)}), 400

    if isinstance(exc, sqlite3.Error):
        logger.exception("Erro de banco na API")
        return jsonify({"error": "Erro de conexao/consulta no banco"}), 500

    logger.exception("Erro interno na API")
    return jsonify({"error": "Erro interno do servidor"}), 500


@api_blueprint.get("/health")
def health() -> tuple[object, int]:
    """Health check endpoint."""
    return jsonify({"status": "ok", "service": "DengueInsight API"}), 200


@api_blueprint.get("/resumo")
def resumo() -> tuple[object, int]:
    """Return dashboard summary metrics."""
    try:
        return jsonify(get_resumo()), 200
    except Exception as exc:  # noqa: BLE001
        return _handle_route_error(exc)


@api_blueprint.get("/casos-por-uf")
def casos_por_uf() -> tuple[object, int]:
    """Return grouped cases by UF."""
    try:
        filters = _extract_common_filters()
        return jsonify(get_casos_por_uf(filters)), 200
    except Exception as exc:  # noqa: BLE001
        return _handle_route_error(exc)


@api_blueprint.get("/casos-por-municipio")
def casos_por_municipio() -> tuple[object, int]:
    """Return grouped cases by municipality."""
    try:
        filters = _extract_common_filters()
        limit = _parse_int_arg("limit", default=20, minimum=1)
        assert limit is not None
        return jsonify(get_casos_por_municipio(filters, limit=limit)), 200
    except Exception as exc:  # noqa: BLE001
        return _handle_route_error(exc)


@api_blueprint.get("/casos-por-mes")
def casos_por_mes() -> tuple[object, int]:
    """Return time-series of cases by month."""
    try:
        filters = _extract_common_filters()
        return jsonify(get_casos_por_mes(filters)), 200
    except Exception as exc:  # noqa: BLE001
        return _handle_route_error(exc)


@api_blueprint.get("/distribuicao-sexo")
def distribuicao_sexo() -> tuple[object, int]:
    """Return grouped distribution by sex."""
    try:
        filters = _extract_common_filters()
        return jsonify(get_distribuicao_sexo(filters)), 200
    except Exception as exc:  # noqa: BLE001
        return _handle_route_error(exc)


@api_blueprint.get("/distribuicao-classificacao")
def distribuicao_classificacao() -> tuple[object, int]:
    """Return grouped distribution by classification code."""
    try:
        filters = _extract_common_filters()
        return jsonify(get_distribuicao_classificacao(filters)), 200
    except Exception as exc:  # noqa: BLE001
        return _handle_route_error(exc)


@api_blueprint.get("/casos")
def casos() -> tuple[object, int]:
    """Return paginated case table."""
    try:
        filters = _extract_common_filters()
        page = _parse_int_arg("page", default=1, minimum=1)
        page_size = _parse_int_arg("page_size", default=20, minimum=1)

        assert page is not None
        assert page_size is not None

        if page_size > 1000:
            raise InvalidParameterError("Parametro 'page_size' deve ser menor ou igual a 1000")

        payload = get_casos(filters=filters, pagination=Pagination(page=page, page_size=page_size))
        return jsonify(payload), 200
    except Exception as exc:  # noqa: BLE001
        return _handle_route_error(exc)


@api_blueprint.get("/filtros")
def filtros() -> tuple[object, int]:
    """Return available values for frontend filters."""
    try:
        filters = _extract_common_filters()
        include_municipios = _parse_bool_arg("include_municipios", default=False)
        municipios_limit = _parse_int_arg("municipios_limit", default=200, minimum=1)
        assert municipios_limit is not None

        payload = get_filtros(
            filters=filters,
            include_municipios=include_municipios,
            municipios_limit=municipios_limit,
        )
        return jsonify(payload), 200
    except Exception as exc:  # noqa: BLE001
        return _handle_route_error(exc)
