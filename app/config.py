from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

# Carga .env desde la raíz del proyecto si existe
load_dotenv(Path(__file__).resolve().parent.parent / ".env")


@dataclass(frozen=True)
class Config:
    database_url: str
    embedding_model: str


def cargar_config() -> Config:
    db_url = os.getenv("DATABASE_URL", "").strip()
    if not db_url:
        raise ValueError(
            "Falta DATABASE_URL en el entorno o en el archivo .env."
        )
    modelo = os.getenv("EMBEDDING_MODEL", "paraphrase-multilingual-MiniLM-L12-v2").strip()
    return Config(database_url=db_url, embedding_model=modelo)