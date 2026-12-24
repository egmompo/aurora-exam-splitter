"""A new analysis of the same scans: what's remembered of each page
(PdfSource.recall) and which decisions of the review before stay
(web/conservar.py) -- no OCR."""

import pymupdf
import pytest

from aurora_exam_splitter.core.blank_pages import BlankPages
from aurora_exam_splitter.core.pdf_source import PdfSource
from aurora_exam_splitter.core.roster import Student
from aurora_exam_splitter.core.split_plan import NoReading, Proposal, SplitPlan
from aurora_exam_splitter.web import conservar
from aurora_exam_splitter.web.registro import Tipo
from aurora_exam_splitter.web.state import AppState

ALUMNOS = [Student("1", "Marie Curie"), Student("2", "Niels Bohr"), Student("3", "Enrico Fermi")]
TOTAL = 12


class _EnOrden(NoReading):
    def __init__(self, alumnos):
        self.ids = [s.id_alumno for s in alumnos]

    def propose(self, boundaries, total_pages):
        return Proposal(assignments={p: self.ids[i] if i < len(self.ids) else None for i, p in enumerate(boundaries)})


@pytest.fixture
def pdf(tmp_path):
    doc = pymupdf.open()
    for _ in range(TOTAL):
        doc.new_page()
    doc.save(tmp_path / "a.pdf")
    return tmp_path / "a.pdf"


def test_each_page_is_remembered_as_scanned_and_by_its_way_up(pdf):
    memoria: dict = {}
    llamadas = []

    def leer(p, que):
        return p.recall("x", que, lambda: llamadas.append(que) or len(llamadas))

    with PdfSource(pdf, memory=memoria) as p:
        assert leer(p, 2) == leer(p, 2) == 1
        p.turn_upside_down(2)
        assert leer(p, 2) == 2  # turned: another image
        p.swap_with_next(2)
        assert leer(p, 3) == 2  # the turned page, now the next one
    with PdfSource(pdf, memory=memoria) as p:
        assert leer(p, 2) == 1  # opened again: as scanned
    with PdfSource(pdf) as p:  # without memory
        assert leer(p, 2) == 3 and leer(p, 2) == 4


def _analizada(pdf, alumnos=ALUMNOS, cortes=(0, 4, 8), **campos):
    s = AppState()
    s.pdf = PdfSource(pdf)
    s.firma_escaneos = "mismos"
    s.roster = list(alumnos)
    s.plan = SplitPlan(total_pages=TOTAL, boundaries=list(cortes), roster=s.roster, proposer=_EnOrden(alumnos))
    for k, v in campos.items():
        setattr(s, k, v)
    return s


@pytest.fixture
def antes(pdf):
    s = _analizada(pdf, problemas=["1", "2"], problemas_pedidos={"n": 1})
    yield s
    s.cleanup()


def _otra_vez(antes, pdf, detectados=(0, 4, 8), **campos):
    """The review of `antes` put back on a new analysis."""
    previa = conservar.recoger(antes)
    s = _analizada(pdf, cortes=conservar.cortes(previa, list(detectados)), **campos)
    conservar.reponer(s, previa, list(detectados))
    s.cleanup()
    return s


def _elegir(s, pagina, alumno):
    s.plan.set_assignment(pagina, alumno)
    s.decisiones.decidir(Tipo.ESTUDIANTE, pagina, alumno, s.plan.proposed(pagina))


def test_another_table_keeps_the_picks_of_students_still_in_it(antes, pdf):
    _elegir(antes, 0, "3")
    _elegir(antes, 4, "1")
    s = _otra_vez(antes, pdf, alumnos=ALUMNOS[1:] + [Student("9", "Lise Meitner")])  # Curie no longer in it
    asignado = {a.start_page: a.student.id_alumno for a in s.plan.assignments()}
    assert asignado[0] == "3" and asignado.get(4) != "1"
    assert s.decisiones.valores(Tipo.ESTUDIANTE) == {0: "3"}
    assert [(d.clave, d.motivo) for d in s.decisiones.anuladas] == [(4, conservar.NUEVO_ANALISIS)]


