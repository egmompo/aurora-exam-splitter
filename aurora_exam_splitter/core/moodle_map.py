"""Reads the Moodle export: maps id_alumno -> id_moodle (participant id),
and separately id_alumno -> full name: the candidates for name reading
(roster.students_from_tables), and what the screens and the special
cases show instead of a bare ID.
"""

import pandas as pd

from .ids import clean_moodle_student_id, extract_moodle_participant_id
from .spreadsheet import find_column, read_table

# Its columns, by header (Spanish or English Moodle), else by position.
_COLUMNAS_PARTICIPANTE = ("identificador", "identifier")
_COLUMNAS_NOMBRE = ("nombre completo", "full name")
_COLUMNAS_ID = ("numero de id", "id number")


def read_moodle_map(path) -> tuple[dict[str, str], dict[str, str]]:
    """Moodle's grading worksheet: 'Participant(e) <id_moodle>', the full
    name, and the student ID ("Número de ID": the university email at some
    sites, cleaned to what's left of the @ in ids.py). Columns found by
    their header; an export whose headers aren't recognised is read by
    position (first, second, third), as Moodle orders them. Returns
    (id_alumno -> id_moodle, id_alumno -> full name).
    """
    df = read_table(path)

    def columna(nombres: tuple[str, ...], posicion: int) -> int:
        encontrada = find_column(df, nombres)
        return posicion if encontrada is None else encontrada

    col_moodle = columna(_COLUMNAS_PARTICIPANTE, 0)
    col_nombre = columna(_COLUMNAS_NOMBRE, 1)
    col_id = columna(_COLUMNAS_ID, 2)
    mapa: dict[str, str] = {}
    nombres: dict[str, str] = {}
    for _, fila in df.iterrows():
        val_nombre = fila.iloc[col_nombre]
        id_alumno = clean_moodle_student_id(fila.iloc[col_id])
        id_moodle = extract_moodle_participant_id(fila.iloc[col_moodle])
        if id_alumno and id_moodle:
            mapa[id_alumno] = id_moodle
            if not pd.isna(val_nombre) and str(val_nombre).strip():
                nombres[id_alumno] = str(val_nombre).strip()
    return mapa, nombres
