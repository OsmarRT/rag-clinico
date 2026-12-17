from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, Field

from app.config import cargar_config
from app.db import buscar_en_pgvector, upsert_chunks
from app.ingestion.chunker import chunkear_documentos
from app.ingestion.embedder import EmbedderLocal, indexar_en_memoria
from app.ingestion.loader import cargar_documentos
from app.rag.generator import generar_respuesta_mock
from app.rag.retriever import ResultadoRecuperacion


class QueryRequest(BaseModel):
    pregunta: str = Field(..., min_length=2, description="Consulta o pregunta sobre los documentos")
    top_k: int = Field(default=3, ge=1, le=10, description="Cantidad de fragmentos a recuperar")
    paciente_id: str | None = Field(default=None, description="Filtro opcional por ID de paciente, ej. P-001")
    tipo_doc: str | None = Field(default=None, description="Filtro opcional por tipo, ej. laboratorio o evolucion")
    incluir_prompt: bool = Field(default=False, description="Si es True, devuelve el prompt armado")


class IngestRequest(BaseModel):
    output_dir: str = Field(default="data/output", description="Carpeta donde están documentos.json y pdfs/")
    chunk_size: int = Field(default=600, ge=200, le=2000)
    overlap: int = Field(default=100, ge=0, le=500)


@asynccontextmanager
async def lifespan(app: FastAPI):
    cfg = cargar_config()
    embedder = EmbedderLocal(model_name=cfg.embedding_model)
    app.state.embedder = embedder
    app.state.config = cfg
    yield


app = FastAPI(
    title="RAG Clínico Sintético — API",
    description="API de ingesta y recuperación vectorial (Supabase pgvector) sobre PDFs clínicos sintéticos.",
    version="0.1.0",
    lifespan=lifespan,
)


@app.get("/health")
def health(request: Request) -> dict[str, Any]:
    embedder: EmbedderLocal = request.app.state.embedder
    return {
        "status": "ok",
        "embedding_model": embedder.model_name,
        "embedding_dimension": embedder.dimension,
        "datos_sinteticos": True,
    }


@app.post("/ingest")
def ingest(payload: IngestRequest, request: Request) -> dict[str, Any]:
    embedder: EmbedderLocal = request.app.state.embedder
    output_path = Path(payload.output_dir)

    try:
        docs = cargar_documentos(output_dir=output_path)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    chunks = chunkear_documentos(
        docs,
        chunk_size=payload.chunk_size,
        overlap=payload.overlap,
    )
    indexados = indexar_en_memoria(chunks, embedder)
    subidos = upsert_chunks(indexados)

    return {
        "status": "ok",
        "documentos_procesados": len(docs),
        "chunks_generados": len(chunks),
        "chunks_upserted_supabase": subidos,
    }


@app.post("/query")
def query(payload: QueryRequest, request: Request) -> dict[str, Any]:
    embedder: EmbedderLocal = request.app.state.embedder
    q_vec = embedder.embed_consulta(payload.pregunta)

    try:
        hits = buscar_en_pgvector(
            query_embedding=q_vec,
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

    respuesta_json: dict[str, Any] = {
        "consulta": salida.consulta,
        "modo": salida.modo,
        "respuesta": salida.respuesta,
        "fuentes": salida.fuentes,
    }
    if payload.incluir_prompt:
        respuesta_json["prompt_usado"] = salida.prompt_usado

    return respuesta_json