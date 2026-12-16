"""Dibuja un `Documento` como PDF usando reportlab (solo requiere pip)."""
from __future__ import annotations

from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors  # type: ignore[reportMissingModuleSource]
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .documents import Documento, Lista, Parrafo, Subtitulo, Tabla, edad_en, fecha_cl
from .schemas import Paciente

CLINICA = "Centro Médico Los Aromos (ficticio)"
AZUL = colors.HexColor("#1F3A5F")
GRIS = colors.HexColor("#B0B7C3")
ANCHO_UTIL = LETTER[0] - 4 * cm


def _estilos() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    celda = ParagraphStyle("celda", parent=base["BodyText"], fontSize=9, leading=11)
    return {
        "titulo": ParagraphStyle("titulo", parent=base["Heading1"], fontSize=16,
                                textColor=AZUL, spaceAfter=8),
        "sub": ParagraphStyle("sub", parent=base["Heading3"], fontSize=11,
                            textColor=AZUL, spaceBefore=10, spaceAfter=4),
        "txt": ParagraphStyle("txt", parent=base["BodyText"], fontSize=10, leading=14),
        "item": ParagraphStyle("item", parent=base["BodyText"], fontSize=10, leading=14,
                            leftIndent=14, bulletIndent=2),
        "celda": celda,
        "celda_b": ParagraphStyle("celda_b", parent=celda, fontName="Helvetica-Bold"),
        "celda_h": ParagraphStyle("celda_h", parent=celda, fontName="Helvetica-Bold",
                                textColor=colors.white),
    }


def _p(texto: str, estilo: ParagraphStyle) -> Paragraph:
    return Paragraph(escape(texto), estilo)


def _tabla(t: Tabla, est: dict[str, ParagraphStyle]) -> Table:
    total = sum(t.pesos)
    anchos = [ANCHO_UTIL * w / total for w in t.pesos]
    datos = [[_p(h, est["celda_h"]) for h in t.encabezados]]
    for fila in t.filas:
        datos.append([_p(c, est["celda"]) for c in fila])
    tabla = Table(datos, colWidths=anchos, repeatRows=1)
    estilo = [
        ("BACKGROUND", (0, 0), (-1, 0), AZUL),
        ("GRID", (0, 0), (-1, -1), 0.4, GRIS),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F4F6FA")]),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]
    for i in t.resaltar:  # filas fuera de rango
        estilo.append(("BACKGROUND", (0, i + 1), (-1, i + 1), colors.HexColor("#FDE8E8")))
    tabla.setStyle(TableStyle(estilo))
    return tabla


def _ficha_paciente(doc: Documento, p: Paciente, est: dict[str, ParagraphStyle]) -> Table:
    etiqueta, valor = est["celda_b"], est["celda"]
    sexo = "Femenino" if p.sexo == "F" else "Masculino"
    filas = [
        ("Paciente:", p.nombre_completo, "RUT:", p.rut),
        ("Edad / Sexo:", f"{edad_en(p, doc.fecha)} años / {sexo}", "Previsión:", p.prevision),
        ("Teléfono:", p.telefono, "Dirección:", f"{p.direccion}, {p.comuna}"),
        ("Fecha:", fecha_cl(doc.fecha), "Folio:", doc.folio),
    ]
    datos = [[_p(a, etiqueta), _p(b, valor), _p(c, etiqueta), _p(d, valor)]
             for a, b, c, d in filas]
    tabla = Table(datos, colWidths=[ANCHO_UTIL * w for w in (0.15, 0.35, 0.15, 0.35)])
    tabla.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 0.6, GRIS),
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F4F6FA")),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    return tabla


def _decorar(canvas, doc) -> None:
    """Encabezado y pie de página (se repiten en todas las páginas)."""
    ancho, alto = LETTER
    canvas.saveState()
    canvas.setFillColor(AZUL)
    canvas.rect(0, alto - 1.6 * cm, ancho, 1.6 * cm, stroke=0, fill=1)
    canvas.setFillColor(colors.white)
    canvas.setFont("Helvetica-Bold", 13)
    canvas.drawString(2 * cm, alto - 1.05 * cm, CLINICA)
    canvas.setFont("Helvetica", 8)
    canvas.drawRightString(ancho - 2 * cm, alto - 1.05 * cm, "Av. Ficticia 1234, Santiago")

    canvas.setStrokeColor(GRIS)
    canvas.line(2 * cm, 1.5 * cm, ancho - 2 * cm, 1.5 * cm)
    canvas.setFillColor(colors.HexColor("#6B7280"))
    canvas.setFont("Helvetica", 7.5)
    canvas.drawString(2 * cm, 1.05 * cm,
                      "DOCUMENTO SINTÉTICO generado con fines de demostración. "
                      "No corresponde a una persona real ni a una atención médica real.")
    canvas.drawRightString(ancho - 2 * cm, 1.05 * cm, f"Página {doc.page}")
    canvas.restoreState()


def renderizar(documento: Documento, paciente: Paciente, ruta: Path) -> Path:
    est = _estilos()
    ruta.parent.mkdir(parents=True, exist_ok=True)

    story: list = [
        _p(documento.titulo, est["titulo"]),
        _ficha_paciente(documento, paciente, est),
        Spacer(1, 6),
    ]
    for b in documento.bloques:
        if isinstance(b, Subtitulo):
            story.append(_p(b.texto, est["sub"]))
        elif isinstance(b, Parrafo):
            story += [_p(b.texto, est["txt"]), Spacer(1, 4)]
        elif isinstance(b, Lista):
            story += [Paragraph(escape(item), est["item"], bulletText="•") for item in b.items]
        elif isinstance(b, Tabla):
            story += [_tabla(b, est), Spacer(1, 6)]

    pdf = SimpleDocTemplate(
        str(ruta), pagesize=LETTER, leftMargin=2 * cm, rightMargin=2 * cm,
        topMargin=2.6 * cm, bottomMargin=2 * cm,
        title=documento.titulo, author=CLINICA, subject=documento.folio,
    )
    pdf.build(story, onFirstPage=_decorar, onLaterPages=_decorar)
    return ruta
