import math

import pytest

from aurora_exam_splitter.core.ids import (
    clean_moodle_student_id,
    extract_moodle_participant_id,
    sanitize_filename,
)


def test_sanitize_filename_strips_invalid_chars():
    assert sanitize_filename('Mario "Super" / Bros: Test?') == "Mario Super  Bros Test"


@pytest.mark.parametrize("valor, esperado", [
    ("202699002@alumnos.universidad.es", "202699002"),  # Moodle's ID column polluted with the email
    ("202699001", "202699001"),
    # No numeric id recoverable: stays a non-numeric string that won't
    # match any roster id.
    ("a.volta@alumnos.universidad.es", "a.volta"),
    (math.nan, ""),
])
def test_clean_moodle_student_id(valor, esperado):
    assert clean_moodle_student_id(valor) == esperado


@pytest.mark.parametrize("valor", ["Participant 9990001", "Participante_9990001"])  # English / Spanish exports
def test_extract_moodle_participant_id(valor):
    assert extract_moodle_participant_id(valor) == "9990001"
