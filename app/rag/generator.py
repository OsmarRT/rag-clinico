from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.rag.retriever import ResultadoRecuperacion

import os
import requests



SYSTEM_PROMPT_CLINICO = """Eres un asistente técnico de apoyo a la revisión de documentación clínica sintética.
Reglas estrictas:
1. Responde ÚNICAMENTE con base en los fragmentos de contexto proporcionados.
2. NO inventes diagnósticos, dosis, fechas ni resultados que no aparezcan en el contexto.
3. Si la información no está en el contexto o es ambigua (por ejemplo, posibles homónimos o falta de filtro por paciente), indícalo explícitamente.
4. Si detectas distintos valores o dosis en distintas fechas, prioriza o señala el más reciente indicando la fecha del documento.
5. Cita siempre tus fuentes al final de cada dato relevante usando el formato: [Folio: <folio> | Fecha: <fecha>].
6. Recuerda brevemente que los datos son sintéticos y no constituyen indicación médica real.
"""
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
MODELO_OPENROUTER_DEFAULT = "openrouter/free"

model = os.getenv("OPENROUTER_MODEL", MODELO_OPENROUTER_DEFAULT).strip() or MODELO_OPENROUTER_DEFAULT


@dataclass
class RespuestaRAG:
    consulta: str
    respuesta: str
    fuentes: list[dict[str, Any]]
    prompt_usado: str
    modo: str


def formatear_contexto(resultados: list[ResultadoRecuperacion]) -> str:
    """Convierte los chunks recuperados en un bloque de texto claro con metadata."""
    if not resultados:
        return "No se encontraron fragmentos relevantes para esta consulta."

    bloques: list[str] = []
    for i, r in enumerate(resultados, start=1):
        meta = r.metadata
        encabezado = (
            f"[Fragmento {i}] "
            f"Paciente: {meta.get('paciente_id')} | "
            f"Tipo: {meta.get('tipo') or meta.get('tipo_doc')} | "
            f"Fecha: {meta.get('fecha') or meta.get('fecha_doc')} | "
            f"Folio: {meta.get('folio')} | "
            f"Similitud: {r.score:.3f}"
        )
        bloques.append(f"{encabezado}\n{r.texto}")

    return "\n\n---\n\n".join(bloques)


def construir_prompt(consulta: str, resultados: list[ResultadoRecuperacion]) -> str:
    contexto = formatear_contexto(resultados)
    return (
        f"{SYSTEM_PROMPT_CLINICO}\n\n"
        f"CONTEXTO RECUPERADO:\n{contexto}\n\n"
        f"PREGUNTA:\n{consulta}\n\n"
        f"RESPUESTA:"
    )


def extraer_fuentes(resultados: list[ResultadoRecuperacion]) -> list[dict[str, Any]]:
    fuentes: list[dict[str, Any]] = []
    for r in resultados:
        m = r.metadata
        fuentes.append(
            {
                "chunk_id": r.chunk_id,
                "paciente_id": m.get("paciente_id"),
                "tipo_doc": m.get("tipo") or m.get("tipo_doc"),
                "fecha": str(m.get("fecha") or m.get("fecha_doc")),
                "folio": m.get("folio"),
                "archivo": m.get("archivo"),
                "score": round(r.score, 4),
            }
        )
    return fuentes


def generar_respuesta_mock(
    consulta: str,
    resultados: list[ResultadoRecuperacion],
) -> RespuestaRAG:
    """
    Genera una respuesta determinista sin llamar a un LLM externo.
    Útil para probar el flujo completo (Retriever -> Generator -> API) sin API key.
    """
    prompt = construir_prompt(consulta, resultados)
    fuentes = extraer_fuentes(resultados)

    if not resultados:
        texto = (
            "No encontré evidencia en los documentos recuperados para responder "
            "esta consulta. Intenta filtrar por paciente_id o reformular la pregunta."
        )
    else:
        lineas = [
            f"Se recuperaron {len(resultados)} fragmentos relevantes (modo local sin LLM):"
        ]
        for f in fuentes:
            lineas.append(
                f"- [Folio: {f['folio']} | Fecha: {f['fecha']}] "
                f"Paciente {f['paciente_id']} ({f['tipo_doc']}, score={f['score']:.3f})"
            )
        lineas.append(
            "\n*Nota: Estos datos son sintéticos. Configura un proveedor LLM en "
            "generator.py para redactar la respuesta final en lenguaje natural.*"
        )
        texto = "\n".join(lineas)

    return RespuestaRAG(
        consulta=consulta,
        respuesta=texto,
        fuentes=fuentes,
        prompt_usado=prompt,
        modo="mock_sin_llm",
    )

def generar_respuesta_openrouter(
    consulta: str,
    resultados: list[ResultadoRecuperacion],
    api_key: str,
    model: str = MODELO_OPENROUTER_DEFAULT,
    timeout: int = 30,
) -> RespuestaRAG:
    """Llama a OpenRouter para redactar la respuesta basada en el contexto."""
    prompt = construir_prompt(consulta, resultados)
    fuentes = extraer_fuentes(resultados)
    contexto = formatear_contexto(resultados)

    payload = {
        "model": model,
        "temperature": 0.2,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT_CLINICO},
            {
                "role": "user",
                "content": f"CONTEXTO RECUPERADO:\n{contexto}\n\nPREGUNTA:\n{consulta}",
            },
        ],
    }

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    resp = requests.post(OPENROUTER_URL, json=payload, headers=headers, timeout=timeout)
    resp.raise_for_status()
    data = resp.json()

    contenido = (
        data.get("choices", [{}])[0]
        .get("message", {})
        .get("content", "")
        .strip()
    )
    if not contenido:
        raise ValueError("OpenRouter devolvió una respuesta vacía.")

    return RespuestaRAG(
        consulta=consulta,
        respuesta=contenido,
        fuentes=fuentes,
        prompt_usado=prompt,
        modo=f"openrouter:{model}",
    )


def generar_respuesta(
    consulta: str,
    resultados: list[ResultadoRecuperacion],
) -> RespuestaRAG:
    """Usa OpenRouter si hay API key configurada; si no, usa el modo mock."""
    api_key = os.getenv("OPENROUTER_API_KEY", "").strip()
    model = os.getenv("OPENROUTER_MODEL", MODELO_OPENROUTER_DEFAULT).strip() or MODELO_OPENROUTER_DEFAULT

    if not api_key:
        return generar_respuesta_mock(consulta, resultados)

    try:
        return generar_respuesta_openrouter(
            consulta=consulta,
            resultados=resultados,
            api_key=api_key,
            model=model,
        )
    except Exception as exc:
        mock = generar_respuesta_mock(consulta, resultados)
        mock.respuesta = f"[Aviso: fallback a mock por error en OpenRouter: {exc}]\n\n{mock.respuesta}"
        return mock


if __name__ == "__main__":
    # Prueba rápida usando Supabase (pgvector)
    from app.db import buscar_en_pgvector
    from app.ingestion.embedder import EmbedderLocal

    embedder = EmbedderLocal()
    consulta = "¿Cuál es el ajuste o dosis de Atorvastatina? y en qué fecha ocurrió?"
    q_vec = embedder.embed_consulta(consulta)

    hits = buscar_en_pgvector(q_vec, top_k=3, paciente_id="P-002", tipo_doc="evolucion")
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

    salida = generar_respuesta(consulta, resultados)
    print(f"=== MODO: {salida.modo} ===")
    print(salida.respuesta)