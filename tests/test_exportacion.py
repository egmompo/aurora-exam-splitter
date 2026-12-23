"""How the export is laid out (web/exportacion.py): the levels, the
arrangement, each exam's path and ZIP, the file names, and the preview the
Exportar screen shows -- tested without Flask."""

import dataclasses

from aurora_exam_splitter.core.roster import Student
from aurora_exam_splitter.core.split_plan import NoReading, Proposal, SplitPlan
from aurora_exam_splitter.web.exportacion import (
    ESTUDIANTE,
    GRUPO,
    MODELO,
    SIN_GRUPO,
    SIN_MODELO,
    Estructura,
    carpeta_moodle,
    casos_especiales,
    distribuir,
    estructura,
    iniciales,
    niveles,
    vista_previa,
)


def con_moodle(alumnos, mapa):
    """The students with their Moodle number, as the assignment's table gives it."""
    return [dataclasses.replace(s, id_moodle=mapa.get(s.id_alumno)) for s in alumnos]


ALUMNOS = [Student(id_alumno=str(i), nombre=f"N{i}") for i in range(1, 5)]
CORTES = [0, 4, 8, 12]


class _EnOrden:
    """The Nth split gets the Nth student (test_split_plan.py's stand-in)."""

    zone = None

    def propose(self, boundaries, total_pages):
        return Proposal(assignments={p: ALUMNOS[i].id_alumno for i, p in enumerate(sorted(boundaries))})

    def best_free(self, page, taken):
        return None

    def suggestions(self, page):
        return []

    def probability(self, page, id_alumno):
        return None

    def name_page(self, page, id_alumno):
        return None

    def marks_on_page(self, page, id_alumno):
        return {}

    def by_elimination(self, page, id_alumno):
        return False

    def group_contradiction(self, page, id_alumno):
        return None


def _plan(grupos=None):
    # Student 4 has no Moodle id: a special case, not in a main ZIP.
    alumnos = con_moodle(ALUMNOS, {"1": "m1", "2": "m2", "3": "m3"})
    alumnos = [dataclasses.replace(s, grupo=(grupos or {}).get(s.id_alumno)) for s in alumnos]
    return SplitPlan(total_pages=16, boundaries=CORTES, roster=alumnos, proposer=_EnOrden())


def _rutas(zips):
    return {z.nombre: [a.ruta.as_posix() for a in z.archivos] for z in zips}


MODELOS = {0: "Modelo B", 4: "Modelo A", 8: None, 12: "Modelo A"}
GRUPOS = {"1": "b", "2": "A", "4": "A"}  # 3 has no group


def test_por_defecto_un_zip_con_todo_el_arbol_sin_grupo_y_sin_modelo_al_final():
    disponibles = niveles("moodle", True, True)
    assert disponibles == (GRUPO, MODELO, ESTUDIANTE)
    arreglo = estructura(None, disponibles)
    assert arreglo == Estructura((GRUPO, MODELO, ESTUDIANTE), (), 0)
    zips = distribuir(_plan(GRUPOS), "moodle", MODELOS, True, arreglo)
    # Student 4 has no Moodle id: a special case, in no main ZIP.
    assert _rutas(zips) == {"aurora_salida.zip": [
        "A/Modelo A/N2_m2_assignsubmission_file/2-N.pdf",
        "b/Modelo B/N1_m1_assignsubmission_file/1-N.pdf",
        f"{SIN_GRUPO}/{SIN_MODELO}/N3_m3_assignsubmission_file/3-N.pdf",
    ]}


