"""The problems screen's actions (web/aplicacion/problemas.py) on a made-up
run: the plan, the OCR lines and the box readings set directly -- no OCR."""

from pathlib import PurePosixPath

import numpy as np
import pytest

from aurora_exam_splitter.core.boundary_detector import OcrLine
from aurora_exam_splitter.core.problems import SYMBOLS
from aurora_exam_splitter.core.split_plan import NoReading, SplitPlan
from aurora_exam_splitter.web.aplicacion import deshacer, problemas
from aurora_exam_splitter.web.aplicacion.comun import Rechazo
from aurora_exam_splitter.web.state import AppState

# Four exams of 8 pages: a cover sheet (pages 0-1) and three answer sheets.
CORTES = [0, 8, 16, 24]
TOTAL = 32
ETIQUETA = (0.80, 0.03, 0.89, 0.05)


def _aspecto(rng, base=None):
    v = base + 0.02 * rng.standard_normal(100) if base is not None else rng.standard_normal(100)
    v = v - v.mean()
    v = v / np.linalg.norm(v)
    return v, v[::-1].copy()


def _caja(digito):
    """A box crop's symbols as if `digito` were written clearly in it."""
    q = np.full((3, len(SYMBOLS) + 2), 0.002, dtype=np.float32)
    q[0, 0] = q[2, 0] = 0.9
    q[1, SYMBOLS.index(digito) + 1] = 0.9
    return (q / q.sum(axis=1, keepdims=True)).astype(np.float16)


@pytest.fixture
def state():
    s = AppState()
    s.plan = SplitPlan(total_pages=TOTAL, boundaries=CORTES, roster=[], proposer=NoReading())
    s.problemas = ["1", "2", "3"]
    rng = np.random.default_rng(1)
    portada = rng.standard_normal(100)
    for inicio in CORTES:
        s.huellas_portada[inicio], s.huellas_giradas[inicio] = _aspecto(rng, portada)
        for k, p in enumerate(range(inicio + 2, inicio + 8, 2), start=1):
            s.huellas_portada[p], s.huellas_giradas[p] = _aspecto(rng)
            s.lineas_paginas[p] = [OcrLine("Problema:", ETIQUETA)]
            s.cajas_problema[p] = _caja(str(k))  # every box clear: 1, 2, 3
        s.cajas_problema[inicio] = None
    # The third exam's last sheet: nothing in the box, nothing at the answer's start
    s.cajas_problema[22] = None
    yield s
    s.cleanup()


def _hojas(datos, inicio):
    return next(e for e in datos["examenes"] if e["inicio"] == inicio)["hojas"]


def test_each_sheets_problem_and_the_statement(state):
    datos = problemas.vista(state)
    assert datos["lista"] == ["1", "2", "3"]
    examen = next(e for e in datos["examenes"] if e["inicio"] == 0)
    assert [(e["pagina"], e["destino"]) for e in examen["enunciado"]] == [(0, "Enunciado")]
    assert [(h["pagina"], h["problemas"], h["duda"]) for h in examen["hojas"]] == [
        (2, ["1"], None), (4, ["2"], None), (6, ["3"], None)]
    assert [(c["nombre"], c["num_examenes"]) for c in datos["paginas_enunciado"]] == [("Enunciado, página 1", 4)]
    # The third exam's last sheet, nothing read: no guess («Sin problema»)
    assert _hojas(datos, 16)[2]["problemas"] == [] and _hojas(datos, 16)[2]["duda"] == "sin problema"
    assert datos["cuentas"] == {"1": 4, "2": 4, "3": 3}
    assert next(e for e in datos["examenes"] if e["inicio"] == 16)["faltan"] == ["3"]


def test_choosing_confirming_and_undoing(state):
    datos = problemas.elegir(state, 22, ["2"])
    assert _hojas(datos, 16)[2] | {"sugeridos": None} == {
        "pagina": 22, "problemas": ["2"], "elegido": True, "duda": None, "sugeridos": None, "con_reverso": True}
    assert next(e for e in datos["examenes"] if e["inicio"] == 16)["faltan"] == ["3"]
    numero = datos["deshacer"]
    deshacer.deshacer(state, numero)
    assert _hojas(problemas.vista(state), 16)[2]["duda"] == "sin problema"
    with pytest.raises(Rechazo, match="no tiene problema"):  # nothing to accept
        problemas.confirmar(state, 22)
    otros = problemas.elegir(state, 22, ["Otros"])  # a draft: to «-otros.pdf»
    assert _hojas(otros, 16)[2]["problemas"] == ["Otros"] and _hojas(otros, 16)[2]["duda"] is None


