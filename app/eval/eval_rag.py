from __future__ import annotations

import json
from pathlib import Path

from app.ingestion.chunker import chunkear_documentos
from app.ingestion.embedder import EmbedderLocal, indexar_en_memoria
from app.ingestion.loader import cargar_documentos
from app.rag.retriever import RecuperadorLocal


def construir_casos_prueba(index_path: Path = Path("data/output/index.json")) -> list[dict]:
    """Arma casos de evaluación dinámicos a partir del index.json generado."""
    pacientes = json.loads(index_path.read_text(encoding="utf-8"))
    casos: list[dict] = []

    if not pacientes:
        return casos

    # Caso 1: Búsqueda por laboratorio del primer paciente
    p0 = pacientes[0]
    casos.append(
        {
            "nombre": "Lab con filtro de paciente y tipo",
            "consulta": f"resultados de exámenes de laboratorio {p0['nombre']}",
            "paciente_id": p0["id"],
            "tipo_doc": "laboratorio",
            "esperado_paciente": p0["id"],
            "esperado_tipo": "laboratorio",
        }
    )

    # Caso 2: Búsqueda por nombre SIN filtro (prueba de ruido/homónimos)
    casos.append(
        {
            "nombre": "Nombre sin filtro (detectar confusión)",
            "consulta": p0["nombre"],
            "paciente_id": None,
            "tipo_doc": None,
            "esperado_paciente": p0["id"],
            "esperado_tipo": None,
        }
    )

    # Caso 3: Cambio de medicación si existe algún paciente con esa trampa
    for p in pacientes:
        if any(t.startswith("cambio_medicacion:") for t in p.get("etiquetas_trampa", [])):
            med = next(
                t.split(":", 1)[1]
                for t in p["etiquetas_trampa"]
                if t.startswith("cambio_medicacion:")
            )
            casos.append(
                {
                    "nombre": f"Ajuste de dosis ({med})",
                    "consulta": f"ajuste o cambio de dosis de {med}",
                    "paciente_id": p["id"],
                    "tipo_doc": "evolucion",
                    "esperado_paciente": p["id"],
                    "esperado_tipo": "evolucion",
                }
            )
            break

    return casos


def main() -> None:
    docs = cargar_documentos()
    chunks = chunkear_documentos(docs, chunk_size=600, overlap=100)
    embedder = EmbedderLocal()
    indexados = indexar_en_memoria(chunks, embedder)
    recuperador = RecuperadorLocal(indexados, embedder)

    casos = construir_casos_prueba()
    aciertos = 0

    print(f"Evaluando {len(casos)} casos con top_k=3...\n")
    for caso in casos:
        resultados = recuperador.buscar(
            consulta=caso["consulta"],
            top_k=3,
            paciente_id=caso["paciente_id"],
            tipo_doc=caso["tipo_doc"],
        )

        # Hit@3: ¿aparece al menos un chunk del paciente y tipo esperado en el top 3?
        hit = any(
            r.metadata.get("paciente_id") == caso["esperado_paciente"]
            and (
                caso["esperado_tipo"] is None
                or r.metadata.get("tipo") == caso["esperado_tipo"]
            )
            for r in resultados
        )
        if hit:
            aciertos += 1

        estado = "OK" if hit else "FALLO"
        print(f"[{estado}] {caso['nombre']}")
        for r in resultados:
            print(
                f"   - ({r.score:.3f}) {r.chunk_id} | {r.metadata['paciente_id']} | {r.metadata['tipo']}"
            )
        print()

    tasa = (aciertos / len(casos) * 100) if casos else 0.0
    print(f"Hit@3: {aciertos}/{len(casos)} ({tasa:.1f}%)")


if __name__ == "__main__":
    main()