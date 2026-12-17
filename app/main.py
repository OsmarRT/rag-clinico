from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from dotenv import load_dotenv

from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, Field

from app.config import cargar_config
from app.db import buscar_en_pgvector, upsert_chunks
from app.ingestion.chunker import chunkear_documentos
from app.ingestion.embedder import EmbedderLocal, indexar_en_memoria
from app.ingestion.loader import cargar_documentos
from app.rag.generator import generar_respuesta_mock
from app.rag.retriever import ResultadoRecuperacion

load_dotenv(Path(__file__).resolve().parent.parent / ".env", override=True)

app = FastAPI(
    title="RAG Clínico Sintético — API",
    description="API de ingesta y recuperación vectorial (Supabase pgvector) sobre PDFs clínicos sintéticos.",
    version="0.1.0",
)
embedder: EmbedderLocal | None = None

def get_embedder() -> EmbedderLocal:
    global embedder
    if embedder is None:
        cfg = cargar_config()
        embedder = EmbedderLocal()
    return embedder


class QueryRequest(BaseModel):
    pregunta: str = Field(..., min_length=2, description="Consulta o pregunta sobre los documentos")
    top_k: int = Field(default=3, ge=1, le=10, description="Cantidad de fragmentos a recuperar")
    paciente_id: str | None = Field(default=None, description="Filtro opcional por ID de paciente, ej. P-001")
    tipo_doc: str | None = Field(default=None, description="Filtro opcional por tipo, ej. laboratorio o evolucion")

class QueryResponse(BaseModel):
    consulta: str
    respuesta: str
    modo: str
    fuentes: list[dict[str, Any]]

@app.get("/health")
def health()-> dict[str, Any]:
    embedder = get_embedder()
    return {
        "status": "ok",
    }

@app.post("/query", response_model=QueryResponse)
def query_rag(payload: QueryRequest) -> dict[str, Any]:
    try:
        emb=get_embedder()
        q_vec = emb.embed_consulta(payload.pregunta)
        hits = buscar_en_pgvector(
            q_vec,
            top_k=payload.top_k,
            paciente_id=payload.paciente_id,
            tipo_doc=payload.tipo_doc,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Error consultando pgvector: {exc}") from exc
    resultados = [
        ResultadoRecuperacion(
            chunk_id=h["chunk_id"],
            score=float(h["similitud"]),
            texto=h["contenido"],
            metadata={
                "paciente_id": h["paciente_id"],
                "tipo_doc": h["tipo_doc"],
                "fecha_doc": str(h["fecha_doc"]),
                "folio": h["folio"],
                "archivo": h["archivo"],
            },
        )
        for h in hits
    ]
    salida = generar_respuesta_mock(payload.pregunta, resultados)
    return QueryResponse(
        consulta=salida.consulta,
        respuesta=salida.respuesta,
        modo=salida.modo,
        fuentes=salida.fuentes,
    )
