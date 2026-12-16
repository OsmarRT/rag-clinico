from __future__ import annotations
import random
import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Union

from .schemas import Evento, Examen, Medicamento, Paciente

#==========

#==========

@dataclass
class Subtitulo:
    texto: str

@dataclass
class Parrafo:
    texto: str

@dataclass
class Lista:
    items: list[str]

@dataclass
class Tabla:
    encabezados: list[str]
    filas: list[list[str]]
    pesos: list[float]
    resaltar: list[int] = field(default_factory=list)

Bloque = Union[Subtitulo, Parrafo, Lista, Tabla]

ABREV_TIPO ={"laboratorio": "LAB", "receta": "REC", "evolucion": "EVO", "epicrisis": "EPI"}

@dataclass
class Documento:
    tipo: str
    fecha: date
    titulo: str
    folio: str
    bloques: list[Bloque]

    @property
    def archivo(self) -> str:
        return f"{self.tipo}_{self.fecha.isoformat()}.pdf"

#=======

#=======
MEDICOS = ["Dra. Camila Rojas Pérez", "Dr. Matías Fuentes Lagos",
        "Dra. Valentina Soto Reyes", "Dr. Andrés Contreras Mella"]

ABREVIATURAS = [
    (r"diabetes mellitus tipo 2", "DM2"),
    (r"hipertensión arterial( esencial)?", "HTA"),
    (r"enfermedad renal crónica", "ERC"),
]

NEGACIONES = {
    "dm2": "Niega poliuria, polidipsia y síntomas de hipoglicemia.",
    "hta": "Niega cefalea, mareos y dolor torácico.",
    "asma": "Niega disnea de reposo y despertares nocturnos por tos.",
    "hipotiroidismo": "Niega palpitaciones e intolerancia marcada al frío.",
    "erc": "Niega edema marcado y disminución importante de la diuresis.",
    "embarazo": "Niega sangrado vaginal, pérdida de líquido y contracciones.",
}


def num(v: float) -> str:
    """7.20 -> '7,2'; 130.0 -> '130' (formato chileno, coma decimal)."""
    return f"{v:.2f}".rstrip("0").rstrip(".").replace(".", ",")


def fecha_cl(d: date) -> str:
    return d.strftime("%d/%m/%Y")


def edad_en(p: Paciente, f: date) -> int:
    n = p.fecha_nacimiento
    return f.year - n.year - ((f.month, f.day) < (n.month, n.day))


def rango_ref(ex: Examen) -> str:
    if ex.ref_min == 0:
        return f"hasta {num(ex.ref_max)}"
    return f"{num(ex.ref_min)} – {num(ex.ref_max)}"


def estado(ex: Examen) -> str:
    if ex.valor > ex.ref_max:
        return "Alto"
    if ex.valor < ex.ref_min:
        return "Bajo"
    return "Normal"


def vigentes(p: Paciente, f: date) -> list[Medicamento]:
    return [m for m in p.medicamentos if m.inicio <= f and (m.fin is None or m.fin >= f)]


def abreviar(texto: str, rng: random.Random) -> str:
    """Mezcla términos largos y abreviaturas, como en una ficha real."""
    for patron, corto in ABREVIATURAS:
        if rng.random() < 0.5:
            texto = re.sub(patron, corto, texto, flags=re.IGNORECASE)
    return texto


def texto_alergias(p: Paciente, rng: random.Random) -> str:
    if not p.alergias:
        return rng.choice(["Niega alergias conocidas.",
                        "Sin alergias medicamentosas conocidas.",
                        "No refiere alergias."])
    return f"Alergia a {', '.join(p.alergias)}."


def medico(p: Paciente) -> str:
    return MEDICOS[int(p.id[2:]) % len(MEDICOS)]


def firma(p: Paciente) -> Parrafo:
    return Parrafo(f"{medico(p)} – Médico cirujano (profesional ficticio)")


def _doc(p: Paciente, tipo: str, fecha: date, titulo: str, bloques: list[Bloque]) -> Documento:
    folio = f"{p.id}-{ABREV_TIPO[tipo]}-{fecha:%Y%m%d}"
    return Documento(tipo=tipo, fecha=fecha, titulo=titulo, folio=folio, bloques=bloques)


