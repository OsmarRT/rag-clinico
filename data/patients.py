from __future__ import annotations
import random 
from datetime import date, timedelta
from pathlib import Path
from typing import Optional

import yaml
from faker import Faker
from .schemas import Evento, Examen, Medicamento, Paciente

PERFILES_PATH = Path(__file__).parent / "profiles.yaml"
# fecha de referencia fija, asi el dataset es reproducible sin importar el dia
FECHA_REF_DEFAULT = date(2026, 12, 16)

COMUNAS = ["Puente Alto", "Maipú", "La Florida", "Ñuñoa", "Providencia","Peñalolén", "San Bernardo", "Macul", "Santiago", "Quilicura"]
PREVISIONES = ["Fonasa B", "Fonasa C", "Fonasa D", "Isapre"]
ALERGIAS = ["Penicilina", "AINEs", "Látex", "Mariscos", "Sulfas"]

# --------------------------------------------------------------------------- #
# Utilidades
# --------------------------------------------------------------------------- #
def cargar_perfiles(path: Path = PERFILES_PATH) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)["perfiles"]


def digito_verificador(numero: int) -> str:
    """Dígito verificador de un RUT chileno (módulo 11)."""
    suma, factor = 0, 2
    for d in reversed(str(numero)):
        suma += int(d) * factor
        factor = 2 if factor == 7 else factor + 1
    resto = 11 - suma % 11
    return "0" if resto == 11 else "K" if resto == 10 else str(resto)


def _rut(rng: random.Random, usados: set[str]) -> str:
    while True:
        numero = rng.randint(5_000_000, 25_000_000)
        rut = f"{numero:,}".replace(",", ".") + "-" + digito_verificador(numero)
        if rut not in usados:
            usados.add(rut)
            return rut


def _telefono(rng: random.Random) -> str:
    return f"+56 9 {rng.randint(1000, 9999)} {rng.randint(0, 9999):04d}"


def _edad(nacimiento: date, ref: date) -> int:
    return ref.year - nacimiento.year - ((ref.month, ref.day) < (nacimiento.month, nacimiento.day))


def _identidad(fake: Faker, rng: random.Random, sexo: str) -> tuple[str, str, str]:
    primer = fake.first_name_female if sexo == "F" else fake.first_name_male
    nombres = primer()
    if rng.random() < 0.4:  # segundo nombre
        nombres += " " + primer()
    paterno = fake.last_name()
    materno = fake.last_name()
    while materno == paterno:
        materno = fake.last_name()
    return nombres, paterno, materno


