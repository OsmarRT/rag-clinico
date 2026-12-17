from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
from sentence_transformers import SentenceTransformer

from .chunker import Chunk, chunkear_documentos
from .loader import cargar_documentos

MODELO_EMBEDDING_DEFAULT = "paraphrase-multilingual-MiniLM-L12-v2"


@dataclass
class ChunkIndexado:
    """Chunk acompañado de su vector de embedding."""
    chunk_id: str
    texto: str
    metadata: dict[str, Any]
    embedding: np.ndarray


class EmbedderLocal:
    """Wrapper simple sobre SentenceTransformer con normalización para coseno."""

    def __init__(self, model_name: str = MODELO_EMBEDDING_DEFAULT) -> None:
        self.model_name = model_name
        self.model = SentenceTransformer(model_name)
        dim = self.model.get_embedding_dimension()
        if dim is None:
            raise ValueError("No se pudo determinar la dimensión del modelo de embeddings.")
        self.dimension: int = dim

    def embed_textos(self, textos: list[str], batch_size: int = 32) -> np.ndarray:
        """Devuelve matriz (N, dim) normalizada L2 para usar producto punto = coseno."""
        if not textos:
            return np.zeros((0, self.dimension), dtype=np.float32)

        vectores = self.model.encode(
            textos,
            batch_size=batch_size,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return np.asarray(vectores, dtype=np.float32)

    def embed_consulta(self, consulta: str) -> np.ndarray:
        """Genera el vector normalizado para una pregunta o consulta."""
        vec = self.embed_textos([consulta], batch_size=1)
        return vec[0]


def indexar_en_memoria(
    chunks: list[Chunk],
    embedder: EmbedderLocal,
) -> list[ChunkIndexado]:
    """Calcula los embeddings de una lista de Chunks y los deja listos en memoria."""
    textos = [c.texto for c in chunks]
    vectores = embedder.embed_textos(textos)

    indexados: list[ChunkIndexado] = []
    for chunk, vec in zip(chunks, vectores):
        indexados.append(
            ChunkIndexado(
                chunk_id=chunk.chunk_id,
                texto=chunk.texto,
                metadata=chunk.metadata,
                embedding=vec,
            )
        )
    return indexados


def buscar_similares(
    consulta: str,
    indexados: list[ChunkIndexado],
    embedder: EmbedderLocal,
    top_k: int = 4,
    paciente_id: str | None = None,
    tipo_doc: str | None = None,
) -> list[tuple[float, ChunkIndexado]]:
    """
    Busca los `top_k` chunks más similares por coseno, con filtros opcionales
    por `paciente_id` y/o `tipo_doc`.
    """
    candidatos = indexados
    if paciente_id:
        candidatos = [c for c in candidatos if c.metadata.get("paciente_id") == paciente_id]
    if tipo_doc:
        candidatos = [c for c in candidatos if c.metadata.get("tipo") == tipo_doc]

    if not candidatos:
        return []

    q_vec = embedder.embed_consulta(consulta)
    matriz = np.vstack([c.embedding for c in candidatos])  # (M, dim)
    scores = matriz @ q_vec  # similitud coseno al estar normalizados

    k = min(top_k, len(candidatos))
    top_indices = np.argsort(-scores)[:k]

    return [(float(scores[idx]), candidatos[idx]) for idx in top_indices]


if __name__ == "__main__":
    # Prueba rápida desde consola:
    # python -m app.ingestion.embedder
    docs = cargar_documentos()
    chunks = chunkear_documentos(docs, chunk_size=600, overlap=100)

    embedder = EmbedderLocal()
    print(f"Modelo: {embedder.model_name} | Dimensión: {embedder.dimension}")

    indexados = indexar_en_memoria(chunks, embedder)
    print(f"Chunks indexados en memoria: {len(indexados)}\n")

    preguntas_prueba = [
        ("exámenes de laboratorio glicemia colesterol", None, "laboratorio"),
        ("tratamiento vigente dosis medicamentos control", None, None),
        ("Ingrid González Vásquez", None, None),
    ]

    for pregunta, pid, tdoc in preguntas_prueba:
        print(f"=== Consulta: '{pregunta}' (paciente={pid}, tipo={tdoc}) ===")
        resultados = buscar_similares(
            pregunta, indexados, embedder, top_k=2, paciente_id=pid, tipo_doc=tdoc
        )
        for score, item in resultados:
            print(
                f"  [{score:.3f}] {item.chunk_id} | paciente={item.metadata['paciente_id']} "
                f"| tipo={item.metadata['tipo']} | fecha={item.metadata['fecha']}"
            )
            print(f"         {item.texto[:140].replace(chr(10), ' ')}...")
        print()