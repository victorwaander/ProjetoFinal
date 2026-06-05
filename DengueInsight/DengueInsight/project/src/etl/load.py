"""Load step: persist processed data incrementally to CSV and SQLite."""

from __future__ import annotations

import logging
from pathlib import Path
import time

import pandas as pd
import sqlite3

from src.config import (
    CLEAR_OLD_OUTPUTS_ON_START,
    CONSOLIDATED_PATH,
    DB_PATH,
    GENERATE_PROCESSED_CSV,
    OVERWRITE_DATABASE,
    OVERWRITE_PROCESSED_CSV,
    SQLITE_MAX_VARIABLES,
    SQLITE_TO_SQL_METHOD,
    SQLITE_WRITE_CHUNK_SIZE,
    TABLE_NAME,
)

logger = logging.getLogger(__name__)


def _safe_unlink(path: Path, artifact_name: str, retries: int = 3, delay_seconds: float = 0.5) -> bool:
    """Try removing a file with small retries, tolerating Windows file locks."""
    for attempt in range(1, retries + 1):
        try:
            path.unlink()
            logger.info("%s removido: %s", artifact_name, path)
            return True
        except FileNotFoundError:
            return True
        except PermissionError as exc:
            if attempt < retries:
                logger.warning(
                    "Nao foi possivel remover %s (tentativa %s/%s). Tentando novamente...",
                    path.name,
                    attempt,
                    retries,
                )
                time.sleep(delay_seconds)
                continue

            logger.warning(
                "Nao foi possivel remover %s porque o arquivo esta em uso por outro processo. "
                "O pipeline continuara e recriara a tabela via if_exists='replace'. Erro: %s",
                path,
                exc,
            )
            return False


def cleanup_previous_outputs() -> None:
    """Remove old output artifacts when configured to start from scratch."""
    if not CLEAR_OLD_OUTPUTS_ON_START:
        return

    if OVERWRITE_DATABASE and DB_PATH.exists():
        _safe_unlink(DB_PATH, "Banco anterior")

    if GENERATE_PROCESSED_CSV and OVERWRITE_PROCESSED_CSV and CONSOLIDATED_PATH.exists():
        _safe_unlink(CONSOLIDATED_PATH, "CSV processado anterior")


def write_chunk_to_sqlite(
    connection: sqlite3.Connection,
    chunk_df: pd.DataFrame,
    if_exists: str,
    table_name: str = TABLE_NAME,
) -> None:
    """Write a transformed chunk to SQLite with controlled batch inserts."""
    if SQLITE_TO_SQL_METHOD == "multi":
        n_columns = max(len(chunk_df.columns), 1)
        max_rows_per_statement = max(SQLITE_MAX_VARIABLES // n_columns, 1)
        safe_chunksize = max(1, min(SQLITE_WRITE_CHUNK_SIZE, max_rows_per_statement))
    else:
        safe_chunksize = SQLITE_WRITE_CHUNK_SIZE

    chunk_df.to_sql(
        name=table_name,
        con=connection,
        if_exists=if_exists,
        index=False,
        chunksize=safe_chunksize,
        method=SQLITE_TO_SQL_METHOD,
    )


def append_chunk_to_processed_csv(
    chunk_df: pd.DataFrame,
    output_path: Path,
    write_header: bool,
) -> None:
    """Append transformed chunk to processed CSV file."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    chunk_df.to_csv(
        output_path,
        mode="a",
        header=write_header,
        index=False,
        encoding="utf-8",
    )
