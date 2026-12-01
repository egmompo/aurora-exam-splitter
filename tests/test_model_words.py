"""core/model_words.py: each exam's model from the words on its cover --
one test per case of the rule (core/model_words.py), on made-up cover
text."""

from aurora_exam_splitter.core.boundary_detector import OcrLine
from aurora_exam_splitter.core.model_words import OTHER, pages_with, read_models

CAJA = (0.1, 0.05, 0.9, 0.1)


def _portadas(*titulos):
    """Covers on pages 0, 2, 4... each with its title and a constant line."""
    return {2 * i: [OcrLine("UNIVERSIDAD DE EJEMPLO", CAJA), OcrLine(t, CAJA)]
            for i, t in enumerate(titulos)}


def _modelos(lineas, palabras=()):
    return {p: r.model for p, r in read_models(lineas, sorted(lineas), palabras).items()}


AB = _portadas("Cálculo. Modelo A", "Cálculo. Modelo B", "Cálculo. Modelo B", "Cálculo. Modelo A")
FP = _portadas("EXAMEN FINAL de Cálculo", "EXAMEN PARCIAL de Cálculo", "EXAMEN PARCIAL de Cálculo",
               "EXAMEN FINAL de Cálculo")


def test_without_words_modelo_and_a_letter_is_read_on_its_own():
    assert _modelos(AB) == {0: "Modelo A", 2: "Modelo B", 4: "Modelo B", 6: "Modelo A"}


def test_case_1_a_word_on_every_cover_is_a_label():
    assert _modelos(AB, ["MODELO"]) == {0: "MODELO A", 2: "MODELO B", 4: "MODELO B", 6: "MODELO A"}


def test_case_2_phrases_on_some_covers_are_names():
    assert _modelos(AB, ["MODELO A", "MODELO B"]) == {0: "MODELO A", 2: "MODELO B", 4: "MODELO B", 6: "MODELO A"}


def test_case_3_examen_is_a_label_and_the_next_word_the_model():
    assert _modelos(FP, ["EXAMEN"]) == {0: "EXAMEN FINAL", 2: "EXAMEN PARCIAL", 4: "EXAMEN PARCIAL",
                                         6: "EXAMEN FINAL"}


def test_case_3_with_the_model_elsewhere_in_the_title_gives_no_models():
    lineas = _portadas("EXAMEN DE CÁLCULO - FINAL", "EXAMEN DE CÁLCULO - PARCIAL",
                       "EXAMEN DE CÁLCULO - PARCIAL", "EXAMEN DE CÁLCULO - FINAL")
    assert _modelos(lineas, ["EXAMEN"]) == {}  # "DE" on every cover: one model, nothing to tell apart


def test_case_4_phrases():
    assert _modelos(FP, ["examen final", "examen parcial"]) == {0: "EXAMEN FINAL", 2: "EXAMEN PARCIAL",
                                                                4: "EXAMEN PARCIAL", 6: "EXAMEN FINAL"}


def test_case_5_names_ignoring_case_and_accents_as_whole_words():
    lineas = _portadas("Examen FINAL", "examen párcial", "EXAMEN PARCIAL", "Examen FINALES")
    assert _modelos(lineas, ["FINAL", "PARCIAL"]) == {0: "FINAL", 2: "PARCIAL", 4: "PARCIAL", 6: None}


def test_case_5_a_cover_with_both_words_is_unread():
    lineas = _portadas("EXAMEN FINAL", "EXAMEN PARCIAL (nota final)", "EXAMEN PARCIAL", "EXAMEN FINAL",
                       "EXAMEN PARCIAL")
    assert _modelos(lineas, ["FINAL", "PARCIAL"])[2] is None


def test_case_6_one_word_the_rest_are_another_model():
    assert _modelos(FP, ["FINAL"]) == {0: "FINAL", 2: OTHER, 4: OTHER, 6: "FINAL"}


def test_a_letter_read_once_is_a_misreading_not_a_model():
    lineas = _portadas("Modelo A", "Modelo B", "Modelo 8", "Modelo B", "Modelo A")
    assert _modelos(lineas) == {0: "Modelo A", 2: "Modelo B", 4: None, 6: "Modelo B", 8: "Modelo A"}


def test_one_model_or_none_is_nothing_to_tell_apart():
    assert _modelos(_portadas("Modelo A", "Modelo A", "Modelo A")) == {}
    assert _modelos(_portadas("Cálculo", "Cálculo")) == {}


def test_the_reading_says_where_on_the_page():
    lecturas = read_models(AB, sorted(AB))
    assert lecturas[0].box == CAJA


def test_pages_with_a_word():
    assert pages_with(FP, "parcial") == [2, 4]
    assert pages_with(FP, "") == []
