"""The export's report (web/informe.py): one row per exam, the students
without an exam, and the .xlsx -- tested without Flask."""

from openpyxl import load_workbook

from aurora_exam_splitter.core.roster import Student
from aurora_exam_splitter.core.split_plan import NoReading, Proposal, SplitPlan
from aurora_exam_splitter.web.informe import COLUMNAS_EXAMENES, escribir_xlsx, informe, lista_compacta, por_archivo

ALUMNOS = [Student("007", "Marie Curie", id_moodle="m7", grupo="A"), Student("2", "Niels Bohr", id_moodle="m2"),
           Student("3", "Enrico Fermi")]


class _Lectura:
    """Exam at 0: Curie, sure; at 4: Bohr, doubtful; at 8: nobody."""

    zone = None

    def propose(self, boundaries, total_pages):
        return Proposal(assignments={0: "007", 4: "2", 8: None}, doubtful={4})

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


def test_lista_compacta():
    assert lista_compacta([12, 3, 5, 6, 7]) == "3, 5–7, 12"
    assert lista_compacta([]) == ""


def test_las_paginas_con_los_numeros_de_su_archivo():
    # Two scanned files, the second starting at page 6 of the joined PDF.
    assert por_archivo([4, 5, 6, 7], [("a.pdf", 0), ("b.pdf", 6)]) == {"a.pdf": [5, 6], "b.pdf": [1, 2]}


def _informe():
    plan = SplitPlan(total_pages=12, boundaries=[0, 4, 8], roster=ALUMNOS, proposer=_Lectura())
    destinos = {0: ("aurora_salida.zip", "Marie Curie_m7_assignsubmission_file/007.pdf"),
                8: ("aurora_casos_especiales.zip", "00-sin-estudiante_pagina-9.pdf")}
    return informe(plan, [("a.pdf", 0), ("b.pdf", 6)], {1, 2, 7}, {0: "Modelo A", 4: "Modelo B"}, destinos,
                   con_nombres=True)


def test_una_fila_por_examen():
    filas = {f[0]: dict(zip(COLUMNAS_EXAMENES, f, strict=True)) for f in _informe().examenes}
    assert filas[1]["Estudiante"] == "Marie Curie" and filas[1]["ID"] == "007" and filas[1]["Grupo"] == "A"
    assert filas[1]["Páginas quitadas del PDF"] == "a.pdf: 2–3" and filas[1]["Páginas en el PDF"] == 2
    assert filas[1]["Asignación"] == "Leído" and filas[1]["ZIP"] == "aurora_salida.zip"
    # Exam 2 spans the cut between the two files.
    assert filas[2]["Origen"] == "a.pdf, 5–6; b.pdf, 1–2" and filas[2]["Páginas quitadas del PDF"] == "b.pdf: 2"
    assert filas[2]["Asignación"] == "Leído con duda, sin revisar" and filas[2]["ZIP"] == ""
    assert filas[3]["Estudiante"] == "" and filas[3]["ZIP"] == "aurora_casos_especiales.zip"


def test_el_xlsx(tmp_path):
    libro = load_workbook(escribir_xlsx(_informe(), tmp_path / "informe.xlsx"))
    assert libro.sheetnames == ["Exámenes", "Sin examen"]
    examenes = list(libro["Exámenes"].values)
    assert examenes[1][2] == "007"  # an ID keeps its zeros: text
    assert list(libro["Sin examen"].values) == [("Estudiante", "ID"), ("Enrico Fermi", "3")]  # blank columns out


def test_sin_nombres_sin_hoja_de_estudiantes(tmp_path):
    plan = SplitPlan(total_pages=8, boundaries=[0, 4], roster=[], proposer=NoReading())
    datos = informe(plan, [("a.pdf", 0)], set(), {}, {0: ("aurora_examenes.zip", "0001.pdf")}, con_nombres=False)
    libro = load_workbook(escribir_xlsx(datos, tmp_path / "informe.xlsx"))
    assert libro.sheetnames == ["Exámenes"]
    assert list(libro["Exámenes"].values)[0] == ("Nº", "Origen", "Páginas en el PDF", "ZIP", "Archivo en el ZIP")


def test_el_nombre_de_una_pagina_en_su_archivo():
    from aurora_exam_splitter.web.informe import nombre_de_pagina

    assert nombre_de_pagina(8, [("a.pdf", 0)]) == "pagina-9"
    assert nombre_de_pagina(8, [("a.pdf", 0), ("examenes102.pdf", 6)]) == "examenes102-pagina-3"
