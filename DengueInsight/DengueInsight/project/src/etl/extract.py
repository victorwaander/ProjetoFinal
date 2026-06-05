"""Extract step: discover, stage, and stream source CSV files."""

from __future__ import annotations

import logging
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Generator, Iterable

import pandas as pd

from src.config import (
    CHUNK_SIZE,
    CSV_ENCODING_CANDIDATES,
    CSV_SEPARATOR_CANDIDATES,
    PRIORITY_COLUMNS,
    RAW_DIR,
    ROOT_DIR,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class CsvReadPlan:
    """Resolved plan used to read one CSV file efficiently."""

    file_path: Path
    separator: str
    encoding: str
    usecols: list[str] | None
    available_priority_columns: list[str]
    missing_priority_columns: list[str]


def _normalize_column_name(column: object) -> str:
    """Normalize incoming column names to upper snake-like format."""
    clean = str(column).strip().upper()
    clean = "_".join(clean.split())
    return clean


def _list_csv_files(directory: Path) -> list[Path]:
    """Return sorted CSV files for a given directory (non-recursive)."""
    return sorted(
        [path for path in directory.glob("*.csv") if path.is_file()],
        key=lambda p: p.name.lower(),
    )


def _should_copy(source: Path, target: Path) -> bool:
    """Decide whether source should be copied to target path."""
    if not target.exists():
        return True

    source_stat = source.stat()
    target_stat = target.stat()
    return (
        source_stat.st_size != target_stat.st_size
        or source_stat.st_mtime > target_stat.st_mtime
    )


def stage_root_csvs_to_raw(root_dir: Path = ROOT_DIR, raw_dir: Path = RAW_DIR) -> list[Path]:
    """Copy CSV files from root directory to data/raw for centralized processing."""
    raw_dir.mkdir(parents=True, exist_ok=True)

    root_csvs = _list_csv_files(root_dir)
    if not root_csvs:
        logger.info("Nenhum CSV encontrado na raiz do projeto: %s", root_dir)

    for source in root_csvs:
        destination = raw_dir / source.name
        try:
            if _should_copy(source, destination):
                shutil.copy2(source, destination)
                logger.info("CSV copiado para data/raw: %s", source.name)
            else:
                logger.info("CSV ja sincronizado em data/raw: %s", source.name)
        except Exception as exc:  # noqa: BLE001
            logger.exception("Falha ao copiar CSV '%s': %s", source.name, exc)

    raw_csvs = _list_csv_files(raw_dir)
    logger.info("Total de CSV(s) disponivel(eis) em data/raw: %s", len(raw_csvs))
    return raw_csvs


def _inspect_header(
    file_path: Path,
    separators: Iterable[str] = CSV_SEPARATOR_CANDIDATES,
    encodings: Iterable[str] = CSV_ENCODING_CANDIDATES,
) -> CsvReadPlan:
    """Inspect CSV header and build a robust read plan with usecols."""
    last_error: Exception | None = None
    separator_list = list(separators)
    encoding_list = list(encodings)

    for encoding in encoding_list:
        for separator in separator_list:
            try:
                header_df = pd.read_csv(
                    file_path,
                    sep=separator,
                    encoding=encoding,
                    nrows=0,
                    low_memory=False,
                )

                if len(header_df.columns) <= 1 and separator != separator_list[-1]:
                    continue

                original_columns = [str(col) for col in header_df.columns]
                normalized_map = {
                    col: _normalize_column_name(col) for col in original_columns
                }

                priority_original = [
                    col
                    for col in original_columns
                    if normalized_map[col] in PRIORITY_COLUMNS
                ]
                available_priority = [
                    normalized_map[col] for col in priority_original
                ]

                missing_priority = [
                    col for col in PRIORITY_COLUMNS if col not in available_priority
                ]

                usecols: list[str] | None
                if priority_original:
                    usecols = priority_original
                elif original_columns:
                    # Keep at least one column to preserve row count for file-level traceability.
                    usecols = [original_columns[0]]
                    logger.warning(
                        "Arquivo %s sem colunas prioritarias no cabecalho. "
                        "Usando coluna fallback '%s'.",
                        file_path.name,
                        original_columns[0],
                    )
                else:
                    usecols = None

                return CsvReadPlan(
                    file_path=file_path,
                    separator=separator,
                    encoding=encoding,
                    usecols=usecols,
                    available_priority_columns=available_priority,
                    missing_priority_columns=missing_priority,
                )
            except Exception as exc:  # noqa: BLE001
                last_error = exc

    raise RuntimeError(
        f"Nao foi possivel inspecionar o cabecalho de '{file_path.name}'."
    ) from last_error


def build_read_plan(file_path: Path) -> CsvReadPlan:
    """Public wrapper to create a read plan for one CSV file."""
    plan = _inspect_header(file_path)
    logger.info(
        "Plano de leitura para %s | sep='%s' | encoding='%s' | usecols=%s",
        file_path.name,
        plan.separator,
        plan.encoding,
        len(plan.usecols) if plan.usecols else "todas",
    )

    if plan.missing_priority_columns:
        logger.warning(
            "Arquivo %s sem %s coluna(s) prioritaria(s): %s",
            file_path.name,
            len(plan.missing_priority_columns),
            ", ".join(plan.missing_priority_columns),
        )

    return plan


def iter_csv_chunks(
    read_plan: CsvReadPlan,
    chunk_size: int = CHUNK_SIZE,
) -> Generator[tuple[int, pd.DataFrame], None, None]:
    """Yield chunks for a CSV file following a precomputed read plan."""
    chunk_iterator = pd.read_csv(
        read_plan.file_path,
        sep=read_plan.separator,
        encoding=read_plan.encoding,
        usecols=read_plan.usecols,
        chunksize=chunk_size,
        dtype="string",
        low_memory=False,
    )

    for chunk_index, chunk in enumerate(chunk_iterator, start=1):
        yield chunk_index, chunk