def test_two_problems_on_one_sheet(state):
    datos = problemas.elegir(state, 4, ["3", "2"])
    assert _hojas(datos, 0)[1]["problemas"] == ["3", "2"]
    with pytest.raises(Rechazo, match="uno o dos"):
        problemas.elegir(state, 4, ["1", "2", "3"])
    with pytest.raises(Rechazo, match="uno o dos"):
        problemas.elegir(state, 4, ["9"])
    with pytest.raises(Rechazo, match="uno o dos"):
        problemas.elegir(state, 4, ["Enunciado", "1"])
    # a statement page not recognised as one: sent to the statement
    assert _hojas(problemas.elegir(state, 6, ["Enunciado"]), 0)[2]["problemas"] == ["Enunciado"]
    assert problemas.decidir(state)["paginas"][6] == ["Enunciado"]


def test_a_sheets_pills_all_removed_leave_it_without_a_problem(state):
    datos = problemas.elegir(state, 2, [])
    hoja = _hojas(datos, 0)[0]
    assert hoja["problemas"] == [] and hoja["duda"] == "sin problema" and hoja["elegido"] is True
    assert problemas.decidir(state)["paginas"][2] == []  # to «-otros.pdf» on export


def test_only_pages_of_an_exam_take_a_problem(state):
    for pagina in (99, "2", None):
        with pytest.raises(Rechazo):
            problemas.elegir(state, pagina, ["1"])
    with pytest.raises(Rechazo, match="no tiene problema|hoja de respuestas"):
        problemas.confirmar(state, 3)  # a back: nothing to confirm


def test_a_back_separated_from_the_magnifier_takes_its_own_problem(state):
    datos = problemas.vista(state)
    tercero = next(e for e in datos["examenes"] if e["inicio"] == 16)
    assert tercero["faltan"] == ["3"]
    assert tercero["reversos"] == []  # hidden until separated
    datos = problemas.separar(state, 21, True)
    tercero = next(e for e in datos["examenes"] if e["inicio"] == 16)
    assert [r["pagina"] for r in tercero["reversos"]] == [21]
    with pytest.raises(Rechazo, match="Solo se separan"):
        problemas.separar(state, 20, True)  # an answer sheet's front: always shown
    datos = problemas.elegir(state, 21, ["3"])  # problem 3 on the back of problem 2's sheet
    tercero = next(e for e in datos["examenes"] if e["inicio"] == 16)
    assert tercero["faltan"] == []
    assert next(r for r in tercero["reversos"] if r["pagina"] == 21) == {
        "pagina": 21, "frente": 20, "problemas": ["3"], "propio": True}
    assert tercero["reversos"]  # still shown: one has its own
    paginas = problemas.decidir(state)["paginas"]
    assert paginas[21] == ["3"] and paginas[20] == ["2"]
    datos = problemas.elegir(state, 21, [])  # its pills removed: it follows its front again
    assert next(e for e in datos["examenes"] if e["inicio"] == 16)["faltan"] == ["3"]
    assert 21 not in problemas.decidir(state)["paginas"]
    datos = problemas.separar(state, 21, False)  # «Juntar con su hoja»: hidden again
    assert next(e for e in datos["examenes"] if e["inicio"] == 16)["reversos"] == []


def test_a_statement_sheet_takes_its_own_destination_in_one_exam(state):
    datos = problemas.elegir(state, 8, ["1"])  # the second exam's cover: a test, here only
    examenes = {e["inicio"]: e for e in datos["examenes"]}
    assert examenes[8]["enunciado"][0] | {"clase": None} == {"pagina": 8, "clase": None, "destino": "1", "propio": True,
                                                             "separada": True}
    assert examenes[0]["enunciado"][0]["destino"] == "Enunciado"  # the others as the panel says
    with pytest.raises(Rechazo):
        problemas.elegir(state, 8, ["1", "2"])  # one destination per statement sheet
    datos = problemas.elegir(state, 8, [])
    assert next(e for e in datos["examenes"] if e["inicio"] == 8)["enunciado"][0]["propio"] is False


def test_a_statement_page_sent_to_a_problem(state):
    datos = problemas.destino_enunciado(state, "posicion:0", "1")
    assert datos["paginas_enunciado"][0]["destino"] == "1"
    assert next(e for e in datos["examenes"] if e["inicio"] == 0)["enunciado"][0]["destino"] == "1"
    with pytest.raises(Rechazo, match="no está en la lista"):
        problemas.destino_enunciado(state, "posicion:0", "bonus")
    with pytest.raises(Rechazo, match="no existe"):
        problemas.destino_enunciado(state, "posicion:7", "1")


