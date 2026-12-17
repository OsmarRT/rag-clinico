from __future__ import annotations
import json
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any
from pypdf import PdfReader

@dataclass 
class DocumentoCargado:
    paciente_id: str
    tipo: str
    fecha: str
    titulo: str
    folio: int
    archivo: str
    texto: str
    num_paginas: int

    def metadata(self) -> dict[str, Any]:
        return{
            "paciente_id": self.paciente_id,
            "tipo": self.tipo,
            "fecha": self.fecha,
            "titulo": self.titulo,
            "folio": self.folio,
            "archivo": self.archivo,
            "num_paginas": self.num_paginas
        }


def extraer_texto_pdf(ruta_pdf: Path) -> tuple[str, int]:
    reader = PdfReader(str(ruta_pdf))
    paginas_texto: list[str] = []

    for pagina in reader.pages:
        contenido = pagina.extract_text() or ""
        if contenido.strip():
            paginas_texto.append(contenido.strip())

    return "\n\n".join(paginas_texto), len(reader.pages)


def cargar_documentos(
    output_dir: Path = Path("data/output"),
    index_name: str = "documentos.json",
) -> list[DocumentoCargado]:
    index_path = output_dir / index_name
    if not index_path.exists():
        raise FileNotFoundError(
            f"No se encontró {index_path}. Ejecuta primero: python -m data.generate"
        )

    registros: list[dict[str, Any]] = json.loads(
        index_path.read_text(encoding="utf-8")
    )

    documentos: list[DocumentoCargado] = []
    for reg in registros:
        ruta_pdf = output_dir / reg["archivo"]
        if not ruta_pdf.exists():
            print(f"[WARN] PDF no encontrado, se omite: {ruta_pdf}")
            continue

        texto, num_paginas = extraer_texto_pdf(ruta_pdf)
        documentos.append(
            DocumentoCargado(
                paciente_id=reg["paciente_id"],
                tipo=reg["tipo"],
                fecha=reg["fecha"],
                titulo=reg["titulo"],
                folio=reg["folio"],
                archivo=reg["archivo"],
                texto=texto,
                num_paginas=num_paginas,
            )
        )

    return documentos


if __name__ == "__main__":
    # Prueba rápida desde consola:
    # python -m app.ingestion.loader
    docs = cargar_documentos()
    print(f"Documentos cargados: {len(docs)}\n")
    if docs:
        muestra = docs[0]
        print("Metadata:", json.dumps(muestra.metadata(), indent=2, ensure_ascii=False))
        print("\n--- Inicio del texto extraído ---")
        print(muestra.texto[:600])