"""Build and maintain aggregated dashboard cache tables in SQLite."""

from __future__ import annotations

import logging
import sqlite3
import time
from pathlib import Path

from src.config import DB_PATH, REFERENCE_TABLE_NAME, TABLE_NAME
from src.db.connection import get_sqlite_connection

logger = logging.getLogger(__name__)

CACHE_TABLES = {
    "resumo": "dashboard_resumo",
    "casos_por_uf": "dashboard_casos_por_uf",
    "casos_por_municipio": "dashboard_casos_por_municipio",
    "casos_por_mes": "dashboard_casos_por_mes",
    "distribuicao_sexo": "dashboard_distribuicao_sexo",
    "distribuicao_classificacao": "dashboard_distribuicao_classificacao",
    "filtros_anos": "dashboard_filtros_anos",
    "filtros_ufs": "dashboard_filtros_ufs",
    "filtros_municipios": "dashboard_filtros_municipios",
}

TMP_BASE_TABLE = "_tmp_dashboard_base"


def _table_exists(connection: sqlite3.Connection, table_name: str) -> bool:
    row = connection.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name = ?",
        (table_name,),
    ).fetchone()
    return row is not None


def _table_columns(connection: sqlite3.Connection, table_name: str) -> set[str]:
    rows = connection.execute(f"PRAGMA table_info({table_name})").fetchall()
    return {str(row[1]) for row in rows}


def _pick_first_existing(columns: set[str], candidates: list[str]) -> str | None:
    for candidate in candidates:
        if candidate in columns:
            return candidate
    return None


def _get_normalized_expressions(connection: sqlite3.Connection) -> dict[str, str]:
    """Build normalized SQL expressions favoring indexed/derived columns."""
    columns = _table_columns(connection, TABLE_NAME)

    ano_col = _pick_first_existing(columns, ["ano_notificacao", "NU_ANO"])
    mes_col = _pick_first_existing(columns, ["mes_notificacao"])
    dt_notific_col = _pick_first_existing(columns, ["DT_NOTIFIC"])

    uf_col = _pick_first_existing(columns, ["uf_codigo_notificacao", "SG_UF_NOT", "UF"])
    municipio_col = _pick_first_existing(
        columns,
        ["municipio_codigo_notificacao", "ID_MUNICIP", "MUNICIPIO"],
    )
    sexo_col = _pick_first_existing(columns, ["CS_SEXO"])
    class_col = _pick_first_existing(columns, ["CLASSI_FIN"])
    hospitalizado_col = _pick_first_existing(columns, ["hospitalizado", "HOSPITALIZ"])
    obito_col = _pick_first_existing(columns, ["obito", "DT_OBITO"])

    ano_expr = f"CAST(NULLIF(TRIM(CAST({ano_col} AS TEXT)), '') AS INTEGER)" if ano_col else "NULL"
    if mes_col:
        mes_expr = f"CAST(NULLIF(TRIM(CAST({mes_col} AS TEXT)), '') AS INTEGER)"
    elif dt_notific_col:
        mes_expr = f"CAST(strftime('%m', {dt_notific_col}) AS INTEGER)"
    else:
        mes_expr = "NULL"

    uf_expr = f"NULLIF(TRIM(CAST({uf_col} AS TEXT)), '')" if uf_col else "NULL"
    municipio_expr = f"NULLIF(TRIM(CAST({municipio_col} AS TEXT)), '')" if municipio_col else "NULL"
    sexo_expr = f"UPPER(NULLIF(TRIM(CAST({sexo_col} AS TEXT)), ''))" if sexo_col else "NULL"
    class_expr = f"NULLIF(TRIM(CAST({class_col} AS TEXT)), '')" if class_col else "NULL"

    if hospitalizado_col:
        hospitalizado_expr = (
            "CASE "
            f"WHEN LOWER(TRIM(CAST({hospitalizado_col} AS TEXT))) IN ('1','true','t','sim','s') THEN 1 "
            f"WHEN LOWER(TRIM(CAST({hospitalizado_col} AS TEXT))) IN ('0','2','false','f','nao','não','n') THEN 0 "
            "ELSE NULL END"
        )
    else:
        hospitalizado_expr = "NULL"

    if obito_col:
        obito_expr = (
            "CASE "
            f"WHEN CAST({obito_col} AS INTEGER) = 1 THEN 1 "
            "ELSE 0 END"
        )
    else:
        obito_expr = "0"

    return {
        "ano_notificacao": ano_expr,
        "mes_notificacao": mes_expr,
        "uf_codigo": uf_expr,
        "municipio_codigo": municipio_expr,
        "sexo": sexo_expr,
        "classificacao": class_expr,
        "hospitalizado": hospitalizado_expr,
        "obito": obito_expr,
    }


