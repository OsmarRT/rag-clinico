"""Punto de entrada: genera pacientes sintéticos (JSON) y sus documentos (PDF).

Uso:
    python -m data.generate --n 5
    python -m data.generate --n 30 --seed 42
    python -m data.generate --n 5 --sin-pdf
"""
from __future__ import annotations

import argparse
import json
import shutil
from datetime import date
from pathlib import Path

from .documents import generar_documentos
from .patients import FECHA_REF_DEFAULT, generar_cohorte
from .render import renderizar


def main() -> None:
    ap = argparse.ArgumentParser(description="Genera pacientes clínicos sintéticos.")
    ap.add_argument("--n", type=int, default=5, help="número de pacientes")
    ap.add_argument("--seed", type=int, default=42, help="semilla (reproducibilidad)")
    ap.add_argument("--fecha-ref", type=date.fromisoformat, default=FECHA_REF_DEFAULT,
                    help="fecha 'de hoy' del dataset (AAAA-MM-DD)")
    ap.add_argument("--sin-homonimos", action="store_true", help="no crear la trampa de homónimos")
    ap.add_argument("--sin-pdf", action="store_true", help="solo JSON, sin PDFs")
    ap.add_argument("--out", type=Path, default=Path(__file__).parent / "output",
                    help="carpeta de salida")
    args = ap.parse_args()

    pacientes = generar_cohorte(args.n, args.seed, args.fecha_ref,
                                homonimos=not args.sin_homonimos)

    # --- JSON --------------------------------------------------------------- #
    json_dir = args.out / "json"
    json_dir.mkdir(parents=True, exist_ok=True)
    for viejo in json_dir.glob("P-*.json"):  # evita restos de corridas anteriores
        viejo.unlink()

    indice = []
    for p in pacientes:
        (json_dir / f"{p.id}.json").write_text(p.model_dump_json(indent=2), encoding="utf-8")
        indice.append({
            "id": p.id, "nombre": p.nombre_completo, "rut": p.rut, "perfil": p.perfil,
            "medicamentos": len(p.medicamentos), "examenes": len(p.examenes),
            "eventos": len(p.eventos), "etiquetas_trampa": p.etiquetas_trampa,
        })
    (args.out / "index.json").write_text(
        json.dumps(indice, indent=2, ensure_ascii=False), encoding="utf-8")

    # --- PDFs --------------------------------------------------------------- #
    docs_index = []
    if not args.sin_pdf:
        pdf_dir = args.out / "pdfs"
        if pdf_dir.exists():
            shutil.rmtree(pdf_dir)
        for p in pacientes:
            for d in generar_documentos(p):
                ruta = renderizar(d, p, pdf_dir / p.id / d.archivo)
                docs_index.append({
                    "paciente_id": p.id, "tipo": d.tipo, "fecha": d.fecha.isoformat(),
                    "titulo": d.titulo, "folio": d.folio,
                    "archivo": ruta.relative_to(args.out).as_posix(),
                })
        (args.out / "documentos.json").write_text(
            json.dumps(docs_index, indent=2, ensure_ascii=False), encoding="utf-8")

    # --- Resumen ------------------------------------------------------------ #
    por_paciente = {p.id: sum(d["paciente_id"] == p.id for d in docs_index) for p in pacientes}
    print(f"{len(pacientes)} pacientes en {json_dir}"
          + (f" | {len(docs_index)} PDFs en {args.out / 'pdfs'}" if docs_index else "") + "\n")
    print(f"{'ID':<6}{'Nombre':<42}{'Perfil':<15}{'Med':>4}{'Exa':>5}{'Eve':>5}{'PDF':>5}  Trampas")
    for r in indice:
        print(f"{r['id']:<6}{r['nombre']:<42}{r['perfil']:<15}{r['medicamentos']:>4}"
              f"{r['examenes']:>5}{r['eventos']:>5}{por_paciente[r['id']]:>5}  "
              f"{', '.join(r['etiquetas_trampa'])}")


if __name__ == "__main__":
    main()