def test_un_zip_por_cada_nivel_a_la_izquierda_conservando_la_ruta_entera():
    arreglo = estructura({"orden": [MODELO, GRUPO, ESTUDIANTE], "corte": 1}, niveles("moodle", True, True))
    zips = distribuir(_plan(GRUPOS), "moodle", MODELOS, True, arreglo)
    assert _rutas(zips) == {
        "aurora_Modelo A.zip": ["Modelo A/A/N2_m2_assignsubmission_file/2-N.pdf"],
        "aurora_Modelo B.zip": ["Modelo B/b/N1_m1_assignsubmission_file/1-N.pdf"],
        f"aurora_{SIN_MODELO}.zip": [f"{SIN_MODELO}/{SIN_GRUPO}/N3_m3_assignsubmission_file/3-N.pdf"],
    }


def test_la_estructura_pedida_se_ajusta_a_lo_que_hay():
    disponibles = niveles("moodle", True, False)  # no groups this run
    assert disponibles == (MODELO, ESTUDIANTE)
    # An unknown level dropped, one not mentioned added, the ZIP point within range.
    assert estructura({"orden": [GRUPO, ESTUDIANTE], "corte": 9}, disponibles) == \
        Estructura((ESTUDIANTE, MODELO), (), 2)  # a «›» before each level and after the last
    assert estructura({"orden": [MODELO], "sin_usar": [ESTUDIANTE], "corte": "x"}, disponibles) == \
        Estructura((MODELO,), (ESTUDIANTE,), 0)
    # A «›» after the last level too, whichever it is; none further.
    assert estructura({"orden": [MODELO], "sin_usar": [ESTUDIANTE], "corte": 1}, disponibles).corte == 1
    assert estructura({"orden": [MODELO, ESTUDIANTE], "corte": 3}, disponibles).corte == 2


def test_sin_estudiante_los_pdf_sueltos_y_moodle_no_los_reconoce():
    disponibles = niveles("moodle", False, False)
    arreglo = estructura({"orden": [], "sin_usar": [ESTUDIANTE]}, disponibles)
    zips = distribuir(_plan(), "moodle", {}, False, arreglo)
    assert _rutas(zips) == {"aurora_salida.zip": ["1-N.pdf", "2-N.pdf", "3-N.pdf"]}
    assert vista_previa(zips, "moodle", arreglo, disponibles, 1000, set())["moodle"] == "sin-estudiante"


def test_numerados_cada_corte_con_su_numero():
    plan = SplitPlan(total_pages=16, boundaries=CORTES, roster=[], proposer=NoReading())
    disponibles = niveles("numerados", True, False)
    assert disponibles == (MODELO,)
    zips = distribuir(plan, "numerados", {0: "Modelo A", 4: "Modelo A"}, False, estructura(None, disponibles))
    assert _rutas(zips) == {"aurora_examenes.zip": [
        "Modelo A/0001.pdf", "Modelo A/0002.pdf", f"{SIN_MODELO}/0003.pdf", f"{SIN_MODELO}/0004.pdf"]}


def test_la_vista_previa_cuenta_carpetas_arbol_y_tamano():
    disponibles = niveles("moodle", True, True)
    arreglo = estructura({"corte": 1}, disponibles)  # a ZIP per group
    zips = distribuir(_plan(GRUPOS), "moodle", MODELOS, True, arreglo)
    vista = vista_previa(zips, "moodle", arreglo, disponibles, 1000.0, quitadas={4, 5})
    assert vista["moodle"] == "lista"
    assert vista["niveles"][GRUPO] == {"titulo": "Grupo", "n": 3}
    assert [z["nombre"] for z in vista["zips"]] == ["aurora_A.zip", "aurora_b.zip", f"aurora_{SIN_GRUPO}.zip"]
    a = vista["zips"][0]
    assert a["archivos"] == 1 and a["tamano"] == 2000  # pages 4-7, two of them removed
    assert a["arbol"] == [{"nombre": "A", "n": 1, "hijos": [{"nombre": "Modelo A", "n": 1, "hijos": [
        {"nombre": "N2_m2_assignsubmission_file", "n": 1, "hijos": [{"nombre": "2-N.pdf"}]}]}]}]