def test_changing_the_list_proposes_again_from_the_same_readings(state):
    problemas.elegir(state, 22, ["2"])
    datos = problemas.cambiar_lista(state, {"nombres": [["1"], ["2"], ["bonus", "extra"]]})
    assert datos["lista"] == ["1", "2", "bonus"]
    assert datos["nombres"] == [["1"], ["2"], ["bonus", "extra"]] and datos["archivos"] == [["1"], ["2"], ["bonus"]]
    assert _hojas(datos, 0)[2]["problemas"] != ["3"]  # 3 isn't listed any more
    assert _hojas(datos, 16)[2]["problemas"] == ["2"]  # a choice still listed: kept
    with pytest.raises(Rechazo) as e:
        problemas.cambiar_lista(state, {"nombres": [["1"], ["2"], ["2"]]})
    assert e.value.campo == "problemas"


def test_a_problems_other_name_and_problems_joined_in_one_file(state, tmp_path):
    """The editor's problems: «tres» another name of 3 (read as it), and 2
    and 3 in one file -- still a pill each on the screen, one PDF
    «-p2-p3.pdf» and one report column «Problemas 2 y 3»."""
    from aurora_exam_splitter.web.aplicacion import exportar

    state.pdf = _pdf(tmp_path)
    datos = problemas.cambiar_lista(state, {"nombres": [["1"], ["2"], ["3", "tres"]], "archivos": [["1"], ["2", "3"]]})
    assert [h["problemas"] for h in _hojas(datos, 0)] == [["1"], ["2"], ["3"]]
    exportar.confirmar(state)
    nombres = [a.ruta.as_posix() for z in exportar._disposicion(state, None, set())[4] for a in z.archivos]
    assert nombres[:3] == ["0001-enunciado.pdf", "0001-p1.pdf", "0001-p2-p3.pdf"]
    assert "Problemas 2 y 3" in state.informe.columnas and "Problema 3" not in state.informe.columnas


def test_without_a_list_the_numbers_read(state):
    state.problemas = []
    datos = problemas.vista(state)
    assert datos["lista"] == ["1", "2", "3"] and datos["lista_dada"] is False


def test_not_asked_for(state):
    state.problemas = None
    with pytest.raises(Rechazo) as e:
        problemas.vista(state)
    assert e.value.status == 404


# --- the export, split by problem ---


def _pdf(tmp_path):
    import pymupdf

    from aurora_exam_splitter.core.pdf_source import PdfSource

    doc = pymupdf.open()
    for i in range(TOTAL):
        doc.new_page().insert_text((72, 72), f"pagina {i}")
    doc.save(tmp_path / "e.pdf")
    doc.close()
    return PdfSource(tmp_path / "e.pdf")


def test_the_export_makes_a_pdf_per_problem(state, tmp_path):
    import io
    import zipfile

    import pymupdf

    from aurora_exam_splitter.web.aplicacion import exportar

    state.pdf = _pdf(tmp_path)
    problemas.elegir(state, 4, ["2", "3"])  # exam 1's second sheet: two problems
    vista = exportar.vista(state)
    assert vista["patron_archivo"] == "<nº>-<problema>.pdf"
    resultado = exportar.confirmar(state)
    assert resultado["num_pdf"] == 4 * 4  # each exam: the statement and 1, 2, 3
    with zipfile.ZipFile(exportar.zip_principal(state)) as z:
        nombres = sorted(z.namelist())
        assert nombres[:4] == ["0001-enunciado.pdf", "0001-p1.pdf", "0001-p2.pdf", "0001-p3.pdf"]

        def textos(nombre):
            return [p.get_text().strip() for p in pymupdf.open(stream=io.BytesIO(z.read(nombre)), filetype="pdf")]

        assert textos("0001-enunciado.pdf") == ["pagina 0", "pagina 1"]  # the cover and its back
        assert textos("0001-p2.pdf") == ["pagina 4", "pagina 5"]
        # problem 3: the two-problem sheet too, then its own sheet
        assert textos("0001-p3.pdf") == ["pagina 4", "pagina 5", "pagina 6", "pagina 7"]
    # The report: a row per exam, a column per problem with its pages, «Sin revisar»
    datos = state.informe
    i = datos.columnas.index
    fila = datos.examenes[0]
    assert fila[i("Enunciado")] == "1–2" and fila[i("Problema 3")] == "5–8" and fila[i("Problema 1")] == "3–4"
    sin_revisar = {f[0]: f[i("Sin revisar")] for f in datos.examenes}
    assert sin_revisar == {1: "", 2: "", 3: "Sin problema", 4: ""}  # the third exam's unread sheet, left amber
    assert datos.examenes[2][i("Otros")] == "23–24"  # ...its pages in «-otros.pdf», never lost
    assert fila[i("Archivo en el ZIP")] == "0001-*.pdf"


