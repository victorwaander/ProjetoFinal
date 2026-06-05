"""Transform step: clean, normalize, and enrich dengue datasets chunk by chunk."""

from __future__ import annotations

import logging
from typing import Iterable

import pandas as pd

from src.config import (
    DATE_COLUMNS,
    FINAL_COLUMNS,
    INTEGER_COLUMNS,
    PRIORITY_COLUMNS,
    TEXT_COLUMNS,
)

logger = logging.getLogger(__name__)


def _normalize_column_name(column: object) -> str:
    """Normalize incoming column names to upper snake-like format."""
    clean = str(column).strip().upper()
    clean = "_".join(clean.split())
    return clean


def _standardize_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Standardize dataframe column names."""
    standardized = df.copy()
    standardized.columns = [_normalize_column_name(col) for col in standardized.columns]
    return standardized


def _ensure_priority_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Keep only priority columns while guaranteeing consistent schema."""
    output = pd.DataFrame(index=df.index)
    for column in PRIORITY_COLUMNS:
        if column in df.columns:
            output[column] = df[column]
        else:
            output[column] = pd.NA
    return output


def _normalize_blank_values(df: pd.DataFrame) -> pd.DataFrame:
    """Convert empty/blank strings to null values."""
    return df.replace(r"^\s*$", pd.NA, regex=True)


def _strip_strings(df: pd.DataFrame, columns: Iterable[str]) -> pd.DataFrame:
    """Trim leading and trailing spaces on selected text-like columns."""
    for column in columns:
        if column not in df.columns:
            continue

        df[column] = df[column].map(
            lambda value: value.strip() if isinstance(value, str) else value
        )
    return df


def _convert_dates(df: pd.DataFrame) -> pd.DataFrame:
    """Convert configured date columns using safe coercion."""
    for column in DATE_COLUMNS:
        if column in df.columns:
            df[column] = pd.to_datetime(df[column], errors="coerce")
    return df


def _derive_ano_notificacao(df: pd.DataFrame) -> pd.Series:
    """Derive notification year preferring DT_NOTIFIC and fallback NU_ANO."""
    year_from_date = df["DT_NOTIFIC"].dt.year.astype("Int32")
    year_from_nu_ano = pd.to_numeric(df["NU_ANO"], errors="coerce").astype("Int32")
    return year_from_date.fillna(year_from_nu_ano)


def _derive_mes_notificacao(df: pd.DataFrame) -> pd.Series:
    """Derive notification month from DT_NOTIFIC when available."""
    return df["DT_NOTIFIC"].dt.month.astype("Int32")


def _derive_uf_codigo_notificacao(df: pd.DataFrame) -> pd.Series:
    """Derive notification UF code from SG_UF_NOT."""
    return df["SG_UF_NOT"].astype("string")


def _derive_municipio_codigo_notificacao(df: pd.DataFrame) -> pd.Series:
    """Derive notification municipality code from ID_MUNICIP."""
    return df["ID_MUNICIP"].astype("string")


def _derive_idade_anos_aprox(df: pd.DataFrame) -> pd.Series:
    """Derive approximate age in years from SINAN coded NU_IDADE_N."""
    numeric = pd.to_numeric(df["NU_IDADE_N"], errors="coerce")
    as_int = numeric.round().astype("Int64")

    age_years = pd.Series(pd.NA, index=df.index, dtype="Float32")
    valid_mask = as_int.notna()
    if not valid_mask.any():
        return age_years

    coded = as_int[valid_mask].astype("string").str.zfill(4)
    unit = coded.str[0]
    quantity = pd.to_numeric(coded.str[1:], errors="coerce")

    mask_years = unit == "4"
    age_years.loc[quantity[mask_years].index] = quantity[mask_years].astype("Float32")

    mask_months = unit == "3"
    age_years.loc[quantity[mask_months].index] = (
        quantity[mask_months] / 12
    ).round(2).astype("Float32")

    mask_days = unit == "2"
    age_years.loc[quantity[mask_days].index] = (
        quantity[mask_days] / 365
    ).round(2).astype("Float32")

    # Abordagem conservadora para horas: 0 ano aproximado.
    mask_hours = unit == "1"
    age_years.loc[quantity[mask_hours].index] = 0.0

    return age_years


def _derive_obito(df: pd.DataFrame) -> pd.Series:
    """Conservative death flag based on DT_OBITO presence only."""
    return df["DT_OBITO"].notna().astype("Int8")


def _map_hospitalizacao_value(value: object) -> int | object:
    """Map hospitalization values conservatively.

    This is a cautious heuristic: only explicit positive/negative values are mapped.
    Unknown codings remain null for traceability.
    """
    if pd.isna(value):
        return pd.NA

    normalized = str(value).strip().upper()
    if normalized in {"1", "SIM", "S", "TRUE", "T"}:
        return 1
    if normalized in {"2", "NAO", "NÃO", "N", "FALSE", "F", "0"}:
        return 0
    return pd.NA


def _derive_hospitalizado(df: pd.DataFrame) -> pd.Series:
    """Conservative hospitalization flag derivation."""
    return df["HOSPITALIZ"].map(_map_hospitalizacao_value).astype("Int8")


def _optimize_dtypes(df: pd.DataFrame) -> pd.DataFrame:
    """Apply safe dtype downcasts to reduce memory usage."""
    for column in INTEGER_COLUMNS:
        if column in df.columns:
            df[column] = pd.to_numeric(df[column], errors="coerce").astype("Int32")

    for column in TEXT_COLUMNS:
        if column in df.columns:
            df[column] = df[column].astype("string")

    return df


def transform_chunk(df: pd.DataFrame, source_file: str) -> pd.DataFrame:
    """Apply full transformation pipeline for a single chunk."""
    transformed = _standardize_columns(df)
    transformed = _ensure_priority_columns(transformed)
    transformed = _normalize_blank_values(transformed)
    transformed = _strip_strings(transformed, TEXT_COLUMNS)
    transformed = _convert_dates(transformed)
    transformed = _optimize_dtypes(transformed)

    transformed["uf_codigo_notificacao"] = _derive_uf_codigo_notificacao(transformed)
    transformed["municipio_codigo_notificacao"] = _derive_municipio_codigo_notificacao(transformed)
    transformed["ano_notificacao"] = _derive_ano_notificacao(transformed)
    transformed["mes_notificacao"] = _derive_mes_notificacao(transformed)
    transformed["idade_anos_aprox"] = _derive_idade_anos_aprox(transformed)
    transformed["obito"] = _derive_obito(transformed)
    transformed["hospitalizado"] = _derive_hospitalizado(transformed)
    transformed["fonte_arquivo"] = source_file

    transformed["fonte_arquivo"] = transformed["fonte_arquivo"].astype("string")

    before = len(transformed)
    transformed = transformed.drop_duplicates().reset_index(drop=True)
    removed = before - len(transformed)
    if removed:
        logger.info("Duplicatas removidas no chunk de %s: %s", source_file, removed)

    return transformed[FINAL_COLUMNS]
