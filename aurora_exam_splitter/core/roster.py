"""The students: every Moodle student is a candidate for each exam, and
the names written on the exams decide who's who (core/name_reader.py).
(An ordered list of students, assigned by position, was removed on
2026-11-25: nobody used it.)"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Student:
    id_alumno: str
    nombre: str
    apellidos: str

    @property
    def nombre_completo(self) -> str:
        # apellidos is empty: Moodle's grading export gives only
        # "Nombre Apellidos" whole.
        return f"{self.nombre} {self.apellidos}".strip()


def students_from_moodle(moodle_names: dict[str, str]) -> list[Student]:
    """Every Moodle student as a Student: the candidates for each exam.
    Moodle's full name can't be split reliably into first name and
    surnames, so it all goes in `nombre`; sorted by it."""
    return [
        Student(id_alumno=id_alumno, nombre=nombre.strip(), apellidos="")
        for id_alumno, nombre in sorted(moodle_names.items(), key=lambda item: item[1].lower())
    ]
