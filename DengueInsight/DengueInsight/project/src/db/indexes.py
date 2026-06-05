"""Index management for DengueInsight SQLite database."""

from __future__ import annotations

import logging
from pathlib import Path

from src.config import DB_PATH, REFERENCE_TABLE_NAME, TABLE_NAME
from src.db.connection import get_sqlite_connection

logger = logging.getLogger(__name__)


def _table_exists(table_name: str, db_path: Path = DB_PATH) -> bool:
    """Check whether a table exists in SQLite."""
    with get_sqlite_connection(db_path) as conn:
        row = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name = ?",
            (table_name,),
        ).fetchone()
    return row is not None


def ensure_dashboard_indexes(db_path: Path = DB_PATH) -> None:
    """Create indexes required for dashboard-oriented API queries."""
    if not _table_exists(TABLE_NAME, db_path):
        logger.warning(
            "Tabela %s nao encontrada. Indices de dashboard nao foram criados.",
            TABLE_NAME,
        )
        return

    statements = [
        f"CREATE INDEX IF NOT EXISTS idx_{TABLE_NAME}_ano_notificacao ON {TABLE_NAME} (ano_notificacao)",
        f"CREATE INDEX IF NOT EXISTS idx_{TABLE_NAME}_sg_uf_not ON {TABLE_NAME} (SG_UF_NOT)",
        f"CREATE INDEX IF NOT EXISTS idx_{TABLE_NAME}_id_municip ON {TABLE_NAME} (ID_MUNICIP)",
        f"CREATE INDEX IF NOT EXISTS idx_{TABLE_NAME}_uf_cod_notif ON {TABLE_NAME} (uf_codigo_notificacao)",
        f"CREATE INDEX IF NOT EXISTS idx_{TABLE_NAME}_mun_cod_notif ON {TABLE_NAME} (municipio_codigo_notificacao)",
        f"CREATE INDEX IF NOT EXISTS idx_{TABLE_NAME}_cs_sexo ON {TABLE_NAME} (CS_SEXO)",
        f"CREATE INDEX IF NOT EXISTS idx_{TABLE_NAME}_classi_fin ON {TABLE_NAME} (CLASSI_FIN)",
        f"CREATE INDEX IF NOT EXISTS idx_{TABLE_NAME}_hospitalizado ON {TABLE_NAME} (hospitalizado)",
        f"CREATE INDEX IF NOT EXISTS idx_{TABLE_NAME}_obito ON {TABLE_NAME} (obito)",
        f"CREATE INDEX IF NOT EXISTS idx_{TABLE_NAME}_ano_uf ON {TABLE_NAME} (ano_notificacao, SG_UF_NOT)",
        f"CREATE INDEX IF NOT EXISTS idx_{TABLE_NAME}_ano_municipio ON {TABLE_NAME} (ano_notificacao, ID_MUNICIP)",
        f"CREATE INDEX IF NOT EXISTS idx_{TABLE_NAME}_ano_uf_cod_notif ON {TABLE_NAME} (ano_notificacao, uf_codigo_notificacao)",
        f"CREATE INDEX IF NOT EXISTS idx_{TABLE_NAME}_ano_mun_cod_notif ON {TABLE_NAME} (ano_notificacao, municipio_codigo_notificacao)",
        f"CREATE INDEX IF NOT EXISTS idx_{TABLE_NAME}_ano_sexo ON {TABLE_NAME} (ano_notificacao, CS_SEXO)",
        f"CREATE INDEX IF NOT EXISTS idx_{TABLE_NAME}_ano_classi ON {TABLE_NAME} (ano_notificacao, CLASSI_FIN)",
    ]

    with get_sqlite_connection(db_path) as conn:
        for statement in statements:
            conn.execute(statement)
        conn.commit()

    logger.info("Indices da tabela %s garantidos.", TABLE_NAME)


def ensure_reference_indexes(db_path: Path = DB_PATH) -> None:
    """Create indexes for auxiliary municipios_ibge table when present."""
    if not _table_exists(REFERENCE_TABLE_NAME, db_path):
        logger.info(
            "Tabela auxiliar %s nao encontrada. Indices auxiliares nao foram criados.",
            REFERENCE_TABLE_NAME,
        )
        return

    statements = [
        f"CREATE INDEX IF NOT EXISTS idx_{REFERENCE_TABLE_NAME}_codigo ON {REFERENCE_TABLE_NAME} (codigo_municipio)",
        f"CREATE INDEX IF NOT EXISTS idx_{REFERENCE_TABLE_NAME}_uf_codigo ON {REFERENCE_TABLE_NAME} (uf_codigo)",
        f"CREATE INDEX IF NOT EXISTS idx_{REFERENCE_TABLE_NAME}_uf_sigla ON {REFERENCE_TABLE_NAME} (uf_sigla)",
        f"CREATE INDEX IF NOT EXISTS idx_{REFERENCE_TABLE_NAME}_nome_municipio ON {REFERENCE_TABLE_NAME} (nome_municipio)",
    ]

    with get_sqlite_connection(db_path) as conn:
        for statement in statements:
            conn.execute(statement)
        conn.commit()

    logger.info("Indices da tabela %s garantidos.", REFERENCE_TABLE_NAME)
