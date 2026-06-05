"""Service layer with parameterized SQL queries for DengueInsight API."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from typing import Any

from src.config import DB_PATH, REFERENCE_TABLE_NAME, TABLE_NAME
from src.db.connection import get_sqlite_connection
from src.db.dashboard_cache import CACHE_TABLES

UF_CODE_TO_SIGLA = {
    "11": "RO",
    "12": "AC",
    "13": "AM",
    "14": "RR",
    "15": "PA",
    "16": "AP",
    "17": "TO",
    "21": "MA",
    "22": "PI",
    "23": "CE",
    "24": "RN",
    "25": "PB",
    "26": "PE",
    "27": "AL",
    "28": "SE",
    "29": "BA",
    "31": "MG",
    "32": "ES",
    "33": "RJ",
    "35": "SP",
    "41": "PR",
    "42": "SC",
    "43": "RS",
    "50": "MS",
    "51": "MT",
    "52": "GO",
    "53": "DF",
}
UF_SIGLA_TO_CODE = {sigla: code for code, sigla in UF_CODE_TO_SIGLA.items()}


@dataclass(frozen=True)
class Pagination:
    """Pagination parameters for table queries."""

    page: int
    page_size: int

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


def _fetch_one(sql: str, params: list[Any] | tuple[Any, ...] | None = None) -> dict[str, Any]:
    with get_sqlite_connection(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute(sql, params or []).fetchone()
    return dict(row) if row is not None else {}


def _fetch_all(sql: str, params: list[Any] | tuple[Any, ...] | None = None) -> list[dict[str, Any]]:
    with get_sqlite_connection(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(sql, params or []).fetchall()
    return [dict(row) for row in rows]


def _table_exists(table_name: str) -> bool:
    row = _fetch_one(
        "SELECT name FROM sqlite_master WHERE type='table' AND name = ?",
        [table_name],
    )
    return bool(row)


def _cache_exists(cache_key: str) -> bool:
    return _table_exists(CACHE_TABLES[cache_key])


def _table_columns(table_name: str) -> set[str]:
    rows = _fetch_all(f"PRAGMA table_info({table_name})")
    return {str(row["name"]) for row in rows}


def _pick_first_existing(columns: set[str], candidates: list[str]) -> str | None:
    for candidate in candidates:
        if candidate in columns:
            return candidate
    return None


def _expr_valid_value(column_ref: str) -> str:
    return (
        f"{column_ref} IS NOT NULL AND "
        f"TRIM(CAST({column_ref} AS TEXT)) <> '' AND "
        f"TRIM(CAST({column_ref} AS TEXT)) <> '0'"
    )


def _expr_truthy_sum(column_ref: str) -> str:
    return (
        "SUM(CASE "
        f"WHEN LOWER(TRIM(CAST({column_ref} AS TEXT))) IN ('1','true','t','sim','s') "
        "THEN 1 ELSE 0 END)"
    )


def _normalize_date_text(value: Any) -> Any:
    if isinstance(value, str) and " " in value:
        return value.split(" ")[0]
    return value


def _fallback_uf_sigla(code: Any) -> str | None:
    if code is None:
        return None
    return UF_CODE_TO_SIGLA.get(str(code).strip())


def _resolve_uf_filter(value: Any) -> tuple[str | None, str | None]:
    if value is None:
        return None, None

    text = str(value).strip().upper()
    if text == "":
        return None, None

    if text.isdigit():
        return text, None

    if text in UF_SIGLA_TO_CODE:
        return UF_SIGLA_TO_CODE[text], None

    if len(text) == 2:
        return None, text

    return None, None


def _lookup_uf_code_by_sigla(sigla: str) -> str | None:
    if not _table_exists(REFERENCE_TABLE_NAME):
        return None

    row = _fetch_one(
        f"SELECT uf_codigo FROM {REFERENCE_TABLE_NAME} WHERE UPPER(uf_sigla)=UPPER(?) LIMIT 1",
        [sigla],
    )
    value = row.get("uf_codigo") if row else None
    if value is None:
        return None
    return str(value).strip() or None


def _normalize_filters(filters: dict[str, Any]) -> dict[str, Any]:
    normalized = dict(filters)

    uf_code, uf_sigla = _resolve_uf_filter(normalized.get("uf"))
    if uf_sigla and not uf_code:
        uf_code = _lookup_uf_code_by_sigla(uf_sigla)
    normalized["uf"] = uf_code

    municipio = normalized.get("municipio")
    if municipio is not None:
        text = str(municipio).strip()
        normalized["municipio"] = text if text else None

    sexo = normalized.get("sexo")
    normalized["sexo"] = str(sexo).strip() if sexo not in (None, "") else None

    classif = normalized.get("classificacao")
    normalized["classificacao"] = str(classif).strip() if classif not in (None, "") else None

    ano = normalized.get("ano")
    normalized["ano"] = int(ano) if ano not in (None, "") else None

    return normalized


def _has_unsupported_filters(filters: dict[str, Any], supported: set[str]) -> bool:
    for key in ("ano", "uf", "municipio", "sexo", "classificacao"):
        value = filters.get(key)
        if value not in (None, "") and key not in supported:
            return True
    return False


def _build_cache_where(filters: dict[str, Any], *, alias: str = "t") -> tuple[str, list[Any]]:
    clauses: list[str] = []
    params: list[Any] = []

    if filters.get("ano") is not None:
        clauses.append(f"CAST({alias}.ano_notificacao AS INTEGER) = ?")
        params.append(filters["ano"])
    if filters.get("uf"):
        clauses.append(f"CAST({alias}.uf_codigo AS TEXT) = ?")
        params.append(filters["uf"])
    if filters.get("municipio") and str(filters["municipio"]).isdigit():
        clauses.append(f"CAST({alias}.municipio_codigo AS TEXT) = ?")
        params.append(str(filters["municipio"]))
    if filters.get("sexo"):
        clauses.append(f"CAST({alias}.sexo AS TEXT) = ?")
        params.append(filters["sexo"])
    if filters.get("classificacao"):
        clauses.append(f"CAST({alias}.classificacao AS TEXT) = ?")
        params.append(filters["classificacao"])

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    return where_sql, params


def _build_raw_where(
    filters: dict[str, Any],
    columns: set[str],
    *,
    alias: str = "c",
    allow_municipio_name: bool = False,
) -> tuple[str, list[Any]]:
    clauses: list[str] = []
    params: list[Any] = []

    ano_col = _pick_first_existing(columns, ["ano_notificacao", "NU_ANO"])
    uf_col = _pick_first_existing(columns, ["uf_codigo_notificacao", "SG_UF_NOT", "UF"])
    municipio_col = _pick_first_existing(columns, ["municipio_codigo_notificacao", "ID_MUNICIP", "MUNICIPIO"])
    sexo_col = _pick_first_existing(columns, ["CS_SEXO"])
    class_col = _pick_first_existing(columns, ["CLASSI_FIN"])

    if filters.get("ano") is not None and ano_col:
        clauses.append(f"CAST({alias}.{ano_col} AS INTEGER) = ?")
        params.append(filters["ano"])

    if filters.get("uf") and uf_col:
        clauses.append(f"CAST({alias}.{uf_col} AS TEXT) = ?")
        params.append(str(filters["uf"]))

    municipio = filters.get("municipio")
    if municipio and municipio_col:
        if str(municipio).isdigit():
            clauses.append(f"CAST({alias}.{municipio_col} AS TEXT) = ?")
            params.append(str(municipio))
        elif allow_municipio_name and _table_exists(REFERENCE_TABLE_NAME):
            clauses.append(
                "EXISTS ("
                f"SELECT 1 FROM {REFERENCE_TABLE_NAME} mm "
                f"WHERE CAST(mm.codigo_municipio AS TEXT)=CAST({alias}.{municipio_col} AS TEXT) "
                "AND UPPER(mm.nome_municipio)=UPPER(?)"
                ")"
            )
            params.append(str(municipio))

    if filters.get("sexo") and sexo_col:
        clauses.append(f"CAST({alias}.{sexo_col} AS TEXT) = ?")
        params.append(str(filters["sexo"]))

    if filters.get("classificacao") and class_col:
        clauses.append(f"CAST({alias}.{class_col} AS TEXT) = ?")
        params.append(str(filters["classificacao"]))

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    return where_sql, params


def get_resumo() -> dict[str, Any]:
    if _cache_exists("resumo"):
        row = _fetch_one(f"SELECT * FROM {CACHE_TABLES['resumo']} LIMIT 1")
        if row:
            return row

    columns = _table_columns(TABLE_NAME)
    municipio_col = _pick_first_existing(columns, ["municipio_codigo_notificacao", "ID_MUNICIP", "MUNICIPIO"]) or "ID_MUNICIP"
    uf_col = _pick_first_existing(columns, ["uf_codigo_notificacao", "SG_UF_NOT", "UF"]) or "SG_UF_NOT"
    ano_col = _pick_first_existing(columns, ["ano_notificacao", "NU_ANO"]) or "NU_ANO"
    obito_col = _pick_first_existing(columns, ["obito"])
    hospitalizado_col = _pick_first_existing(columns, ["hospitalizado"])

    obito_expr = _expr_truthy_sum(f"c.{obito_col}") if obito_col else "SUM(CASE WHEN c.DT_OBITO IS NOT NULL THEN 1 ELSE 0 END)"
    hosp_expr = (
        _expr_truthy_sum(f"c.{hospitalizado_col}")
        if hospitalizado_col
        else "SUM(CASE WHEN LOWER(TRIM(CAST(c.HOSPITALIZ AS TEXT))) IN ('1','true','t','sim','s') THEN 1 ELSE 0 END)"
    )

    sql = f"""
        SELECT
            COUNT(*) AS total_registros,
            COUNT(DISTINCT CASE WHEN {_expr_valid_value(f'c.{uf_col}')} THEN CAST(c.{uf_col} AS TEXT) END) AS total_ufs,
            COUNT(DISTINCT CASE WHEN {_expr_valid_value(f'c.{municipio_col}')} THEN CAST(c.{municipio_col} AS TEXT) END) AS total_municipios,
            {hosp_expr} AS total_hospitalizados,
            {obito_expr} AS total_obitos,
            MIN(CAST(c.{ano_col} AS INTEGER)) AS ano_min,
            MAX(CAST(c.{ano_col} AS INTEGER)) AS ano_max
        FROM {TABLE_NAME} c
    """
    return _fetch_one(sql)


def get_casos_por_uf(filters: dict[str, Any]) -> list[dict[str, Any]]:
    normalized = _normalize_filters(filters)

    if _cache_exists("casos_por_uf") and not _has_unsupported_filters(normalized, {"ano", "uf"}):
        where_sql, params = _build_cache_where(normalized)
        sql = f"""
            SELECT
                CAST(t.uf_codigo AS TEXT) AS uf_codigo,
                MAX(t.uf_sigla) AS uf_sigla,
                SUM(t.total) AS total
            FROM {CACHE_TABLES['casos_por_uf']} t
            {where_sql}
            GROUP BY CAST(t.uf_codigo AS TEXT)
            ORDER BY total DESC
        """
        rows = _fetch_all(sql, params)
        for row in rows:
            if not row.get("uf_sigla"):
                row["uf_sigla"] = _fallback_uf_sigla(row.get("uf_codigo"))
        return rows

    columns = _table_columns(TABLE_NAME)
    where_sql, params = _build_raw_where(normalized, columns, alias="c", allow_municipio_name=True)
    uf_col = _pick_first_existing(columns, ["uf_codigo_notificacao", "SG_UF_NOT", "UF"]) or "SG_UF_NOT"
    valid_uf = _expr_valid_value(f"c.{uf_col}")
    where_sql = f"{where_sql} AND {valid_uf}" if where_sql else f"WHERE {valid_uf}"

    sql = f"""
        SELECT CAST(c.{uf_col} AS TEXT) AS uf_codigo, COUNT(*) AS total
        FROM {TABLE_NAME} c
        {where_sql}
        GROUP BY CAST(c.{uf_col} AS TEXT)
        ORDER BY total DESC
    """
    rows = _fetch_all(sql, params)
    for row in rows:
        row["uf_sigla"] = _fallback_uf_sigla(row.get("uf_codigo"))
    return rows


def get_casos_por_municipio(filters: dict[str, Any], limit: int) -> list[dict[str, Any]]:
    normalized = _normalize_filters(filters)

    if _cache_exists("casos_por_municipio") and not _has_unsupported_filters(normalized, {"ano", "uf", "municipio"}):
        where_sql, params = _build_cache_where(normalized)
        sql = f"""
            SELECT
                CAST(t.municipio_codigo AS TEXT) AS municipio_codigo,
                MAX(t.municipio_nome) AS municipio_nome,
                CAST(t.uf_codigo AS TEXT) AS uf_codigo,
                MAX(t.uf_sigla) AS uf_sigla,
                SUM(t.total) AS total
            FROM {CACHE_TABLES['casos_por_municipio']} t
            {where_sql}
            GROUP BY CAST(t.municipio_codigo AS TEXT), CAST(t.uf_codigo AS TEXT)
            ORDER BY total DESC
            LIMIT ?
        """
        rows = _fetch_all(sql, [*params, limit])
        for row in rows:
            if not row.get("uf_sigla"):
                row["uf_sigla"] = _fallback_uf_sigla(row.get("uf_codigo"))
        return rows

    columns = _table_columns(TABLE_NAME)
    where_sql, params = _build_raw_where(normalized, columns, alias="c", allow_municipio_name=True)
    mun_col = _pick_first_existing(columns, ["municipio_codigo_notificacao", "ID_MUNICIP", "MUNICIPIO"]) or "ID_MUNICIP"
    uf_col = _pick_first_existing(columns, ["uf_codigo_notificacao", "SG_UF_NOT", "UF"]) or "SG_UF_NOT"

    valid_mun = _expr_valid_value(f"c.{mun_col}")
    valid_uf = _expr_valid_value(f"c.{uf_col}")
    where_sql = f"{where_sql} AND {valid_mun} AND {valid_uf}" if where_sql else f"WHERE {valid_mun} AND {valid_uf}"

    sql = f"""
        SELECT
            CAST(c.{mun_col} AS TEXT) AS municipio_codigo,
            CAST(c.{uf_col} AS TEXT) AS uf_codigo,
            COUNT(*) AS total
        FROM {TABLE_NAME} c
        {where_sql}
        GROUP BY CAST(c.{mun_col} AS TEXT), CAST(c.{uf_col} AS TEXT)
        ORDER BY total DESC
        LIMIT ?
    """
    rows = _fetch_all(sql, [*params, limit])

    if _table_exists(REFERENCE_TABLE_NAME) and rows:
        codes = sorted({row["municipio_codigo"] for row in rows if row.get("municipio_codigo")})
        if codes:
            placeholders = ",".join(["?"] * len(codes))
            refs = _fetch_all(
                f"SELECT CAST(codigo_municipio AS TEXT) AS codigo, nome_municipio, uf_sigla FROM {REFERENCE_TABLE_NAME} WHERE CAST(codigo_municipio AS TEXT) IN ({placeholders})",
                codes,
            )
            ref_map = {item["codigo"]: item for item in refs}
            for row in rows:
                ref = ref_map.get(row["municipio_codigo"], {})
                row["municipio_nome"] = ref.get("nome_municipio")
                row["uf_sigla"] = ref.get("uf_sigla") or _fallback_uf_sigla(row.get("uf_codigo"))
    else:
        for row in rows:
            row["municipio_nome"] = None
            row["uf_sigla"] = _fallback_uf_sigla(row.get("uf_codigo"))

    return rows


def get_casos_por_mes(filters: dict[str, Any]) -> list[dict[str, Any]]:
    normalized = _normalize_filters(filters)

    if _cache_exists("casos_por_mes") and not _has_unsupported_filters(normalized, {"ano", "uf", "municipio"}):
        where_sql, params = _build_cache_where(normalized)
        sql = f"""
            SELECT
                CAST(t.ano_notificacao AS INTEGER) AS ano,
                CAST(t.mes_notificacao AS INTEGER) AS mes,
                SUM(t.total) AS total
            FROM {CACHE_TABLES['casos_por_mes']} t
            {where_sql}
            GROUP BY ano, mes
            ORDER BY ano, mes
        """
        return _fetch_all(sql, params)

    columns = _table_columns(TABLE_NAME)
    where_sql, params = _build_raw_where(normalized, columns, alias="c", allow_municipio_name=True)
    ano_col = _pick_first_existing(columns, ["ano_notificacao"])
    mes_col = _pick_first_existing(columns, ["mes_notificacao"])
    dt_col = _pick_first_existing(columns, ["DT_NOTIFIC"])

    if ano_col and mes_col:
        sql = f"""
            SELECT CAST(c.{ano_col} AS INTEGER) AS ano, CAST(c.{mes_col} AS INTEGER) AS mes, COUNT(*) AS total
            FROM {TABLE_NAME} c
            {where_sql}
            GROUP BY ano, mes
            ORDER BY ano, mes
        """
        return _fetch_all(sql, params)

    if dt_col:
        sql = f"""
            SELECT
                CAST(strftime('%Y', c.{dt_col}) AS INTEGER) AS ano,
                CAST(strftime('%m', c.{dt_col}) AS INTEGER) AS mes,
                COUNT(*) AS total
            FROM {TABLE_NAME} c
            {where_sql}
            GROUP BY ano, mes
            ORDER BY ano, mes
        """
        return _fetch_all(sql, params)

    return []


def get_distribuicao_sexo(filters: dict[str, Any]) -> list[dict[str, Any]]:
    normalized = _normalize_filters(filters)

    if _cache_exists("distribuicao_sexo") and not _has_unsupported_filters(normalized, {"ano", "uf", "municipio", "sexo"}):
        where_sql, params = _build_cache_where(normalized)
        final_where = (
            f"{where_sql} AND t.sexo IS NOT NULL AND t.sexo <> '' AND t.sexo <> '0'"
            if where_sql else "WHERE t.sexo IS NOT NULL AND t.sexo <> '' AND t.sexo <> '0'"
        )
        sql = f"""
            SELECT CAST(t.sexo AS TEXT) AS sexo, SUM(t.total) AS total
            FROM {CACHE_TABLES['distribuicao_sexo']} t
            {final_where}
            GROUP BY CAST(t.sexo AS TEXT)
            ORDER BY total DESC
        """
        return _fetch_all(sql, params)

    columns = _table_columns(TABLE_NAME)
    where_sql, params = _build_raw_where(normalized, columns, alias="c", allow_municipio_name=True)
    sexo_col = _pick_first_existing(columns, ["CS_SEXO"]) or "CS_SEXO"
    valid_sexo = _expr_valid_value(f"c.{sexo_col}")
    where_sql = f"{where_sql} AND {valid_sexo}" if where_sql else f"WHERE {valid_sexo}"

    sql = f"""
        SELECT CAST(c.{sexo_col} AS TEXT) AS sexo, COUNT(*) AS total
        FROM {TABLE_NAME} c
        {where_sql}
        GROUP BY CAST(c.{sexo_col} AS TEXT)
        ORDER BY total DESC
    """
    return _fetch_all(sql, params)


def get_distribuicao_classificacao(filters: dict[str, Any]) -> list[dict[str, Any]]:
    normalized = _normalize_filters(filters)

    if _cache_exists("distribuicao_classificacao") and not _has_unsupported_filters(normalized, {"ano", "uf", "municipio", "classificacao"}):
        where_sql, params = _build_cache_where(normalized)
        final_where = (
            f"{where_sql} AND t.classificacao IS NOT NULL AND t.classificacao <> '' AND t.classificacao <> '0'"
            if where_sql else "WHERE t.classificacao IS NOT NULL AND t.classificacao <> '' AND t.classificacao <> '0'"
        )
        sql = f"""
            SELECT CAST(t.classificacao AS TEXT) AS classificacao, SUM(t.total) AS total
            FROM {CACHE_TABLES['distribuicao_classificacao']} t
            {final_where}
            GROUP BY CAST(t.classificacao AS TEXT)
            ORDER BY total DESC
        """
        return _fetch_all(sql, params)

    columns = _table_columns(TABLE_NAME)
    where_sql, params = _build_raw_where(normalized, columns, alias="c", allow_municipio_name=True)
    class_col = _pick_first_existing(columns, ["CLASSI_FIN"]) or "CLASSI_FIN"
    valid_class = _expr_valid_value(f"c.{class_col}")
    where_sql = f"{where_sql} AND {valid_class}" if where_sql else f"WHERE {valid_class}"

    sql = f"""
        SELECT CAST(c.{class_col} AS TEXT) AS classificacao, COUNT(*) AS total
        FROM {TABLE_NAME} c
        {where_sql}
        GROUP BY CAST(c.{class_col} AS TEXT)
        ORDER BY total DESC
    """
    return _fetch_all(sql, params)


def get_casos(filters: dict[str, Any], pagination: Pagination) -> dict[str, Any]:
    normalized = _normalize_filters(filters)
    columns = _table_columns(TABLE_NAME)
    where_sql, params = _build_raw_where(normalized, columns, alias="c", allow_municipio_name=True)

    dt_col = _pick_first_existing(columns, ["DT_NOTIFIC"]) or "DT_NOTIFIC"
    ano_col = _pick_first_existing(columns, ["ano_notificacao", "NU_ANO"]) or "ano_notificacao"
    uf_col = _pick_first_existing(columns, ["uf_codigo_notificacao", "SG_UF_NOT", "UF"]) or "SG_UF_NOT"
    mun_col = _pick_first_existing(columns, ["municipio_codigo_notificacao", "ID_MUNICIP", "MUNICIPIO"]) or "ID_MUNICIP"
    sexo_col = _pick_first_existing(columns, ["CS_SEXO"]) or "CS_SEXO"
    idade_col = _pick_first_existing(columns, ["idade_anos_aprox", "NU_IDADE_N"]) or "idade_anos_aprox"
    class_col = _pick_first_existing(columns, ["CLASSI_FIN"]) or "CLASSI_FIN"
    hosp_col = _pick_first_existing(columns, ["hospitalizado", "HOSPITALIZ"]) or "hospitalizado"
    obito_col = _pick_first_existing(columns, ["obito", "DT_OBITO"]) or "obito"

    if not where_sql and _cache_exists("resumo"):
        total = int(_fetch_one(f"SELECT total_registros AS total FROM {CACHE_TABLES['resumo']} LIMIT 1").get("total", 0))
    else:
        total = int(_fetch_one(f"SELECT COUNT(*) AS total FROM {TABLE_NAME} c {where_sql}", params).get("total", 0))

    data_sql = f"""
        SELECT
            c.{dt_col} AS dt_notific,
            c.{ano_col} AS ano_notificacao,
            CAST(c.{uf_col} AS TEXT) AS uf_codigo,
            CAST(c.{mun_col} AS TEXT) AS municipio_codigo,
            CAST(c.{sexo_col} AS TEXT) AS sexo,
            c.{idade_col} AS idade_anos_aprox,
            CAST(c.{class_col} AS TEXT) AS classi_fin,
            c.{hosp_col} AS hospitalizado,
            c.{obito_col} AS obito
        FROM {TABLE_NAME} c
        {where_sql}
        ORDER BY CAST(c.{ano_col} AS INTEGER) DESC, c.{dt_col} DESC
        LIMIT ? OFFSET ?
    """
    rows = _fetch_all(data_sql, [*params, pagination.page_size, pagination.offset])

    municipio_lookup: dict[str, dict[str, Any]] = {}
    if _table_exists(REFERENCE_TABLE_NAME) and rows:
        codes = sorted({str(r["municipio_codigo"]).strip() for r in rows if r.get("municipio_codigo")})
        if codes:
            placeholders = ",".join(["?"] * len(codes))
            refs = _fetch_all(
                f"SELECT CAST(codigo_municipio AS TEXT) AS codigo_municipio, nome_municipio, uf_sigla FROM {REFERENCE_TABLE_NAME} WHERE CAST(codigo_municipio AS TEXT) IN ({placeholders})",
                codes,
            )
            municipio_lookup = {str(item["codigo_municipio"]).strip(): item for item in refs}

    for row in rows:
        row["dt_notific"] = _normalize_date_text(row.get("dt_notific"))
        mun = str(row.get("municipio_codigo") or "").strip()
        ref = municipio_lookup.get(mun, {})
        row["municipio_nome"] = ref.get("nome_municipio")
        row["uf_sigla"] = ref.get("uf_sigla") or _fallback_uf_sigla(row.get("uf_codigo"))

    return {
        "page": pagination.page,
        "page_size": pagination.page_size,
        "total": total,
        "results": rows,
    }


def get_filtros(
    filters: dict[str, Any] | None = None,
    include_municipios: bool = False,
    municipios_limit: int = 200,
) -> dict[str, Any]:
    normalized = _normalize_filters(filters or {})

    cache_ready = all(
        _cache_exists(key)
        for key in ("filtros_anos", "filtros_ufs", "filtros_municipios", "distribuicao_sexo")
    )

    if cache_ready:
        anos_rows = _fetch_all(
            f"SELECT DISTINCT CAST(ano_notificacao AS INTEGER) AS ano FROM {CACHE_TABLES['filtros_anos']} ORDER BY ano"
        )

        where_parts: list[str] = []
        params: list[Any] = []
        if normalized.get("ano") is not None:
            where_parts.append("CAST(ano_notificacao AS INTEGER) = ?")
            params.append(normalized["ano"])
        if normalized.get("uf"):
            where_parts.append("CAST(uf_codigo AS TEXT) = ?")
            params.append(normalized["uf"])

        where_sql = f"WHERE {' AND '.join(where_parts)}" if where_parts else ""

        ufs_rows = _fetch_all(
            f"""
            SELECT CAST(uf_codigo AS TEXT) AS codigo, MAX(uf_sigla) AS sigla, SUM(total) AS total
            FROM {CACHE_TABLES['filtros_ufs']}
            {where_sql}
            GROUP BY CAST(uf_codigo AS TEXT)
            ORDER BY total DESC
            """,
            params,
        )

        sex_where_parts = list(where_parts)
        sex_params = list(params)
        if normalized.get("municipio") and str(normalized["municipio"]).isdigit():
            sex_where_parts.append("CAST(municipio_codigo AS TEXT) = ?")
            sex_params.append(str(normalized["municipio"]))

        sex_where = f"WHERE {' AND '.join(sex_where_parts)}" if sex_where_parts else ""
        sex_rows = _fetch_all(
            f"""
            SELECT CAST(sexo AS TEXT) AS sexo, SUM(total) AS total
            FROM {CACHE_TABLES['distribuicao_sexo']}
            {sex_where}
            GROUP BY CAST(sexo AS TEXT)
            ORDER BY total DESC
            """,
            sex_params,
        )

        payload: dict[str, Any] = {
            "anos": [row["ano"] for row in anos_rows if row.get("ano") is not None],
            "ufs": [
                {
                    "codigo": row["codigo"],
                    "sigla": row.get("sigla") or _fallback_uf_sigla(row.get("codigo")),
                }
                for row in ufs_rows
            ],
            "sexos": [row["sexo"] for row in sex_rows],
        }

        if include_municipios:
            mun_where_parts = list(where_parts)
            mun_params = list(params)
            if normalized.get("municipio") and str(normalized["municipio"]).isdigit():
                mun_where_parts.append("CAST(municipio_codigo AS TEXT) = ?")
                mun_params.append(str(normalized["municipio"]))

            mun_where = f"WHERE {' AND '.join(mun_where_parts)}" if mun_where_parts else ""

            mun_rows = _fetch_all(
                f"""
                SELECT
                    CAST(municipio_codigo AS TEXT) AS codigo,
                    MAX(municipio_nome) AS nome,
                    CAST(uf_codigo AS TEXT) AS uf_codigo,
                    MAX(uf_sigla) AS uf_sigla,
                    SUM(total) AS total
                FROM {CACHE_TABLES['filtros_municipios']}
                {mun_where}
                GROUP BY CAST(municipio_codigo AS TEXT), CAST(uf_codigo AS TEXT)
                ORDER BY total DESC
                LIMIT ?
                """,
                [*mun_params, municipios_limit],
            )

            payload["municipios"] = [
                {
                    "codigo": row["codigo"],
                    "nome": row.get("nome"),
                    "uf_codigo": row.get("uf_codigo"),
                    "uf_sigla": row.get("uf_sigla") or _fallback_uf_sigla(row.get("uf_codigo")),
                }
                for row in mun_rows
            ]

        return payload

    # Fallback raw
    columns = _table_columns(TABLE_NAME)
    where_sql, params = _build_raw_where(normalized, columns, alias="c", allow_municipio_name=True)

    ano_col = _pick_first_existing(columns, ["ano_notificacao", "NU_ANO"]) or "ano_notificacao"
    uf_col = _pick_first_existing(columns, ["uf_codigo_notificacao", "SG_UF_NOT", "UF"]) or "SG_UF_NOT"
    sexo_col = _pick_first_existing(columns, ["CS_SEXO"]) or "CS_SEXO"
    mun_col = _pick_first_existing(columns, ["municipio_codigo_notificacao", "ID_MUNICIP", "MUNICIPIO"]) or "ID_MUNICIP"

    anos = _fetch_all(
        f"SELECT DISTINCT CAST(c.{ano_col} AS INTEGER) AS ano FROM {TABLE_NAME} c WHERE {_expr_valid_value(f'c.{ano_col}')} ORDER BY ano"
    )

    ufs_sql = f"SELECT DISTINCT CAST(c.{uf_col} AS TEXT) AS codigo FROM {TABLE_NAME} c {where_sql}"
    if where_sql:
        ufs_sql += f" AND {_expr_valid_value(f'c.{uf_col}')}"
    else:
        ufs_sql += f" WHERE {_expr_valid_value(f'c.{uf_col}')}"

    sexos_sql = f"SELECT DISTINCT CAST(c.{sexo_col} AS TEXT) AS sexo FROM {TABLE_NAME} c {where_sql}"
    if where_sql:
        sexos_sql += f" AND {_expr_valid_value(f'c.{sexo_col}')}"
    else:
        sexos_sql += f" WHERE {_expr_valid_value(f'c.{sexo_col}')}"

    ufs_rows = _fetch_all(ufs_sql, params)
    sexos_rows = _fetch_all(sexos_sql, params)

    payload: dict[str, Any] = {
        "anos": [row["ano"] for row in anos if row.get("ano") is not None],
        "ufs": [{"codigo": row["codigo"], "sigla": _fallback_uf_sigla(row["codigo"])} for row in ufs_rows],
        "sexos": [row["sexo"] for row in sexos_rows],
    }

    if include_municipios:
        mun_sql = f"""
            SELECT CAST(c.{mun_col} AS TEXT) AS codigo, CAST(c.{uf_col} AS TEXT) AS uf_codigo, COUNT(*) AS total
            FROM {TABLE_NAME} c
            {where_sql}
        """
        if where_sql:
            mun_sql += f" AND {_expr_valid_value(f'c.{mun_col}')}"
        else:
            mun_sql += f" WHERE {_expr_valid_value(f'c.{mun_col}')}"
        mun_sql += f" GROUP BY CAST(c.{mun_col} AS TEXT), CAST(c.{uf_col} AS TEXT) ORDER BY total DESC LIMIT ?"

        mun_rows = _fetch_all(mun_sql, [*params, municipios_limit])
        payload["municipios"] = [
            {
                "codigo": row["codigo"],
                "nome": None,
                "uf_codigo": row["uf_codigo"],
                "uf_sigla": _fallback_uf_sigla(row["uf_codigo"]),
            }
            for row in mun_rows
        ]

    return payload