def test_a_back_with_its_own_problem_goes_to_its_file():
    from aurora_exam_splitter.web.exportacion import Archivo, Secciones, Zip, por_problemas

    zip_ = Zip("z.zip", [Archivo(0, 8, PurePosixPath("Ana/0001.pdf"))])
    destinos = {0: ("Enunciado",), 2: ("1",), 4: ("5",), 5: ("bonus",), 6: ()}
    hecho = por_problemas(zip_, Secciones(destinos, ["Enunciado", "1", "5", "bonus", "Otros"]))
    assert [(a.ruta.name, a.paginas) for a in hecho.archivos] == [
        ("0001-enunciado.pdf", (0, 1)), ("0001-p1.pdf", (2, 3)), ("0001-p5.pdf", (4,)),
        ("0001-bonus.pdf", (5,)), ("0001-otros.pdf", (6, 7))]


def test_a_problem_whose_pages_were_all_removed_makes_no_file(state, tmp_path):
    from aurora_exam_splitter.web.exportacion import Archivo, Secciones, Zip, por_problemas

    zip_ = Zip("z.zip", [Archivo(0, 8, PurePosixPath("Ana/0001.pdf"))])
    destinos = {0: ("Enunciado",), 2: ("1",), 4: ("2",), 6: ("2",)}
    hecho = por_problemas(zip_, Secciones(destinos, ["Enunciado", "1", "2", "3"], quitadas=frozenset({2, 3})))
    assert [(a.ruta.as_posix(), a.paginas) for a in hecho.archivos] == [
        ("Ana/0001-enunciado.pdf", (0, 1)), ("Ana/0001-p2.pdf", (4, 5, 6, 7))]


class _Limpieza:
    """The cleaning's review as the problems screen reads it."""

    def __init__(self, quitadas):
        self.boundaries = list(CORTES)
        self._quitadas = set(quitadas)

    def removed_pages(self):
        return set(self._quitadas)


def test_pages_the_cleaning_removes_are_not_shown(state):
    """Removed pages leave the screen: a removed sheet is no card (nor a
    page of the magnifier: `quitadas`), a removed statement page no panel
    entry; an answer sheet's back whose front was removed (scanned the other
    way up) stands in for it, «Sin problema» until given one."""
    state.quitar_hojas = True
    state.paginas_blanco = _Limpieza({0, 8, 16, 24, 4, 7, 10})
    datos = problemas.vista(state)
    primero = next(e for e in datos["examenes"] if e["inicio"] == 0)
    assert primero["enunciado"] == [] and datos["paginas_enunciado"] == []
    assert primero["quitadas"] == [0, 4, 7]
    assert [(h["pagina"], h["problemas"], h.get("reverso", False)) for h in primero["hojas"]] == [
        (2, ["1"], False), (5, [], True), (6, ["3"], False)]
    assert primero["hojas"][1]["duda"] == "sin problema"
    assert next(h for h in primero["hojas"] if h["pagina"] == 6)["con_reverso"] is False
    assert "2" in primero["faltan"]
    # The stand-in back takes a problem like a sheet, which the export follows
    problemas.elegir(state, 5, ["2"])
    assert problemas.decidir(state)["paginas"][5] == ["2"]
    assert _hojas(problemas.vista(state), 0)[1]["duda"] is None
    # A removed page takes nothing; an exam's own statement sheet stays out
    with pytest.raises(Rechazo):
        problemas.elegir(state, 4, ["1"])
    with pytest.raises(Rechazo):
        problemas.separar(state, 10, True)


def test_a_statement_back_kept_when_its_front_is_removed_stays_the_statements(state):
    """The cleaning removes a statement page but keeps its back (a mark on
    the blank back of the statement's last sheet): the back goes to the
    statement's file, in either mode, never to «-otros.pdf»."""
    state.quitar_hojas = True
    state.paginas_blanco = _Limpieza({0})
    assert problemas.decidir(state)["paginas"][1] == ["Enunciado"]
    state.problemas, state.enunciado_aparte, state.cajas_problema = None, True, {}
    assert problemas.decidir(state)["paginas"][1] == ["Enunciado"]


