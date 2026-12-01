"""Student/Moodle identifier cleanup shared by moodle_map.py, groups.py and exporter.py."""

import re

import pandas as pd

_INVALID_FOLDER_CHARS = re.compile(r'[\\/*?:"<>|]')


def sanitize_filename(texto) -> str:
    """Strip characters that are invalid in folder/file names on Windows/Mac/Linux."""
    return _INVALID_FOLDER_CHARS.sub("", str(texto)).strip()


def _strip_trailing_zero_decimal(texto: str) -> str:
    sin_signo = texto[1:] if texto.startswith("-") else texto
    if texto.endswith(".0") and sin_signo[:-2].isdigit():
        return texto[:-2]
    return texto


def clean_moodle_student_id(valor) -> str:
    """Clean the Moodle export's student-ID column, which sometimes contains
    '<id>@<university-email-domain>' instead of a bare ID. Strips anything
    from the first '@' onward before applying the usual ID cleanup.
    """
    if pd.isna(valor):
        return ""
    texto = str(valor).strip().split("@", 1)[0]
    return _strip_trailing_zero_decimal(texto)


def extract_moodle_participant_id(valor) -> str:
    """Extract the numeric Moodle participant id from strings like
    'Participant 9990001' / 'Participante_9990001'."""
    texto = str(valor).strip()
    match = re.search(r"\d+", texto)
    return match.group(0) if match else texto
