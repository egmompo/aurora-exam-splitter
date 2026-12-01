"""Reads the Moodle export: maps id_alumno -> id_moodle (participant id),
and separately id_alumno -> full name (for warnings that need to show a
Moodle-only student who never appears in the student-order roster by name,
not by a bare ID that's meaningless to a human reviewer).
"""

import pandas as pd

from .ids import clean_moodle_student_id, extract_moodle_participant_id
from .spreadsheet import read_table


def read_moodle_map(path) -> tuple[dict[str, str], dict[str, str]]:
    """Column 1: 'Participant(e) <id_moodle>' | Column 2: full name |
    Column 3: student ID (sometimes polluted with '<id>@<domain>', cleaned
    in ids.py). Returns (id_alumno -> id_moodle, id_alumno -> full name).
    """
    df = read_table(path)
    mapa: dict[str, str] = {}
    nombres: dict[str, str] = {}
    for _, fila in df.iterrows():
        val_moodle = fila.iloc[0]
        val_nombre = fila.iloc[1]
        val_id_alumno = fila.iloc[2]

        id_alumno = clean_moodle_student_id(val_id_alumno)
        id_moodle = extract_moodle_participant_id(val_moodle)

        if id_alumno and id_moodle:
            mapa[id_alumno] = id_moodle
            if not pd.isna(val_nombre) and str(val_nombre).strip():
                nombres[id_alumno] = str(val_nombre).strip()
    return mapa, nombres
