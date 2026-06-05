"""Load helper for auxiliary IBGE municipalities reference table."""

from __future__ import annotations

import logging
import sqlite3
from pathlib import Path

import pandas as pd

from src.config import (
    CSV_ENCODING_CANDIDATES,
    CSV_SEPARATOR_CANDIDATES,
    REFERENCE_MUNICIPIOS_PATH,
    REFERENCE_OPTIONAL_COLUMNS,
    REFERENCE_REQUIRED_COLUMNS,
    REFERENCE_TABLE_NAME,
)

logger = logging.getLogger(__name__)


def _normalize_reference_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Normalize reference CSV header names for resilient matching."""
    normalized = df.copy()
    normalized.columns = [str(column).strip().lower() for column in normalized.columns]
    return normalized


def _read_reference_csv(csv_path: Path) -> pd.DataFrame:
    """Read municipios reference CSV trying configured separator/encoding candidates."""
    last_error: Exception | None = None
    separators = list(CSV_SEPARATOR_CANDIDATES)
    encodings = list(CSV_ENCODING_CANDIDATES)

    for encoding in encodings:
        for sep in separators:
            try:
                frame = pd.read_csv(
                    csv_path,
                    sep=sep,
                    encoding=encoding,
                    dtype="string",
                    low_memory=False,
                )
                if len(frame.columns) <= 1 and sep != separators[-1]:
                    continue
                return frame
            except Exception as exc:  # noqa: BLE001
                last_error = exc

    raise RuntimeError(
        f"Nao foi possivel ler o CSV de referencia '{csv_path.name}'."
    ) from last_error


def _validate_required_columns(df: pd.DataFrame) -> bool:
    """Validate if required columns are present in the reference dataframe."""
    available = set(df.columns)
    missing = [column for column in REFERENCE_REQUIRED_COLUMNS if column not in available]
    if missing:
        logger.error(
            "CSV de municipios invalido: colunas obrigatorias ausentes: %s",
            ", ".join(missing),
        )
        return False
    return True


def _normalize_reference_values(df: pd.DataFrame) -> pd.DataFrame:
    """Normalize strings and keep IBGE-like codes as text."""
    selected_columns = [
        column
        for column in [*REFERENCE_REQUIRED_COLUMNS, *REFERENCE_OPTIONAL_COLUMNS]
        if column in df.columns
    ]
    normalized = df[selected_columns].copy()

    for column in selected_columns:
        normalized[column] = normalized[column].astype("string").str.strip()

    normalized["uf_sigla"] = normalized["uf_sigla"].str.upper()

    for code_column in ("codigo_municipio", "uf_codigo"):
        normalized[code_column] = normalized[code_column].replace(r"^\s*$", pd.NA, regex=True)
        normalized[code_column] = normalized[code_column].str.replace(r"\.0+$", "", regex=True)

    normalized["nome_municipio"] = normalized["nome_municipio"].replace(r"^\s*$", pd.NA, regex=True)

    if "regiao" in normalized.columns:
        normalized["regiao"] = normalized["regiao"].replace(r"^\s*$", pd.NA, regex=True)

    normalized = normalized.dropna(subset=["codigo_municipio"]).drop_duplicates(
        subset=["codigo_municipio"], keep="first"
    )

    return normalized


def load_municipios_reference(
    connection: sqlite3.Connection,
    csv_path: Path = REFERENCE_MUNICIPIOS_PATH,
    table_name: str = REFERENCE_TABLE_NAME,
) -> bool:
    """Load municipios reference CSV into SQLite if file exists.

    Returns True when the table is loaded, False when skipped or invalid.
    """
    if not csv_path.exists():
        logger.warning(
            "Arquivo municipios_ibge.csv nao encontrado. Tabela auxiliar de municipios nao foi carregada."
        )
        return False

    try:
        logger.info("Carregando tabela auxiliar de municipios: %s", csv_path)
        raw_df = _read_reference_csv(csv_path)
        normalized_df = _normalize_reference_columns(raw_df)

        if not _validate_required_columns(normalized_df):
            return False

        to_load = _normalize_reference_values(normalized_df)
        if to_load.empty:
            logger.warning(
                "CSV de municipios nao possui linhas validas apos normalizacao."
            )
            return False

        to_load.to_sql(
            name=table_name,
            con=connection,
            if_exists="replace",
            index=False,
        )
        connection.commit()

        logger.info(
            "Tabela auxiliar '%s' carregada com %s registro(s).",
            table_name,
            len(to_load),
        )
        return True
    except Exception as exc:  # noqa: BLE001
        logger.exception("Falha ao carregar tabela auxiliar de municipios: %s", exc)
        return False
