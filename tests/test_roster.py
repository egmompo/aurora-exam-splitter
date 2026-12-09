"""The student records (core/roster.py): one per student, joined across
Moodle's tables by ID, blank where no table says."""

from aurora_exam_splitter.core.groups import Course
from aurora_exam_splitter.core.roster import Student, students_from_tables


def test_con_las_dos_tablas_cada_estudiante_lleva_lo_de_ambas():
    curso = Course(names={"1": "Marie Curie", "2": "Niels Bohr", "9": "Otto Hahn"}, groups={"1": "A", "9": "B"})
    alumnos = students_from_tables({"1": "m1", "2": "m2"}, {"1": "Marie Curie", "2": "Niels Bohr"}, curso)
    # The assignment's students are the candidates; the course table adds their groups.
    assert alumnos == [Student("1", "Marie Curie", id_moodle="m1", grupo="A"),
                       Student("2", "Niels Bohr", id_moodle="m2", grupo=None)]


def test_solo_la_tabla_de_grupos():
    curso = Course(names={"2": "Niels Bohr", "1": "Enrico Fermi"}, groups={"1": "C"})
    assert students_from_tables({}, {}, curso) == [Student("1", "Enrico Fermi", grupo="C"), Student("2", "Niels Bohr")]


def test_sin_tablas_nadie():
    assert students_from_tables({}, {}) == []
