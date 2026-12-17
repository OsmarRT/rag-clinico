from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

from .loader import DocumentoCargado, cargar_documentos


@dataclass
class Chunk:
    
    chunk_id: str
    texto: str
    metadata: dict[str, Any]


_PATRONES_RUIDO = [
    r"^Centro Médico Los Aromos \(ficticio\)\s+Av\. Ficticia 1234, Santiago\s*$",
    r"^DOCUMENTO SINTÉTICO generado con fines de demostración\..*$",
]


def limpiar_texto_clinico(texto: str) -> str:
    lineas_limpias: list[str] = []
    for linea in texto.splitlines():
        limpia = re.sub(r"[ \t]+", " ", linea).strip()
        if not limpia:
            continue
        if any(re.match(pat, limpia) for pat in _PATRONES_RUIDO):
            continue
        lineas_limpias.append(limpia)

    normalizado = "\n".join(lineas_limpias)
    normalizado = re.sub(r"\n{3,}", "\n\n", normalizado)
    return normalizado.strip()


def dividir_texto(
    texto: str,
    chunk_size: int = 600,
    overlap: int = 100,
) -> list[str]:
    """
    Divide un texto en fragmentos de hasta `chunk_size` caracteres con `overlap`
    de solapamiento, intentando cortar en saltos de línea o espacios cuando es posible.
    """
    if overlap >= chunk_size:
        raise ValueError("`overlap` debe ser menor que `chunk_size`.")

    texto = texto.strip()
    if not texto:
        return []

    if len(texto) <= chunk_size:
        return [texto]

    chunks: list[str] = []
    inicio = 0
    largo = len(texto)

    while inicio < largo:
        fin = min(inicio + chunk_size, largo)

        if fin < largo:
            # Preferimos cortar en salto de línea o espacio cercano para no partir palabras
            corte_nl = texto.rfind("\n", inicio + chunk_size // 2, fin)
            corte_sp = texto.rfind(" ", inicio + chunk_size // 2, fin)
            corte = max(corte_nl, corte_sp)
            if corte > inicio:
                fin = corte

        trozo = texto[inicio:fin].strip()
        if trozo:
            chunks.append(trozo)

        if fin >= largo:
            break

        inicio = max(0, fin - overlap)

    return chunks


def chunkear_documentos(
    documentos: list[DocumentoCargado],
    chunk_size: int = 600,
    overlap: int = 100,
) -> list[Chunk]:
    """Convierte una lista de DocumentoCargado en Chunks con metadata enriquecida."""
    chunks_resultantes: list[Chunk] = []

    for doc in documentos:
        texto_limpio = limpiar_texto_clinico(doc.texto)
        partes = dividir_texto(texto_limpio, chunk_size=chunk_size, overlap=overlap)
        total = len(partes)

        for idx, parte in enumerate(partes):
            meta = {
                **doc.metadata(),
                "chunk_index": idx,
                "total_chunks": total,
            }
            chunk_id = f"{doc.folio}_c{idx:02d}"
            chunks_resultantes.append(
                Chunk(
                    chunk_id=chunk_id,
                    texto=parte,
                    metadata=meta,
                )
            )

    return chunks_resultantes


if __name__ == "__main__":
    # Prueba rápida desde consola:
    # python -m app.ingestion.chunker
    docs = cargar_documentos()
    chunks = chunkear_documentos(docs, chunk_size=600, overlap=100)
    print(f"Documentos: {len(docs)} -> Chunks generados: {len(chunks)}\n")

    if chunks:
        c = chunks[0]
        print("ID:", c.chunk_id)
        print("Metadata:", json.dumps(c.metadata, indent=2, ensure_ascii=False))
        print("\n--- Texto del primer chunk ---")
        print(c.texto)