def _count_rows(connection: sqlite3.Connection, table_name: str) -> int:
    row = connection.execute(f"SELECT COUNT(*) FROM {table_name}").fetchone()
    return int(row[0]) if row else 0


def _create_table_with_logging(
    connection: sqlite3.Connection,
    table_name: str,
    create_sql: str,
) -> None:
    logger.info("Cache dashboard: iniciando criacao de %s", table_name)
    started_at = time.perf_counter()

    connection.execute(f"DROP TABLE IF EXISTS {table_name}")
    connection.execute(create_sql)

    row_count = _count_rows(connection, table_name)
    connection.commit()

    elapsed = time.perf_counter() - started_at
    logger.info(
        "Cache dashboard: tabela %s criada | linhas=%s | tempo=%.2fs",
        table_name,
        row_count,
        elapsed,
    )


def _create_tmp_base_table(connection: sqlite3.Connection) -> None:
    expressions = _get_normalized_expressions(connection)

    create_sql = f"""
        CREATE TEMP TABLE {TMP_BASE_TABLE} AS
        SELECT
            {expressions['ano_notificacao']} AS ano_notificacao,
            {expressions['mes_notificacao']} AS mes_notificacao,
            {expressions['uf_codigo']} AS uf_codigo,
            {expressions['municipio_codigo']} AS municipio_codigo,
            {expressions['sexo']} AS sexo,
            {expressions['classificacao']} AS classificacao,
            {expressions['hospitalizado']} AS hospitalizado,
            {expressions['obito']} AS obito
        FROM {TABLE_NAME}
    """
    _create_table_with_logging(connection, TMP_BASE_TABLE, create_sql)

    connection.execute(
        f"CREATE INDEX IF NOT EXISTS idx_{TMP_BASE_TABLE}_ano_uf_mun "
        f"ON {TMP_BASE_TABLE}(ano_notificacao, uf_codigo, municipio_codigo)"
    )
    connection.execute(
        f"CREATE INDEX IF NOT EXISTS idx_{TMP_BASE_TABLE}_ano_mes "
        f"ON {TMP_BASE_TABLE}(ano_notificacao, mes_notificacao)"
    )
    connection.execute(
        f"CREATE INDEX IF NOT EXISTS idx_{TMP_BASE_TABLE}_sexo_class "
        f"ON {TMP_BASE_TABLE}(sexo, classificacao)"
    )
    connection.commit()


