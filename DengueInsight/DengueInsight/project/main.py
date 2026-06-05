"""Entry point for Fase 1 dengue ETL pipeline."""

from __future__ import annotations

import gc
import logging
import time

from src.config import (
    CHUNK_SIZE,
    CONSOLIDATED_PATH,
    DB_PATH,
    DEV_MODE,
    GC_COLLECT_EVERY_N_CHUNKS,
    GENERATE_PROCESSED_CSV,
    MAX_CHUNKS_PER_FILE,
    OVERWRITE_DATABASE,
    TABLE_NAME,
    ensure_directories,
    setup_logging,
)
from src.db.connection import get_sqlite_connection
from src.db.dashboard_cache import refresh_dashboard_cache
from src.db.indexes import ensure_dashboard_indexes, ensure_reference_indexes
from src.etl.extract import build_read_plan, iter_csv_chunks, stage_root_csvs_to_raw
from src.etl.load import (
    append_chunk_to_processed_csv,
    cleanup_previous_outputs,
    write_chunk_to_sqlite,
)
from src.etl.reference_load import load_municipios_reference
from src.etl.transform import transform_chunk

logger = logging.getLogger(__name__)


def run_pipeline() -> None:
    """Run the memory-efficient ETL pipeline using incremental chunk processing."""
    setup_logging()
    ensure_directories()
    cleanup_previous_outputs()

    logger.info(
        "Iniciando pipeline ETL - Fase 1 | chunk_size=%s | csv_processado=%s",
        CHUNK_SIZE,
        GENERATE_PROCESSED_CSV,
    )

    raw_csv_files = stage_root_csvs_to_raw()
    if not raw_csv_files:
        logger.warning("Pipeline encerrado: nenhum CSV encontrado para processamento.")
        return

    total_rows_loaded = 0
    total_chunks_processed = 0
    total_files_processed = 0

    sqlite_initialized = not OVERWRITE_DATABASE and DB_PATH.exists()
    csv_header_written = False

    pipeline_start = time.perf_counter()

    with get_sqlite_connection(DB_PATH) as connection:
        for csv_file in raw_csv_files:
            file_start = time.perf_counter()
            file_rows_loaded = 0
            file_chunks_processed = 0

            logger.info("Arquivo iniciado: %s", csv_file.name)

            try:
                read_plan = build_read_plan(csv_file)
            except Exception as exc:  # noqa: BLE001
                logger.exception(
                    "Falha ao preparar leitura de '%s': %s", csv_file.name, exc
                )
                continue

            try:
                for chunk_index, raw_chunk in iter_csv_chunks(read_plan, CHUNK_SIZE):
                    if DEV_MODE and MAX_CHUNKS_PER_FILE is not None and chunk_index > MAX_CHUNKS_PER_FILE:
                        logger.info(
                            "DEV_MODE ativo: limite de %s chunk(s) para %s atingido.",
                            MAX_CHUNKS_PER_FILE,
                            csv_file.name,
                        )
                        break

                    chunk_start = time.perf_counter()

                    transformed_chunk = transform_chunk(raw_chunk, csv_file.name)
                    if transformed_chunk.empty:
                        logger.info(
                            "Chunk vazio apos transformacao | arquivo=%s | chunk=%s",
                            csv_file.name,
                            chunk_index,
                        )
                        continue

                    if_exists_mode = "append" if sqlite_initialized else "replace"
                    write_chunk_to_sqlite(
                        connection=connection,
                        chunk_df=transformed_chunk,
                        if_exists=if_exists_mode,
                        table_name=TABLE_NAME,
                    )
                    sqlite_initialized = True

                    if GENERATE_PROCESSED_CSV:
                        append_chunk_to_processed_csv(
                            chunk_df=transformed_chunk,
                            output_path=CONSOLIDATED_PATH,
                            write_header=not csv_header_written,
                        )
                        csv_header_written = True

                    loaded_rows = len(transformed_chunk)
                    total_rows_loaded += loaded_rows
                    file_rows_loaded += loaded_rows

                    total_chunks_processed += 1
                    file_chunks_processed += 1

                    chunk_elapsed = time.perf_counter() - chunk_start
                    logger.info(
                        "Chunk processado | arquivo=%s | chunk=%s | linhas=%s | acumulado=%s | tempo=%.2fs",
                        csv_file.name,
                        chunk_index,
                        loaded_rows,
                        total_rows_loaded,
                        chunk_elapsed,
                    )

                    del raw_chunk
                    del transformed_chunk

                    if total_chunks_processed % GC_COLLECT_EVERY_N_CHUNKS == 0:
                        gc.collect()

                connection.commit()
                total_files_processed += 1
                file_elapsed = time.perf_counter() - file_start
                logger.info(
                    "Arquivo finalizado: %s | chunks=%s | linhas=%s | tempo=%.2fs",
                    csv_file.name,
                    file_chunks_processed,
                    file_rows_loaded,
                    file_elapsed,
                )
            except Exception as exc:  # noqa: BLE001
                logger.exception("Falha ao processar '%s': %s", csv_file.name, exc)
                connection.commit()

    pipeline_elapsed = time.perf_counter() - pipeline_start

    if not sqlite_initialized:
        logger.warning("Pipeline finalizado sem gravar dados na tabela %s.", TABLE_NAME)
        return

    reference_loaded = False
    try:
        logger.info("Iniciando carga da tabela auxiliar de municipios.")
        with get_sqlite_connection(DB_PATH) as connection:
            reference_loaded = load_municipios_reference(connection)
        if reference_loaded:
            logger.info("Carga da tabela auxiliar de municipios finalizada com sucesso.")
        else:
            logger.info("Carga da tabela auxiliar de municipios concluida sem criacao da tabela.")
    except Exception as exc:  # noqa: BLE001
        logger.exception("Falha na carga da tabela auxiliar de municipios: %s", exc)

    indexes_start = time.perf_counter()
    try:
        logger.info("Iniciando criacao de indices do SQLite.")
        ensure_dashboard_indexes(DB_PATH)
        ensure_reference_indexes(DB_PATH)
        refresh_dashboard_cache(DB_PATH)
        indexes_elapsed = time.perf_counter() - indexes_start
        logger.info(
            "Criacao de indices e cache agregado finalizada com sucesso em %.2fs.",
            indexes_elapsed,
        )
    except Exception as exc:  # noqa: BLE001
        logger.exception("Falha ao criar indices do SQLite: %s", exc)

    logger.info(
        "Pipeline finalizado com sucesso | arquivos=%s | chunks=%s | linhas=%s | tempo_total=%.2fs | referencia_municipios=%s",
        total_files_processed,
        total_chunks_processed,
        total_rows_loaded,
        pipeline_elapsed,
        "carregada" if reference_loaded else "nao_carregada",
    )


if __name__ == "__main__":
    run_pipeline()