# --------------------------------------------------------------------------- #
# Paciente individual
# --------------------------------------------------------------------------- #
def generar_paciente(
    numero: int,
    perfil: dict,
    fake: Faker,
    rng: random.Random,
    fecha_ref: date,
    ruts_usados: set[str],
    sexo: Optional[str] = None,
    identidad: Optional[tuple[str, str, str]] = None,
    etiquetas: Optional[list[str]] = None,
) -> Paciente:
    sexo = sexo or perfil.get("sexo") or rng.choice(["F", "M"])
    nombres, paterno, materno = identidad or _identidad(fake, rng, sexo)

    lo, hi = perfil["edad"]
    nacimiento = fecha_ref - timedelta(days=rng.randint(lo, hi) * 365 + rng.randint(0, 364))

    # --- Línea de tiempo de controles ------------------------------------- #
    limite = fecha_ref - timedelta(days=14)
    f = fecha_ref - timedelta(days=rng.randint(300, 600))
    controles: list[date] = []
    for _ in range(rng.randint(3, 5)):
        if f > limite:
            break
        controles.append(f)
        f += timedelta(days=rng.randint(70, 110))

    eventos: list[Evento] = [
        Evento(fecha=c, tipo="control", descripcion=f"{perfil['motivo_control']}.")
        for c in controles
    ]
    etiquetas_trampa = list(etiquetas or [])

    # --- Medicamentos (con posible cambio de dosis en el tiempo) ---------- #
    medicamentos: list[Medicamento] = []
    fecha_cambio = controles[rng.randint(1, len(controles) - 1)]
    for m in perfil.get("medicamentos", []):
        inicio = controles[0] - timedelta(days=rng.randint(0, 720))
        cambio = m.get("cambio")
        base = dict(nombre=m["nombre"], indicacion=m["indicacion"])
        if cambio and rng.random() < cambio["prob"]:
            nueva_frec = cambio.get("frecuencia", m["frecuencia"])
            medicamentos.append(Medicamento(
                **base, dosis=m["dosis"], frecuencia=m["frecuencia"],
                inicio=inicio, fin=fecha_cambio - timedelta(days=1)))
            medicamentos.append(Medicamento(
                **base, dosis=cambio["dosis"], frecuencia=nueva_frec,
                inicio=fecha_cambio))
            eventos.append(Evento(
                fecha=fecha_cambio, tipo="cambio_tratamiento",
                descripcion=(f"Se ajusta {m['nombre']} de {m['dosis']} {m['frecuencia']} "
                             f"a {cambio['dosis']} {nueva_frec}.")))
            etiquetas_trampa.append(f"cambio_medicacion:{m['nombre']}")
        else:
            medicamentos.append(Medicamento(
                **base, dosis=m["dosis"], frecuencia=m["frecuencia"], inicio=inicio))

    # --- Exámenes (algunos días antes de ciertos controles) --------------- #
    examenes: list[Examen] = []
    for i, c in enumerate(controles):
        if i % 2 == 0 or i == len(controles) - 1:
            fecha_ex = c - timedelta(days=rng.randint(1, 5))
            for ex in perfil["examenes"]:
                a, b = ex["rango_paciente"]
                valor = round(rng.uniform(a, b), ex["decimales"])
                if ex["decimales"] == 0:
                    valor = float(int(valor))
                examenes.append(Examen(
                    fecha=fecha_ex, nombre=ex["nombre"], valor=valor, unidad=ex["unidad"],
                    ref_min=ex["ref"][0], ref_max=ex["ref"][1]))
            eventos.append(Evento(
                fecha=fecha_ex, tipo="toma_examenes",
                descripcion="Toma de exámenes de laboratorio de control."))

    # --- Hospitalización (opcional) --------------------------------------- #
    if rng.random() < perfil.get("prob_hospitalizacion", 0.0):
        desde = controles[0] + timedelta(days=30)
        hasta = fecha_ref - timedelta(days=30)
        ingreso = desde + timedelta(days=rng.randint(0, (hasta - desde).days))
        alta = ingreso + timedelta(days=rng.randint(2, 7))
        eventos.append(Evento(
            fecha=ingreso, fecha_fin=alta, tipo="hospitalizacion",
            descripcion=f"Hospitalización por {perfil['motivo_hospitalizacion']}."))

    alergias = rng.sample(ALERGIAS, rng.randint(1, 2)) if rng.random() < 0.3 else []

    return Paciente(
        id=f"P-{numero:03d}",
        nombres=nombres, apellido_paterno=paterno, apellido_materno=materno,
        rut=_rut(rng, ruts_usados), sexo=sexo,
        fecha_nacimiento=nacimiento, edad=_edad(nacimiento, fecha_ref),
        telefono=_telefono(rng),
        direccion=fake.street_address(), comuna=rng.choice(COMUNAS),
        prevision=rng.choice(PREVISIONES),
        perfil=perfil["id"],
        diagnosticos=list(perfil["diagnosticos"]),
        alergias=alergias,
        medicamentos=medicamentos,
        examenes=examenes,
        eventos=sorted(eventos, key=lambda e: e.fecha),
        etiquetas_trampa=etiquetas_trampa,
    )


# --------------------------------------------------------------------------- #
# Cohorte
# --------------------------------------------------------------------------- #
def generar_cohorte(
    n: int,
    seed: int = 42,
    fecha_ref: date = FECHA_REF_DEFAULT,
    perfiles: Optional[list[dict]] = None,
    homonimos: bool = True,
) -> list[Paciente]:
    """Genera `n` pacientes. Con `homonimos=True` el último paciente comparte
    nombres y apellido paterno con el primero (trampa para filtros por metadatos)."""
    perfiles = perfiles or cargar_perfiles()
    rng = random.Random(seed)
    fake = Faker("es_CL")
    fake.seed_instance(seed)
    ruts: set[str] = set()

    n_regulares = n - 1 if homonimos and n >= 3 else n
    pacientes: list[Paciente] = []
    pool: list[dict] = []
    for i in range(n_regulares):
        if not pool:  # recorre todos los perfiles antes de repetir
            pool = perfiles[:]
            rng.shuffle(pool)
        pacientes.append(generar_paciente(i + 1, pool.pop(), fake, rng, fecha_ref, ruts))

    if n_regulares < n:
        base = pacientes[0]
        compatibles = [p for p in perfiles
                    if p["id"] != base.perfil and p.get("sexo") in (None, base.sexo)]
        materno = fake.last_name()
        while materno in (base.apellido_materno, base.apellido_paterno):
            materno = fake.last_name()
        gemelo = generar_paciente(
            n, rng.choice(compatibles), fake, rng, fecha_ref, ruts, sexo=base.sexo,
            identidad=(base.nombres, base.apellido_paterno, materno),
            etiquetas=[f"homonimo_de:{base.id}"])
        pacientes[0] = base.model_copy(
            update={"etiquetas_trampa": base.etiquetas_trampa + [f"homonimo_de:{gemelo.id}"]})
        pacientes.append(gemelo)

    return pacientes
