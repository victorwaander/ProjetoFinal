"""Flask application factory for DengueInsight API."""

from __future__ import annotations

import logging

from flask import Flask, jsonify, render_template

from src.api.routes import api_blueprint
from src.config import ROOT_DIR, setup_logging

logger = logging.getLogger(__name__)


def create_app() -> Flask:
    """Create and configure the Flask app instance."""
    setup_logging()

    app = Flask(
        __name__,
        template_folder=str(ROOT_DIR / "templates"),
        static_folder=str(ROOT_DIR / "static"),
    )
    app.register_blueprint(api_blueprint, url_prefix="/api")

    @app.get("/")
    def root() -> str:
        return render_template("index.html")

    @app.get("/api")
    def api_root() -> tuple[dict[str, object], int]:
        return (
            {
                "project": "DengueInsight",
                "status": "online",
                "version": "fase-3",
                "endpoints": [
                    "/api/health",
                    "/api/resumo",
                    "/api/casos-por-uf",
                    "/api/casos-por-municipio",
                    "/api/casos-por-mes",
                    "/api/distribuicao-sexo",
                    "/api/distribuicao-classificacao",
                    "/api/casos",
                    "/api/filtros",
                ],
            },
            200,
        )

    @app.errorhandler(404)
    def not_found(_: Exception) -> tuple[object, int]:
        return jsonify({"error": "Endpoint nao encontrado"}), 404

    @app.errorhandler(500)
    def internal_error(_: Exception) -> tuple[object, int]:
        logger.exception("Erro interno nao tratado na API")
        return jsonify({"error": "Erro interno do servidor"}), 500

    return app