# --------------------------------------------------------------------------- #
# Constructores de cada tipo de documento
# --------------------------------------------------------------------------- #
def _laboratorio(p: Paciente, f: date, examenes: list[Examen]) -> Documento:
    filas, resaltar = [], []
    for i, ex in enumerate(examenes):
        filas.append([ex.nombre, num(ex.valor), ex.unidad, rango_ref(ex), estado(ex)])
        if ex.alterado:
            resaltar.append(i)
    bloques: list[Bloque] = [
        Subtitulo("Resultados"),
        Tabla(["Examen", "Resultado", "Unidad", "Rango de referencia", "Estado"],
            filas, [4.2, 1.6, 2.2, 2.6, 1.4], resaltar),
        Parrafo("Los resultados marcados como Alto o Bajo se encuentran fuera del "
                "rango de referencia del laboratorio."),
        Parrafo(f"Muestra tomada el {fecha_cl(f)}. Informe validado por tecnólogo "
                "médico (profesional ficticio)."),
    ]
    return _doc(p, "laboratorio", f, "Informe de laboratorio clínico", bloques)


def _receta(p: Paciente, f: date) -> Documento:
    rng = random.Random(f"{p.id}-receta-{f}")
    meds = vigentes(p, f)
    bloques: list[Bloque] = [
        Subtitulo("Indicaciones médicas"),
        Tabla(["Medicamento", "Dosis", "Frecuencia", "Indicación"],
            [[m.nombre, m.dosis, m.frecuencia, m.indicacion] for m in meds],
            [3.0, 2.0, 3.8, 4.4]),
        Parrafo(texto_alergias(p, rng)),
        Parrafo("Receta válida por 30 días desde su emisión. Mantener controles periódicos."),
        firma(p),
    ]
    return _doc(p, "receta", f, "Receta médica", bloques)


def _evolucion(p: Paciente, ev: Evento, siguiente: date | None) -> Documento:
    f = ev.fecha
    rng = random.Random(f"{p.id}-evolucion-{f}")

    motivo = abreviar(ev.descripcion.rstrip("."), rng)
    antecedentes = [abreviar(d, rng) for d in p.diagnosticos] or ["Sin antecedentes mórbidos conocidos."]

    recientes = [ex for ex in p.examenes if f - timedelta(days=30) <= ex.fecha <= f]
    bloques: list[Bloque] = [
        Subtitulo("Motivo de control"), Parrafo(motivo + "."),
        Subtitulo("Antecedentes"), Lista(antecedentes), Parrafo(texto_alergias(p, rng)),
    ]

    if recientes:
        bloques += [
            Subtitulo("Exámenes recientes"),
            Lista([f"{ex.nombre}: {num(ex.valor)} {ex.unidad} ({estado(ex).lower()})"
                for ex in recientes]),
        ]

    meds = vigentes(p, f)
    bloques.append(Subtitulo("Tratamiento vigente"))
    if meds:
        bloques.append(Lista([f"{m.nombre} {m.dosis} {m.frecuencia}" for m in meds]))
    else:
        bloques.append(Parrafo("Sin tratamiento farmacológico permanente."))

    # --- Evolución (narrativa por plantillas con variaciones) ---------------
    frases: list[str] = []
    if p.perfil == "sano":
        frases.append("Paciente asintomático. Examen físico sin hallazgos de relevancia.")
    else:
        frases.append(NEGACIONES[p.perfil])
        frases.append(rng.choice(["Examen físico sin hallazgos de relevancia.",
                                "Al examen físico, paciente estable.",
                                "Examen físico dentro de límites esperados."]))
    if recientes:
        fuera = [ex.nombre for ex in recientes if ex.alterado]
        if fuera:
            frases.append("Parámetros de laboratorio aún fuera de meta: " + ", ".join(fuera) + ".")
        else:
            frases.append("Parámetros de laboratorio dentro de rangos esperados.")
    else:
        frases.append("Sin exámenes nuevos para este control.")
    for e in p.eventos:  # cambios de tratamiento hechos en este control
        if e.tipo == "cambio_tratamiento" and e.fecha == f:
            frases.append(e.descripcion)
    bloques += [Subtitulo("Evolución"), Parrafo(" ".join(frases))]

    # --- Plan ---------------------------------------------------------------
    if siguiente:
        meses = max(1, round((siguiente - f).days / 30))
        plan = rng.choice(["Control en aproximadamente {n} meses.",
                        "Se agenda nuevo control en {n} meses.",
                        "Próximo control en {n} meses."]).format(n=meses)
    else:
        plan = "Continuar controles según agenda."
    bloques += [Subtitulo("Plan"), Parrafo(plan), firma(p)]
    return _doc(p, "evolucion", f, "Nota de evolución – control ambulatorio", bloques)