def _create_cache_tables(connection: sqlite3.Connection) -> None:
    _create_tmp_base_table(connection)

    _create_table_with_logging(
        connection,
        CACHE_TABLES["resumo"],
        f"""
        CREATE TABLE {CACHE_TABLES['resumo']} AS
        SELECT
            COUNT(*) AS total_registros,
            COUNT(DISTINCT CASE WHEN uf_codigo IS NOT NULL AND uf_codigo <> '0' THEN uf_codigo END) AS total_ufs,
            COUNT(DISTINCT CASE WHEN municipio_codigo IS NOT NULL AND municipio_codigo <> '0' THEN municipio_codigo END) AS total_municipios,
            SUM(CASE WHEN hospitalizado = 1 THEN 1 ELSE 0 END) AS total_hospitalizados,
            SUM(CASE WHEN obito = 1 THEN 1 ELSE 0 END) AS total_obitos,
            MIN(ano_notificacao) AS ano_min,
            MAX(ano_notificacao) AS ano_max
        FROM {TMP_BASE_TABLE}
        """,
    )

    if _table_exists(connection, REFERENCE_TABLE_NAME):
        uf_sigla_join = f"""
            LEFT JOIN (
                SELECT CAST(uf_codigo AS TEXT) AS uf_codigo, MAX(uf_sigla) AS uf_sigla
                FROM {REFERENCE_TABLE_NAME}
                GROUP BY CAST(uf_codigo AS TEXT)
            ) ref ON ref.uf_codigo = agg.uf_codigo
        """
        uf_sigla_select = "ref.uf_sigla AS uf_sigla"
    else:
        uf_sigla_join = ""
        uf_sigla_select = "NULL AS uf_sigla"

    _create_table_with_logging(
        connection,
        CACHE_TABLES["casos_por_uf"],
        f"""
        CREATE TABLE {CACHE_TABLES['casos_por_uf']} AS
        WITH agg AS (
            SELECT
                ano_notificacao,
                uf_codigo,
                COUNT(*) AS total
            FROM {TMP_BASE_TABLE}
            WHERE uf_codigo IS NOT NULL AND uf_codigo <> '' AND uf_codigo <> '0'
            GROUP BY ano_notificacao, uf_codigo
        )
        SELECT
            agg.ano_notificacao,
            agg.uf_codigo,
            {uf_sigla_select},
            agg.total
        FROM agg
        {uf_sigla_join}
        """,
    )

    if _table_exists(connection, REFERENCE_TABLE_NAME):
        municipio_join = f"""
            LEFT JOIN {REFERENCE_TABLE_NAME} ref
                ON CAST(ref.codigo_municipio AS TEXT) = agg.municipio_codigo
        """
        municipio_nome_select = "ref.nome_municipio AS municipio_nome"
        uf_sigla_select_municipio = "ref.uf_sigla AS uf_sigla"
    else:
        municipio_join = ""
        municipio_nome_select = "NULL AS municipio_nome"
        uf_sigla_select_municipio = "NULL AS uf_sigla"

    _create_table_with_logging(
        connection,
        CACHE_TABLES["resumo"],
        f"""
        CREATE TABLE {CACHE_TABLES['resumo']} AS
        SELECT
            COUNT(*) AS total_registros,
            COUNT(DISTINCT CASE WHEN uf_codigo IN (
                '11','12','13','14','15','16','17',
                '21','22','23','24','25','26','27','28','29',
                '31','32','33','35',
                '41','42','43',
                '50','51','52','53'
            ) THEN uf_codigo END) AS total_ufs,
            COUNT(DISTINCT CASE WHEN municipio_codigo IS NOT NULL AND municipio_codigo <> '0' THEN municipio_codigo END) AS total_municipios,
            SUM(CASE WHEN hospitalizado = 1 THEN 1 ELSE 0 END) AS total_hospitalizados,
            SUM(CASE WHEN obito = 1 THEN 1 ELSE 0 END) AS total_obitos,
            MIN(ano_notificacao) AS ano_min,
            MAX(ano_notificacao) AS ano_max
        FROM {TMP_BASE_TABLE}
        """,
    )

    _create_table_with_logging(
        connection,
        CACHE_TABLES["casos_por_mes"],
        f"""
        CREATE TABLE {CACHE_TABLES['casos_por_mes']} AS
        SELECT
            ano_notificacao,
            mes_notificacao,
            uf_codigo,
            municipio_codigo,
            COUNT(*) AS total
        FROM {TMP_BASE_TABLE}
        WHERE
            ano_notificacao IS NOT NULL
            AND mes_notificacao BETWEEN 1 AND 12
        GROUP BY ano_notificacao, mes_notificacao, uf_codigo, municipio_codigo
        """,
    )

    _create_table_with_logging(
        connection,
        CACHE_TABLES["distribuicao_sexo"],
        f"""
        CREATE TABLE {CACHE_TABLES['distribuicao_sexo']} AS
        SELECT
            ano_notificacao,
            uf_codigo,
            municipio_codigo,
            sexo,
            COUNT(*) AS total
        FROM {TMP_BASE_TABLE}
        WHERE sexo IS NOT NULL AND sexo <> '' AND sexo <> '0'
        GROUP BY ano_notificacao, uf_codigo, municipio_codigo, sexo
        """,
    )

    _create_table_with_logging(
        connection,
        CACHE_TABLES["distribuicao_classificacao"],
        f"""
        CREATE TABLE {CACHE_TABLES['distribuicao_classificacao']} AS
        SELECT
            ano_notificacao,
            uf_codigo,
            municipio_codigo,
            classificacao,
            COUNT(*) AS total
        FROM {TMP_BASE_TABLE}
        WHERE classificacao IS NOT NULL AND classificacao <> '' AND classificacao <> '0'
        GROUP BY ano_notificacao, uf_codigo, municipio_codigo, classificacao
        """,
    )

    _create_table_with_logging(
        connection,
        CACHE_TABLES["filtros_anos"],
        f"""
        CREATE TABLE {CACHE_TABLES['filtros_anos']} AS
        SELECT DISTINCT ano_notificacao
        FROM {TMP_BASE_TABLE}
        WHERE ano_notificacao IS NOT NULL
        ORDER BY ano_notificacao
        """,
    )

    _create_table_with_logging(
        connection,
        CACHE_TABLES["filtros_ufs"],
        f"""
        CREATE TABLE {CACHE_TABLES['filtros_ufs']} AS
        SELECT
            ano_notificacao,
            uf_codigo,
            uf_sigla,
            SUM(total) AS total
        FROM {CACHE_TABLES['casos_por_uf']}
        GROUP BY ano_notificacao, uf_codigo, uf_sigla
        """,
    )

    _create_table_with_logging(
        connection,
        CACHE_TABLES["filtros_municipios"],
        f"""
        CREATE TABLE {CACHE_TABLES['filtros_municipios']} AS
        SELECT
            ano_notificacao,
            uf_codigo,
            uf_sigla,
            municipio_codigo,
            municipio_nome,
            SUM(total) AS total
        FROM {CACHE_TABLES['casos_por_municipio']}
        GROUP BY ano_notificacao, uf_codigo, uf_sigla, municipio_codigo, municipio_nome
        """,
    )

    connection.execute(f"DROP TABLE IF EXISTS {TMP_BASE_TABLE}")
    connection.commit()