def test_cleaning_for_other_splits_removes_nothing_here(state):
    state.quitar_hojas = True
    limpieza = _Limpieza({4})
    limpieza.boundaries = [0, 16]
    state.paginas_blanco = limpieza
    assert [h["pagina"] for h in _hojas(problemas.vista(state), 0)] == [2, 4, 6]


def test_the_statement_apart_reads_nothing(state):
    """«Enunciado aparte»: every answer sheet to «Respuestas», sure (no box
    read, no list); the statement as before; a sheet still movable to the
    statement; no list to change; the export's destinations follow."""
    state.problemas = None
    state.enunciado_aparte = True
    state.cajas_problema = {}
    datos = problemas.vista(state)
    assert datos["modo"] == "enunciado" and datos["lista"] == ["Respuestas"]
    examen = next(e for e in datos["examenes"] if e["inicio"] == 0)
    assert [(e["pagina"], e["destino"]) for e in examen["enunciado"]] == [(0, "Enunciado")]
    assert [(h["pagina"], h["problemas"], h["duda"]) for h in examen["hojas"]] == [
        (2, ["Respuestas"], None), (4, ["Respuestas"], None), (6, ["Respuestas"], None)]
    assert datos["cuentas"] == {"Respuestas": 4}
    problemas.elegir(state, 4, ["Enunciado"])
    assert problemas.decidir(state)["paginas"][4] == ["Enunciado"]
    with pytest.raises(Rechazo):
        problemas.cambiar_lista(state, "1-3")


def test_the_section_level_makes_a_zip_per_part(state, tmp_path):
    """Exportar's «Sección»: unused at first (one ZIP, the parts only in
    the file names); first with a «›» after it, a ZIP per part, each with
    the whole tree but only that part's PDFs; after the numbers, a folder."""
    from aurora_exam_splitter.web.aplicacion import exportar

    state.pdf = _pdf(tmp_path)
    vista = exportar.vista(state)
    assert "seccion" in vista["estructura"]["sin_usar"] and vista["niveles"]["seccion"]["titulo"] == "Sección"
    assert len(vista["zips"]) == 1
    vista = exportar.vista(state, {"orden": ["seccion"], "sin_usar": [], "corte": 1})
    assert [z["nombre"] for z in vista["zips"]] == [
        "aurora_enunciado.zip", "aurora_p1.zip", "aurora_p2.zip", "aurora_p3.zip", "aurora_otros.zip"]
    exportar.confirmar(state, {"orden": ["seccion"], "sin_usar": [], "corte": 1})
    fila = state.informe.examenes[0]
    i = state.informe.columnas.index
    assert fila[i("ZIP")].startswith("aurora_enunciado.zip, aurora_p1.zip")
    assert fila[i("Archivo en el ZIP")] == "*/0001-*.pdf"


def test_the_statement_by_look_is_found_within_each_model(state, monkeypatch):
    """Without the originals, the statement's second sheet is found by look
    (its front alike in nearly every exam) -- within each model the models
    screen decided: three exams of one model with that sheet and one of
    another without it make 3 of 4 together (too few), but all 3 of theirs."""
    from aurora_exam_splitter.core.blank_pages import position_kind
    from aurora_exam_splitter.web import pipeline

    rng = np.random.default_rng(2)
    hoja = rng.standard_normal(100)
    for inicio in CORTES[:3]:
        state.huellas_portada[inicio + 2], state.huellas_giradas[inicio + 2] = _aspecto(rng, hoja)
    assert pipeline.enunciado_por_aspecto(state, CORTES) == {}
    assert [e["pagina"] for e in next(e for e in problemas.vista(state)["examenes"] if e["inicio"] == 0)[
        "enunciado"]] == [0]
    modelos = {0: "Modelo A", 8: "Modelo A", 16: "Modelo A", 24: "Modelo B"}
    monkeypatch.setattr(pipeline, "modelos_por_examen", lambda _state, _cortes: modelos)
    frentes = pipeline.enunciado_por_aspecto(state, CORTES)
    assert frentes == {p: position_kind(1, "Modelo A") for p in (2, 10, 18)}
    datos = problemas.vista(state)
    assert [e["pagina"] for e in next(e for e in datos["examenes"] if e["inicio"] == 0)["enunciado"]] == [0, 2]
    assert [e["pagina"] for e in next(e for e in datos["examenes"] if e["inicio"] == 24)["enunciado"]] == [24]
    assert "Enunciado, página 3 (Modelo A)" in [c["nombre"] for c in datos["paginas_enunciado"]]