def test_iniciales_minusculas_para_las_particulas_y_una_por_parte_de_apellido_compuesto():
    assert iniciales("Federico del Valle") == "FdV"
    assert iniciales("Laura Filipa Gomez-Sullivan de Castro") == "LFGSdC"
    assert iniciales("Álvaro Núñez") == "AN"


def test_un_guion_bajo_en_el_nombre_nunca_llega_a_la_carpeta_de_moodle():
    # Moodle reads the participant id as the folder name's second '_' piece:
    # "Marie_Sklodowska Curie_9001_..." would read "Sklodowska Curie" as the id.
    carpeta = carpeta_moodle("Marie_Sklodowska  Curie", "9001")
    assert carpeta == "Marie Sklodowska Curie_9001_assignsubmission_file"
    assert carpeta.split("_")[1] == "9001"


def test_debajo_del_estudiante_moodle_lo_acepta_pero_con_carpetas():
    disponibles = niveles("moodle", True, False)
    arreglo = estructura({"orden": [ESTUDIANTE, MODELO]}, disponibles)
    zips = distribuir(_plan(), "moodle", {0: "Modelo A"}, False, arreglo)
    vista = vista_previa(zips, "moodle", arreglo, disponibles, 1000, set())
    assert vista["moodle"] == "lista-con-carpetas" and vista["debajo_del_estudiante"] == ["Modelo"]
    assert not vista["por_defecto"]
    defecto = estructura(None, disponibles)
    assert vista_previa(zips, "moodle", defecto, disponibles, 1000, set())["por_defecto"]


def test_mas_zips_de_lo_habitual():
    disponibles = niveles("moodle", True, True)
    plan = _plan(GRUPOS)  # groups A, b and none: 3; models A, B and none: 3
    por_alumno = estructura({"corte": 3}, disponibles)  # a ZIP per student
    zips = distribuir(plan, "moodle", MODELOS, True, por_alumno)
    vista = vista_previa(zips, "moodle", por_alumno, disponibles, 1000, set())
    assert len(vista["zips"]) == 3 and vista["zips_habituales"] == {"nivel": "Grupo", "n": 3}
    assert vista["patron_archivo"] == "<ID>-<iniciales>.pdf"
    solo = estructura(None, niveles("moodle", False, False))
    assert vista_previa(distribuir(_plan(), "moodle", {}, False, solo), "moodle", solo,
                        niveles("moodle", False, False), 1000, set())["zips_habituales"] == {"nivel": None, "n": 1}


def test_casos_especiales_aparte_con_00_y_lo_que_se_sabe():
    plan = _plan(GRUPOS)  # student 4 has no Moodle id
    plan.set_assignment(8, None)  # and the exam at page 8 left without a student
    especiales = casos_especiales(plan, "moodle", lambda p: f"pagina-{p + 1}")
    assert especiales.nombre == "aurora_casos_especiales.zip"
    assert [a.ruta.as_posix() for a in especiales.archivos] == [
        "00-sin-id-en-la-tarea_N4.pdf", "00-sin-estudiante_pagina-9.pdf"]
    # Without names every exam is numbered in the main ZIP: nothing apart.
    assert casos_especiales(plan, "numerados", str) is None
    # Everyone matched, with a Moodle id: no special-cases ZIP.
    todos = con_moodle(ALUMNOS, {str(i): f"m{i}" for i in range(1, 5)})
    completo = SplitPlan(total_pages=16, boundaries=CORTES, roster=todos, proposer=_EnOrden())
    assert casos_especiales(completo, "moodle", str) is None
    # The preview shows them, apart.
    disponibles = niveles("moodle", False, True)
    arreglo = estructura(None, disponibles)
    vista = vista_previa(distribuir(plan, "moodle", {}, True, arreglo), "moodle", arreglo, disponibles, 1000,
                         set(), especiales)
    assert vista["especiales"]["archivos"] == 2 and vista["especiales"]["arbol"][0] == {
        "nombre": "00-sin-id-en-la-tarea_N4.pdf"}
