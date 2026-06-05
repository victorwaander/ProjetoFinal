"""Configuration module for the dengue ETL pipeline."""

from __future__ import annotations

import logging
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
REFERENCE_DIR = DATA_DIR / "reference"

DATABASE_NAME = "dengue.db"
DB_PATH = ROOT_DIR / DATABASE_NAME

CONSOLIDATED_FILENAME = "dengue_tratado.csv"
CONSOLIDATED_PATH = PROCESSED_DIR / CONSOLIDATED_FILENAME

TABLE_NAME = "casos_dengue"
REFERENCE_TABLE_NAME = "municipios_ibge"
REFERENCE_MUNICIPIOS_FILENAME = "municipios_ibge.csv"
REFERENCE_MUNICIPIOS_PATH = REFERENCE_DIR / REFERENCE_MUNICIPIOS_FILENAME

REFERENCE_REQUIRED_COLUMNS = [
    "codigo_municipio",
    "nome_municipio",
    "uf_codigo",
    "uf_sigla",
]
REFERENCE_OPTIONAL_COLUMNS = ["regiao"]

CSV_SEPARATOR_CANDIDATES = [",", ";", "\t", "|"]
CSV_ENCODING_CANDIDATES = ["utf-8", "latin-1", "cp1252"]

# Pipeline performance and memory behavior.
CHUNK_SIZE = 50_000
SQLITE_WRITE_CHUNK_SIZE = 10_000
# SQLite default often is 999 bind variables per SQL statement.
SQLITE_MAX_VARIABLES = 999
# None is generally safer for SQLite large loads; use "multi" only if needed.
SQLITE_TO_SQL_METHOD = None
GC_COLLECT_EVERY_N_CHUNKS = 10

# Development helpers for faster local tests.
DEV_MODE = False
MAX_CHUNKS_PER_FILE: int | None = None

# Output controls.
GENERATE_PROCESSED_CSV = False
OVERWRITE_DATABASE = True
OVERWRITE_PROCESSED_CSV = True
CLEAR_OLD_OUTPUTS_ON_START = True

# API runtime settings (Fase 2).
API_HOST = "127.0.0.1"
API_PORT = 5055
API_DEBUG = False

PRIORITY_COLUMNS = [
    "DT_NOTIFIC",
    "SEM_NOT",
    "NU_ANO",
    "DT_SIN_PRI",
    "SG_UF_NOT",
    "ID_MUNICIP",
    "UF",
    "MUNICIPIO",
    "ANO_NASC",
    "NU_IDADE_N",
    "CS_SEXO",
    "CS_GESTANT",
    "CS_RACA",
    "FEBRE",
    "MIALGIA",
    "CEFALEIA",
    "EXANTEMA",
    "VOMITO",
    "NAUSEA",
    "DOR_RETRO",
    "HOSPITALIZ",
    "CLASSI_FIN",
    "CRITERIO",
    "EVOLUCAO",
    "DT_OBITO",
    "DT_ENCERRA",
]

DATE_COLUMNS = ["DT_NOTIFIC", "DT_SIN_PRI", "DT_OBITO", "DT_ENCERRA"]

DERIVED_COLUMNS = [
    "uf_codigo_notificacao",
    "municipio_codigo_notificacao",
    "ano_notificacao",
    "mes_notificacao",
    "idade_anos_aprox",
    "obito",
    "hospitalizado",
    "fonte_arquivo",
]

FINAL_COLUMNS = PRIORITY_COLUMNS + DERIVED_COLUMNS

TEXT_COLUMNS = [
    "SG_UF_NOT",
    "ID_MUNICIP",
    "UF",
    "MUNICIPIO",
    "CS_SEXO",
    "CS_GESTANT",
    "CS_RACA",
    "FEBRE",
    "MIALGIA",
    "CEFALEIA",
    "EXANTEMA",
    "VOMITO",
    "NAUSEA",
    "DOR_RETRO",
    "HOSPITALIZ",
    "CLASSI_FIN",
    "CRITERIO",
    "EVOLUCAO",
]

INTEGER_COLUMNS = ["SEM_NOT", "NU_ANO", "ANO_NASC"]


def setup_logging() -> None:
    """Configure application logging for local ETL execution."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )


def ensure_directories() -> None:
    """Create expected project directories if they do not exist."""
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    REFERENCE_DIR.mkdir(parents=True, exist_ok=True)
