"""How the export is split (web/exportacion.py): the parts by group and
model, their order, and the preview the Exportar screen shows -- tested
without Flask."""

from aurora_exam_splitter.core.roster import Student
from aurora_exam_splitter.core.split_plan import NoReading, Proposal, SplitPlan
from aurora_exam_splitter.web.exportacion import SIN_GRUPO, SIN_MODELO, lotes, previstos

ALUMNOS = [Student(id_alumno=str(i), nombre=f"N{i}", apellidos=f"A{i}") for i in range(1, 5)]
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


def _plan(moodle=None):
    # Student 4 has no Moodle id: a special case, not in a main ZIP.
    return SplitPlan(total_pages=16, boundaries=CORTES, roster=ALUMNOS,
                     moodle_map=moodle if moodle is not None else {"1": "m1", "2": "m2", "3": "m3"},
                     proposer=_EnOrden())


def _claves(partes):
    return [(p.grupo, p.modelo) for p in partes]


def test_por_grupo_y_modelo_sin_grupo_y_sin_modelo_al_final():
    modelos = {0: "Modelo B", 4: "Modelo A", 8: None, 12: "Modelo A"}
    grupos = {"1": "b", "2": "A", "4": "A"}  # 3 has no group
    partes = lotes(_plan(), "moodle", modelos, grupos, por_modelo=True, por_grupo=True)
    assert _claves(partes) == [("A", "Modelo A"), ("b", "Modelo B"), (SIN_GRUPO, SIN_MODELO)]
    assert [a.student.id_alumno for a in partes[0].examenes] == ["2", "4"]


def test_sin_separar_una_sola_parte():
    partes = lotes(_plan(), "moodle", {0: "Modelo A"}, {"1": "A"}, por_modelo=False, por_grupo=False)
    assert _claves(partes) == [(None, None)] and len(partes[0].examenes) == 4


def test_numerados_cada_corte_con_su_numero():
    plan = SplitPlan(total_pages=16, boundaries=CORTES, roster=[], moodle_map={}, proposer=NoReading())
    partes = lotes(plan, "numerados", {0: "Modelo A", 4: "Modelo A"}, {}, por_modelo=True, por_grupo=True)
    assert _claves(partes) == [(None, "Modelo A"), (None, SIN_MODELO)]
    assert partes[0].examenes == [(1, 0, 4), (2, 4, 8)] and partes[1].examenes == [(3, 8, 12), (4, 12, 16)]


def test_previstos_cuenta_lo_que_se_escribe():
    vista = previstos(_plan(), "moodle", {0: "Modelo A", 4: "Modelo A", 8: "Modelo B", 12: "Modelo B"}, {})
    assert set(vista) == {"gm", "g", "m", ""}
    # Student 4 (no Moodle id) goes to the special cases.
    assert vista["m"] == [{"grupo": None, "modelo": "Modelo A", "n": 2}, {"grupo": None, "modelo": "Modelo B", "n": 1}]
    assert vista[""] == [{"grupo": None, "modelo": None, "n": 3}]
    # Without the assignment's table every exam with a student counts.
    assert previstos(_plan(), "curso", {}, {})[""][0]["n"] == 4
