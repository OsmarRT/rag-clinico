from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.ingestion.embedder import ChunkIndexado, EmbedderLocal, buscar_similares


@dataclass
class ResultadoRecuperacion:
    chunk_id: str
    score: float
    texto: str
    metadata: dict[str, Any]


class RecuperadorLocal:
    """Recuperador sobre índice en memoria con filtros por metadata."""

    def __init__(self, indexados: list[ChunkIndexado], embedder: EmbedderLocal) -> None:
        self.indexados = indexados
        self.embedder = embedder

    def buscar(
        self,
        consulta: str,
        top_k: int = 4,
        paciente_id: str | None = None,
        tipo_doc: str | None = None,
        score_minimo: float | None = None,
    ) -> list[ResultadoRecuperacion]:
        hits = buscar_similares(
            consulta=consulta,
            indexados=self.indexados,
            embedder=self.embedder,
            top_k=top_k,
            paciente_id=paciente_id,
            tipo_doc=tipo_doc,
        )
        resultados: list[ResultadoRecuperacion] = []
        for score, item in hits:
            if score_minimo is not None and score < score_minimo:
                continue
            resultados.append(
                ResultadoRecuperacion(
                    chunk_id=item.chunk_id,
                    score=score,
                    texto=item.texto,
                    metadata=item.metadata,
                )
            )
        return resultados