def _epicrisis(p: Paciente, ev: Evento) -> Documento:
    ingreso, alta = ev.fecha, ev.fecha_fin
    assert alta is not None
    rng = random.Random(f"{p.id}-epicrisis-{ingreso}")
    motivo = ev.descripcion.removeprefix("Hospitalización por ").rstrip(".")
    dias = (alta - ingreso).days
    sexo = "femenino" if p.sexo == "F" else "masculino"
    antecedentes = " y ".join(p.diagnosticos).lower() if p.diagnosticos else "sin antecedentes mórbidos"

    evolucion = rng.choice([
        "Evoluciona favorablemente con el tratamiento indicado, sin complicaciones.",
        "Presenta buena respuesta al manejo, con mejoría clínica progresiva.",
        "Se maneja con tratamiento de soporte, con evolución satisfactoria.",
    ])
    resumen = (f"Paciente de sexo {sexo} de {edad_en(p, ingreso)} años, con antecedentes de "
            f"{antecedentes}. Ingresa el {fecha_cl(ingreso)} por {motivo}. {evolucion} "
            f"Se egresa el {fecha_cl(alta)} en condición estable.")

    meds = vigentes(p, alta)
    bloques: list[Bloque] = [
        Subtitulo("Datos de la hospitalización"),
        Lista([f"Fecha de ingreso: {fecha_cl(ingreso)}",
            f"Fecha de alta: {fecha_cl(alta)}",
            f"Días de hospitalización: {dias}",
            f"Diagnóstico principal: {motivo}"]),
        Subtitulo("Antecedentes"),
        Lista(list(p.diagnosticos) or ["Sin antecedentes mórbidos conocidos."]),
        Parrafo(texto_alergias(p, rng)),
        Subtitulo("Resumen de la evolución"), Parrafo(resumen),
        Subtitulo("Indicaciones al alta"),
    ]
    if meds:
        bloques.append(Lista([f"{m.nombre} {m.dosis} {m.frecuencia}" for m in meds]))
    else:
        bloques.append(Parrafo("Sin medicamentos de uso permanente."))
    bloques += [Subtitulo("Seguimiento"),
                Parrafo("Control ambulatorio en 7 a 14 días. Consultar en urgencias ante "
                        "empeoramiento de los síntomas."),
                firma(p)]
    return _doc(p, "epicrisis", alta, "Epicrisis – resumen de alta", bloques)


# --------------------------------------------------------------------------- #
# Punto de entrada
# --------------------------------------------------------------------------- #
def generar_documentos(p: Paciente) -> list[Documento]:
    docs: list[Documento] = []

    por_fecha: dict[date, list[Examen]] = {}
    for ex in p.examenes:
        por_fecha.setdefault(ex.fecha, []).append(ex)
    for f, exs in por_fecha.items():
        docs.append(_laboratorio(p, f, exs))

    controles = [e for e in p.eventos if e.tipo == "control"]
    for i, ev in enumerate(controles):
        siguiente = controles[i + 1].fecha if i + 1 < len(controles) else None
        docs.append(_evolucion(p, ev, siguiente))

    # Receta: cuando cambia el tratamiento y en el último control.
    fechas_receta = {e.fecha for e in p.eventos if e.tipo == "cambio_tratamiento"}
    if controles:
        fechas_receta.add(controles[-1].fecha)
    for f in fechas_receta:
        if vigentes(p, f):
            docs.append(_receta(p, f))

    for ev in p.eventos:
        if ev.tipo == "hospitalizacion":
            docs.append(_epicrisis(p, ev))

    return sorted(docs, key=lambda d: (d.fecha, d.tipo))
