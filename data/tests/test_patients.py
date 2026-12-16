from datetime import date

import pytest

from data.patients import FECHA_REF_DEFAULT, digito_verificador, generar_cohorte


@pytest.fixture(scope="module")
def cohorte():
    return generar_cohorte(8, seed=1)


def test_reproducible():
    a = generar_cohorte(6, seed=7)
    b = generar_cohorte(6, seed=7)
    c = generar_cohorte(6, seed=8)
    assert [p.model_dump_json() for p in a] == [p.model_dump_json() for p in b]
    assert [p.model_dump_json() for p in a] != [p.model_dump_json() for p in c]


def test_cantidad_e_ids_unicos(cohorte):
    assert len(cohorte) == 8
    assert len({p.id for p in cohorte}) == 8


def test_ruts_validos_y_unicos(cohorte):
    assert len({p.rut for p in cohorte}) == len(cohorte)
    for p in cohorte:
        cuerpo, dv = p.rut.replace(".", "").split("-")
        assert digito_verificador(int(cuerpo)) == dv


def test_fechas_dentro_del_rango(cohorte):
    for p in cohorte:
        assert p.fecha_nacimiento < FECHA_REF_DEFAULT
        for e in p.eventos:
            assert e.fecha <= FECHA_REF_DEFAULT
            if e.fecha_fin:
                assert e.fecha_fin <= FECHA_REF_DEFAULT
        for ex in p.examenes:
            assert ex.fecha <= FECHA_REF_DEFAULT


def test_medicamentos_sin_solapamiento(cohorte):
    for p in cohorte:
        por_nombre: dict[str, list] = {}
        for m in p.medicamentos:
            por_nombre.setdefault(m.nombre, []).append(m)
        for versiones in por_nombre.values():
            versiones.sort(key=lambda m: m.inicio)
            for anterior, siguiente in zip(versiones, versiones[1:]):
                assert anterior.fin is not None and anterior.fin < siguiente.inicio


def test_homonimos(cohorte):
    primero, ultimo = cohorte[0], cohorte[-1]
    assert (primero.nombres, primero.apellido_paterno) == (ultimo.nombres, ultimo.apellido_paterno)
    assert primero.apellido_materno != ultimo.apellido_materno
    assert primero.rut != ultimo.rut
    assert primero.perfil != ultimo.perfil
    assert any(t.startswith("homonimo_de") for t in primero.etiquetas_trampa)


def test_sin_homonimos():
    pacientes = generar_cohorte(5, seed=3, homonimos=False)
    nombres = {(p.nombres, p.apellido_paterno) for p in pacientes}
    assert len(nombres) == 5


def test_perfiles_coherentes():
    pacientes = generar_cohorte(14, seed=5)
    for p in pacientes:
        if p.perfil == "sano":
            assert not any(ex.alterado for ex in p.examenes)
            assert p.medicamentos == []
        if p.perfil == "embarazo":
            assert p.sexo == "F"
        if p.perfil == "dm2":
            assert any(ex.alterado for ex in p.examenes)


def test_cambio_de_medicacion_deja_evento():
    pacientes = generar_cohorte(14, seed=5)
    con_cambio = [p for p in pacientes
                  if any(t.startswith("cambio_medicacion") for t in p.etiquetas_trampa)]
    assert con_cambio, "se esperaba al menos un paciente con cambio de medicación"
    for p in con_cambio:
        assert any(e.tipo == "cambio_tratamiento" for e in p.eventos)
