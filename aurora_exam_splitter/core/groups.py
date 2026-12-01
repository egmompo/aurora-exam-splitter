"""Reads Moodle's course table (optional upload: the course's
participants export, "Tabla de grupos"): each student's name and class
group. Without the assignment's table it is the list of candidates for
name reading (the PDFs then go into a folder per group, named after the
student); with it, the groups give one ZIP per group (and per model).
Columns found by their header, Spanish or English Moodle ("Nombre" /
"First name", "Apellido(s)" / "Last name", "Número de ID" / "ID number",
"Grupos" / "Groups"); several groups in one cell are comma-separated
("GRADO-1-G - Anual, Matriculados Sin Grupo de Clase"). Joined to the
assignment's table by the student ID, cleaned the same way
(ids.clean_moodle_student_id).
"""

import unicodedata
from collections import Counter
from dataclasses import dataclass, field

import pandas as pd

from .ids import clean_moodle_student_id
from .spreadsheet import read_table

_COLUMNAS_ID = ("numero de id", "id number")
_COLUMNAS_GRUPOS = ("grupos", "groups")
_COLUMNAS_NOMBRE = ("nombre", "first name")
_COLUMNAS_APELLIDOS = ("apellido(s)", "apellidos", "last name", "surname")


@dataclass(frozen=True)
class Course:
    names: dict[str, str] = field(default_factory=dict)  # id_alumno -> "Nombre Apellidos"
    groups: dict[str, str] = field(default_factory=dict)  # id_alumno -> class group (only those in one)


def _normalizar(texto) -> str:
    sin_tildes = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode()
    return " ".join(sin_tildes.lower().split())


def _texto(valor) -> str:
    return "" if pd.isna(valor) else str(valor).strip()


def read_course(path) -> Course:
    """Every student with an ID: their full name, and their class group --
    a student in several groups gets the largest one (the class; side
    groups like "Matriculados Sin Grupo de Clase" are small), ties by
    name; a student in none has no group. Raises ValueError without an ID
    column, or with neither the name columns nor the groups column."""
    df = read_table(path)
    cabeceras = [_normalizar(c) for c in df.columns]

    def columna(nombres):
        return next((i for i, c in enumerate(cabeceras) if c in nombres), None)

    col_id, col_grupos = columna(_COLUMNAS_ID), columna(_COLUMNAS_GRUPOS)
    col_nombre, col_apellidos = columna(_COLUMNAS_NOMBRE), columna(_COLUMNAS_APELLIDOS)
    if col_id is None or (col_grupos is None and col_nombre is None):
        raise ValueError("no tiene las columnas «Nombre», «Número de ID» y «Grupos» "
                         "de la exportación de participantes de Moodle")
    nombres: dict[str, str] = {}
    por_alumno: dict[str, list[str]] = {}
    for _, fila in df.iterrows():
        id_alumno = clean_moodle_student_id(fila.iloc[col_id])
        if not id_alumno:
            continue
        partes = [_texto(fila.iloc[c]) for c in (col_nombre, col_apellidos) if c is not None]
        if nombre := " ".join(p for p in partes if p):
            nombres[id_alumno] = nombre
        if col_grupos is not None and (celda := _texto(fila.iloc[col_grupos])):
            if grupos := [g.strip() for g in celda.split(",") if g.strip()]:
                por_alumno[id_alumno] = grupos
    tamano = Counter(g for grupos in por_alumno.values() for g in grupos)
    return Course(
        names=nombres,
        groups={i: max(grupos, key=lambda g: (tamano[g], g)) for i, grupos in por_alumno.items()},
    )