def _ensure_cache_indexes(connection: sqlite3.Connection) -> None:
    logger.info("Cache dashboard: iniciando criacao de indices das tabelas agregadas")
    started_at = time.perf_counter()

    statements = [
        f"CREATE INDEX IF NOT EXISTS idx_{CACHE_TABLES['casos_por_uf']}_ano_uf ON {CACHE_TABLES['casos_por_uf']}(ano_notificacao, uf_codigo)",
        f"CREATE INDEX IF NOT EXISTS idx_{CACHE_TABLES['casos_por_municipio']}_ano_uf_mun ON {CACHE_TABLES['casos_por_municipio']}(ano_notificacao, uf_codigo, municipio_codigo)",
        f"CREATE INDEX IF NOT EXISTS idx_{CACHE_TABLES['casos_por_mes']}_ano_mes_uf_mun ON {CACHE_TABLES['casos_por_mes']}(ano_notificacao, mes_notificacao, uf_codigo, municipio_codigo)",
        f"CREATE INDEX IF NOT EXISTS idx_{CACHE_TABLES['distribuicao_sexo']}_ano_uf_mun_sexo ON {CACHE_TABLES['distribuicao_sexo']}(ano_notificacao, uf_codigo, municipio_codigo, sexo)",
        f"CREATE INDEX IF NOT EXISTS idx_{CACHE_TABLES['distribuicao_classificacao']}_ano_uf_mun_class ON {CACHE_TABLES['distribuicao_classificacao']}(ano_notificacao, uf_codigo, municipio_codigo, classificacao)",
        f"CREATE INDEX IF NOT EXISTS idx_{CACHE_TABLES['filtros_municipios']}_ano_uf_mun ON {CACHE_TABLES['filtros_municipios']}(ano_notificacao, uf_codigo, municipio_codigo)",
        f"CREATE INDEX IF NOT EXISTS idx_{CACHE_TABLES['filtros_ufs']}_ano_uf ON {CACHE_TABLES['filtros_ufs']}(ano_notificacao, uf_codigo)",
        f"CREATE INDEX IF NOT EXISTS idx_{CACHE_TABLES['filtros_anos']}_ano ON {CACHE_TABLES['filtros_anos']}(ano_notificacao)",
    ]

    for statement in statements:
        connection.execute(statement)

    connection.commit()
    elapsed = time.perf_counter() - started_at
    logger.info(
        "Cache dashboard: indices criados/validados com sucesso | tempo=%.2fs",
        elapsed,
    )


def refresh_dashboard_cache(
    db_path: Path = DB_PATH,
    *,
    retries: int = 5,
    retry_delay_seconds: float = 2.0,
) -> None:
    """Recreate dashboard cache tables and indexes after ETL load."""
    last_error: Exception | None = None

    for attempt in range(1, retries + 1):
        try:
            with get_sqlite_connection(db_path) as connection:
                if not _table_exists(connection, TABLE_NAME):
                    logger.warning(
                        "Tabela %s nao encontrada. Cache de dashboard nao foi criado.",
                        TABLE_NAME,
                    )
                    return

                logger.info("Iniciando criacao das tabelas agregadas de dashboard.")
                _create_cache_tables(connection)
                _ensure_cache_indexes(connection)
                logger.info("Tabelas agregadas de dashboard atualizadas com sucesso.")
                return
        except sqlite3.OperationalError as exc:
            last_error = exc
            if "database is locked" not in str(exc).lower() or attempt == retries:
                raise

            logger.warning(
                "Banco bloqueado durante criacao do cache agregado (tentativa %s/%s). "
                "Nova tentativa em %.1fs.",
                attempt,
                retries,
                retry_delay_seconds,
            )
            time.sleep(retry_delay_seconds)

    if last_error is not None:
        raise last_error
