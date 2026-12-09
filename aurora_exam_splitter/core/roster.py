"""The students: one record each, from Moodle's tables, blank where no
table says. Every student is a candidate for each exam, and the names
written on the exams decide who's who (core/name_reader.py). (An ordered
list of students, assigned by position, was removed on 2026-11-25: nobody
used it.)"""

from dataclasses import dataclass

from .groups import Course


@dataclass(frozen=True)
class Student:
    """One student, joined by their ID across Moodle's tables."""

    id_alumno: str
    nombre: str  # full name, as Moodle writes it ("Nombre Apellidos"): read as words, order aside
    id_moodle: str | None = None  # the assignment's participant number (its table given)
    grupo: str | None = None  # class group (the course table given, and the student in one)


def students_from_tables(moodle_map: dict[str, str], moodle_names: dict[str, str],
                         course: Course | None = None) -> list[Student]:
    """The candidates for each exam: the assignment's table's students,
    else the course table's (none with neither), sorted by name -- each with
    what the other table knows of them."""
    nombres = moodle_names or (course.names if course else {})
    grupos = course.groups if course else {}
    return [
        Student(id_alumno=id_alumno, nombre=nombre.strip(), id_moodle=moodle_map.get(id_alumno),
                grupo=grupos.get(id_alumno))
        for id_alumno, nombre in sorted(nombres.items(), key=lambda item: item[1].lower())
    ]
