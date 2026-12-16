from __future__ import annotations
from datetime import date
from typing import Literal, Optional

from pydantic import BaseModel, Field, computed_field, model_validator

TipoEvento = Literal[
    "control",
    "toma_examenes",
    "cambio_tratamiento",
    "hospitalizacion",
]
class Medicamento(BaseModel):
    nombre: str
    dosis: str
    frecuencia: str
    indicacion: str
    inicio: date
    fin : Optional[date] = None #none se refiere a vigente

    @model_validator(mode="after")
    def _validar_fechas(self) -> "Medicamento":
        if self.fin is not None and self.fin < self.inicio:
            raise ValueError("La fecha de fin no puede ser anterior a la fecha de inicio.")
        return self

class Examen(BaseModel):
    fecha: date
    nombre: str
    valor: float
    unidad: str
    ref_min: float
    ref_max: float

    @computed_field
    @property
    def alterado(self) -> bool:
        return not (self.ref_min <= self.valor <= self.ref_max)

class Evento(BaseModel):
    fecha: date
    tipo: TipoEvento
    descripcion: str
    fecha_fin: Optional[date] = None

    @model_validator(mode="after")
    def _validar_fechas(self) -> "Evento":
        if self.fecha_fin is not None and self.fecha_fin < self.fecha:
            raise ValueError("La fecha de fin no puede ser anterior a la fecha de inicio.")
        return self

class Paciente(BaseModel):
    id: str
    nombres: str
    apellido_paterno: str
    apellido_materno: str
    rut: str
    sexo: Literal["M", "F"]
    fecha_nacimiento: date
    edad: int
    telefono: str
    direccion: str
    comuna: str
    prevision: str
    perfil: str
    diagnosticos: list[str] = Field(default_factory=list)
    alergias: list[str] = Field(default_factory=list) # lista vacia es porque no tiene
    medicamentos: list[Medicamento] = Field(default_factory=list)
    examenes: list[Examen] = Field(default_factory=list)
    eventos: list[Evento] = Field(default_factory=list)
    # Marcas de las "trampas" deliberadas (homónimos, cambios de medicación...).
    # Sirven después para construir preguntas difíciles de evaluación.
    etiquetas_trampa: list[str] = Field(default_factory=list)

    @computed_field
    @property
    def nombre_completo(self) -> str:
        return f"{self.nombres} {self.apellido_paterno} {self.apellido_materno}"

    @model_validator(mode="after")
    def _eventos_ordenados(self) -> "Paciente":
        fechas = [e.fecha for e in self.eventos]
        if fechas != sorted(fechas):
            raise ValueError("Los eventos deben estar ordenados por fecha.")
        return self
    