from __future__ import annotations

import json
from typing import Any

import numpy as np
import psycopg
from psycopg.rows import dict_row

from app.config import cargar_config
from app.ingestion.embedder import ChunkIndexado


def _vec_a_sql(vec: np.ndarray | list[float]) -> str:
    arr = np.asarray(vec, dtype=np.float32).tolist()
    return "[" + ",".join(f"{x:.6f}" for x in arr) + "]"


def obtener_conexion(database_url: str | None = None) -> psycopg.Connection:
    url = database_url or cargar_config().database_url
    return psycopg.connect(url, row_factory=dict_row)


def upsert_chunks(
    chunks: list[ChunkIndexado],
    database_url: str | None = None,
) -> int:
    """Inserta o actualiza chunks indexados en public.chunks_clinicos."""
    if not chunks:
        return 0

    sql = """
        INSERT INTO public.chunks_clinicos (
            chunk_id,
            contenido,
            embedding,
            paciente_id,
            tipo_doc,
            fecha_doc,
            folio,
            archivo,
            metadata
        )
        VALUES (%s, %s, %s::vector, %s, %s, %s, %s, %s, %s::jsonb)
        ON CONFLICT (chunk_id) DO UPDATE SET
            contenido = EXCLUDED.contenido,
            embedding = EXCLUDED.embedding,
            paciente_id = EXCLUDED.paciente_id,
            tipo_doc = EXCLUDED.tipo_doc,
            fecha_doc = EXCLUDED.fecha_doc,
            folio = EXCLUDED.folio,
            archivo = EXCLUDED.archivo,
            metadata = EXCLUDED.metadata;
    """

    filas = [
        (
            c.chunk_id,
            c.texto,
            _vec_a_sql(c.embedding),
            c.metadata["paciente_id"],
            c.metadata["tipo"],
            c.metadata["fecha"],
            c.metadata["folio"],
            c.metadata["archivo"],
            json.dumps(c.metadata, ensure_ascii=False),
        )
        for c in chunks
    ]

    with obtener_conexion(database_url) as conn:
        with conn.cursor() as cur:
            cur.executemany(sql, filas)
        conn.commit()

    return len(filas)


def buscar_en_pgvector(
    query_embedding: np.ndarray | list[float],
    top_k: int = 4,
    paciente_id: str | None = None,
    tipo_doc: str | None = None,
    database_url: str | None = None,
) -> list[dict[str, Any]]:
    """Busca los chunks más similares en Supabase pgvector con filtros opcionales."""
    vec_str = _vec_a_sql(query_embedding)

    sql = """
        SELECT
            chunk_id,
            contenido,
            paciente_id,
            tipo_doc,
            fecha_doc,
            folio,
            archivo,
            metadata,
            1 - (embedding <=> %s::vector) AS similitud
        FROM public.chunks_clinicos
        WHERE (%s::text IS NULL OR paciente_id = %s::text)
          AND (%s::text IS NULL OR tipo_doc = %s::text)
        ORDER BY embedding <=> %s::vector
        LIMIT %s;
    """

    params = (
        vec_str,
        paciente_id,
        paciente_id,
        tipo_doc,
        tipo_doc,
        vec_str,
        top_k,
    )

    with obtener_conexion(database_url) as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            return list(cur.fetchall())


if __name__ == "__main__":
    # Prueba de subida y consulta en Supabase:
    # python -m app.db
    from app.ingestion.chunker import chunkear_documentos
    from app.ingestion.embedder import EmbedderLocal, indexar_en_memoria
    from app.ingestion.loader import cargar_documentos

    docs = cargar_documentos()
    chunks = chunkear_documentos(docs, chunk_size=600, overlap=100)
    embedder = EmbedderLocal()
    indexados = indexar_en_memoria(chunks, embedder)

    subidos = upsert_chunks(indexados)
    print(f"Chunks subidos/actualizados en Supabase: {subidos}")

    q_vec = embedder.embed_consulta("tratamiento vigente dosis medicamentos control")
    hits = buscar_en_pgvector(q_vec, top_k=2)
    print("\nResultados desde pgvector:")
    for h in hits:
        print(f"  [{h['similitud']:.3f}] {h['chunk_id']} | {h['paciente_id']} | {h['tipo_doc']}")