def test_without_tables_no_pick_stays(antes, pdf):
    _elegir(antes, 0, "3")
    s = _otra_vez(antes, pdf, alumnos=[])
    assert s.plan.assignments() == [] and s.decisiones.valores(Tipo.ESTUDIANTE) == {}


def test_the_users_splits_go_over_the_detected_ones(antes, pdf):
    antes.plan.add_split(6)
    antes.plan.remove_split(8)
    antes.decisiones.decidir(Tipo.CORTE, 6, True, False)
    antes.decisiones.decidir(Tipo.CORTE, 8, False, True)
    s = _otra_vez(antes, pdf, detectados=(0, 4, 8, 10))  # another original: one more found
    assert s.plan.boundaries == [0, 4, 6, 10]
    # Found now without the user's help: no longer a change of theirs.
    s = _otra_vez(antes, pdf, detectados=(0, 4, 6, 8))
    assert not s.decisiones.ver(Tipo.CORTE, 6).cambia and s.decisiones.ver(Tipo.CORTE, 8).cambia


def _revision(sheets=True):
    return BlankPages([0, 4, 8], TOTAL, {2: 0.0, 3: 0.0, 6: 0.0}, statement=False, sheets=sheets)


def test_the_cleaning_stays_while_it_is_asked_for(antes, pdf):
    antes.paginas_blanco = _revision()
    antes.paginas_blanco.set_page(2, False)
    antes.decisiones.decidir(Tipo.PAGINA, 2, False, True)
    s = _otra_vez(antes, pdf, paginas_blanco=_revision())
    assert 2 not in s.paginas_blanco.removed_pages() and s.decisiones.valores(Tipo.PAGINA) == {2: False}
    s = _otra_vez(antes, pdf)  # no cleaning now
    assert s.decisiones.valores(Tipo.PAGINA) == {} and len(s.decisiones.anuladas) == 1


def test_the_problems_still_on_the_list_stay(antes, pdf):
    antes.decisiones.decidir(Tipo.PROBLEMA, 2, ("1",), ("2",))
    antes.decisiones.decidir(Tipo.PROBLEMA, 6, ("2",), ("1",))
    antes.decisiones.decidir(Tipo.PROBLEMA_CONFIRMADO, 10)
    s = _otra_vez(antes, pdf, problemas=["1", "2"])
    assert s.decisiones.valores(Tipo.PROBLEMA) == {2: ("1",), 6: ("2",)}
    assert s.decisiones.valores(Tipo.PROBLEMA_CONFIRMADO) == {10: True}
    s = _otra_vez(antes, pdf, problemas=["1", "3"])
    assert s.decisiones.valores(Tipo.PROBLEMA) == {2: ("1",)}
    assert s.decisiones.valores(Tipo.PROBLEMA_CONFIRMADO) == {}  # of another list's proposal
    s = _otra_vez(antes, pdf)  # not split by problem now
    assert s.decisiones.valores(Tipo.PROBLEMA) == {}


def test_other_scans_forget_the_review_and_what_was_read(antes):
    antes.revision_anterior = conservar.recoger(antes)
    memoria = antes.recordar_escaneos("mismos")
    memoria["x"] = 1
    assert antes.recordar_escaneos("mismos") is memoria and antes.revision_anterior is not None
    assert antes.recordar_escaneos("otros") == {} and antes.revision_anterior is None


def test_a_cancelled_analysis_keeps_the_review_set_aside(antes):
    antes.revision_anterior = previa = conservar.recoger(antes)
    antes.reset_upload()  # the new upload, then «Cancelar»: no plan
    assert conservar.recoger(antes) is previa
    antes.forget_exam()
    assert conservar.recoger(antes) is None
