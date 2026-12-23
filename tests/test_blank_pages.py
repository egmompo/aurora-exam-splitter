"""Blank pages (core/blank_pages.py) on synthetic darkness arrays: page
kinds, the measure (template, alignment, thin strokes), and the review's
choices. The real-data counts are checked in test_integration_full_pipeline.py;
the thresholds were measured on real exam stacks."""

import numpy as np
import pytest

from aurora_exam_splitter.core.blank_pages import (
    BLANK_SCORE,
    WRITTEN_SCORE,
    BlankPages,
    MarkClass,
    PageKind,
    mark_class,
    page_kinds,
    page_kinds_by_print,
    score_kind,
)

ALTO, ANCHO = 600, 420  # a page at blank_pages.DPI, roughly


def _pagina(dx=0, dy=0, impreso=True, trazos=()):
    """A darkness array: a printed template (text-like bars) shifted by
    (dx, dy), plus thin strokes (y, x0, x1, darkness) on the free area."""
    d = np.zeros((ALTO, ANCHO), np.uint8)
    if impreso:
        for y in range(60, 300, 24):
            d[y + dy:y + dy + 4, 40 + dx:380 + dx] = 200
    for y, x0, x1, oscuro in trazos:
        d[y, x0:x1] = oscuro
    return d


def test_page_kinds_by_position_in_each_exam():
    assert page_kinds([0, 6], 10) == {
        0: PageKind.COVER, 1: PageKind.COVER_BACK, 2: PageKind.SHEET_FRONT, 3: PageKind.SHEET_BACK,
        4: PageKind.SHEET_FRONT, 5: PageKind.SHEET_BACK,
        6: PageKind.COVER, 7: PageKind.COVER_BACK, 8: PageKind.SHEET_FRONT, 9: PageKind.SHEET_BACK,
    }


def test_mark_classes():
    assert mark_class(0) == MarkClass.BLANK
    assert mark_class(BLANK_SCORE) == MarkClass.DOUBTFUL
    assert mark_class(WRITTEN_SCORE) == MarkClass.WRITTEN


def test_printed_pages_shifted_by_the_scanner_are_blank():
    paginas = {p: _pagina(dx=d, dy=-d) for p, d in enumerate((0, 3, -4, 5, 2, -2))}
    assert all(s < BLANK_SCORE for s in score_kind(paginas).values())


def test_a_thin_faint_stroke_is_not_blank_but_one_line_isnt_written_either():
    # One line of pencil (grey, a pixel high) on an otherwise clean printed
    # page: a short note -- doubtful, kept for the user to look at.
    paginas = {p: _pagina(dx=p % 3) for p in range(6)}
    paginas[9] = _pagina(trazos=[(400, 60, 220, 70)])
    puntos = score_kind(paginas)
    assert mark_class(puntos[9]) == MarkClass.DOUBTFUL
    assert all(mark_class(puntos[p]) == MarkClass.BLANK for p in range(6))


def test_a_written_page_is_written():
    paginas = {p: _pagina() for p in range(5)}
    paginas[7] = _pagina(trazos=[(y, 40, 380, 150) for y in range(320, 560, 12)])
    assert mark_class(score_kind(paginas)[7]) == MarkClass.WRITTEN


def test_marks_next_to_the_print_dont_count():
    # Misalignment noise lives next to print: a page darker right beside the
    # template's bars is not marked (that area is excluded).
    paginas = {p: _pagina() for p in range(5)}
    junto = _pagina()
    junto[64:66, 40:380] = 200  # right under the first bar
    paginas[8] = junto
    assert score_kind(paginas)[8] < BLANK_SCORE


def test_with_too_few_pages_print_counts_as_marks():
    # Two pages can't make a template: printed pages are kept as written,
    # an empty page is still blank.
    puntos = score_kind({0: _pagina(), 1: _pagina(impreso=False)})
    assert mark_class(puntos[0]) == MarkClass.WRITTEN
    assert mark_class(puntos[1]) == MarkClass.BLANK


def test_progress_is_reported_per_page():
    vistos = []
    score_kind({p: _pagina() for p in range(4)}, on_page=lambda: vistos.append(1))
    assert len(vistos) == 4


# ---------------------------------------------------------------------------
# The review: what's offered and the user's choices
# ---------------------------------------------------------------------------

# Two exams of 6 pages: cover (0, 6), cover back (1, 7), sheets 2-5 and 8-11.
CORTES, TOTAL = [0, 6], 12
PUNTOS = {
    1: 0.0, 7: 0.001,  # cover backs: one blank, one doubtful
    2: 0.05, 3: 0.0, 4: 0.05, 5: 0.001,  # sheets: blank back 3, doubtful back 5
    8: 0.0, 9: 0.0, 10: 0.05, 11: 0.05,  # a wholly unused sheet (8, 9)
}


def _revision(statement=True, sheets=True):
    return BlankPages(CORTES, TOTAL, PUNTOS, statement=statement, sheets=sheets)


def test_only_blank_and_doubtful_pages_of_the_enabled_options_are_offered():
    assert [c.page for c in _revision(statement=False).candidates()] == [3, 5, 8, 9]
    assert [c.page for c in _revision(sheets=False).candidates()] == [1, 7]
    assert _revision(statement=False, sheets=False).candidates() == []


def test_blank_pages_go_doubtful_ones_stay_until_the_user_says():
    revision = _revision()
    assert revision.removed_pages() == {1, 3, 8, 9}
    revision.set_page(5, True)
    revision.set_page(3, False)
    assert revision.removed_pages() == {1, 5, 8, 9}
    decididas = {c.page for c in revision.candidates() if c.decided}
    assert decididas == {3, 5}


def test_pages_set_at_once_are_decided_and_a_click_still_changes_them():
    """The cleaning screen's "Quitar todas / Mantener todas": a choice for
    every doubtful page, decided like a click on each (no amber, no
    «Confirmar»); one's own switch still changes it after."""
    revision = _revision()
    revision.set_pages([5, 7], True)
    assert {5, 7} <= revision.removed_pages()
    assert {c.page for c in revision.candidates() if c.decided} == {5, 7}
    revision.set_page(5, False)
    assert 5 not in revision.removed_pages()
    revision.set_pages([5], True)  # a later bulk change overrides the click
    assert 5 in revision.removed_pages()
    revision.restore()
    assert revision.removed_pages() == {1, 3, 8, 9}
    with pytest.raises(ValueError):
        revision.set_pages([10], True)  # a written page


def test_choices_snapshot_puts_every_choice_back():
    revision = _revision()
    copia = revision.choices_snapshot()
    revision.set_page(5, True)
    revision.set_pages([7], True)
    revision.set_kind("portada", True)
    revision.restore_choices(copia)
    assert revision.removed_pages() == {1, 3, 8, 9}
    assert not any(c.decided for c in revision.candidates())


def test_a_written_page_cannot_be_removed():
    with pytest.raises(ValueError):
        _revision().set_page(10, True)


def test_statement_kind_is_suggested_unless_most_have_marks_and_can_be_kept():
    revision = _revision()
    # 1 of 2 cover backs has marks: not more than half -> suggested for removal.
    assert revision.suggested_kind_removal(PageKind.COVER_BACK)
    revision.set_kind(PageKind.COVER_BACK, False)
    assert revision.removed_pages() == {3, 8, 9}
    assert all(c.kind != PageKind.COVER_BACK for c in revision.candidates())

    marcadas = BlankPages(CORTES, TOTAL, {**PUNTOS, 1: 0.01}, statement=True, sheets=False)
    assert not marcadas.suggested_kind_removal(PageKind.COVER_BACK)  # looks like an answer page
    assert marcadas.removed_pages() == set()


def test_remove_none_then_restore_the_proposal():
    revision = _revision()
    revision.set_page(5, True)
    revision.remove_none()
    assert revision.removed_pages() == set()
    assert not revision.kind_removed(PageKind.COVER_BACK)
    revision.restore()
    assert revision.removed_pages() == {1, 3, 8, 9}


def _hoja(frente, escrito_arriba=False):
    """An answer sheet's darkness: a front carries a printed header (logo and
    boxes) in its top band; a back has none -- maybe handwriting up there."""
    d = np.zeros((ALTO, ANCHO), np.uint8)
    if frente:
        d[20:70, 30:90] = 220  # logo
        for y in (25, 45, 65):
            d[y:y + 2, 120:400] = 200  # boxes' lines
    if escrito_arriba:
        for y in range(18, 80, 9):
            d[y, 40:390:3] = 180  # dense handwriting right at the top
    return d


def test_sheet_sides_come_from_the_print_not_the_position():
    # One exam: cover, cover back, then sheets scanned F B F F B F B (the
    # second front came in twice in a row, as on a real stack).
    lados = [True, False, True, True, False, True, False]
    paginas = {0: _pagina(), 1: _pagina(impreso=False)}
    for i, frente in enumerate(lados, start=2):
        paginas[i] = _hoja(frente, escrito_arriba=not frente)
    tipos = page_kinds_by_print([0], len(paginas), paginas.__getitem__)
    assert [tipos[p] == PageKind.SHEET_FRONT for p in range(2, len(paginas))] == lados
    assert tipos[0] == PageKind.COVER and tipos[1] == PageKind.COVER_BACK


def test_without_a_printed_header_the_positions_stay():
    paginas = {p: _pagina(impreso=False) for p in range(8)}
    assert page_kinds_by_print([0], 8, paginas.__getitem__) == page_kinds([0], 8)


def test_covers_are_kept_unless_the_user_removes_them_all():
    revision = _revision()
    assert not revision.covers_removed()
    revision.set_kind(PageKind.COVER, True)  # explicit: covers carry the name and grade
    assert {0, 6} <= revision.removed_pages()
    revision.restore()
    assert not revision.covers_removed() and not {0, 6} & revision.removed_pages()
    with pytest.raises(ValueError):  # the statement option is off: nothing to choose
        _revision(statement=False).set_kind(PageKind.COVER, True)


class _Coincidencia:
    def __init__(self, file, page, copies=()):
        self.file, self.page, self.copies = file, page, copies


def test_kinds_from_the_originals_tell_statement_pages_apart_by_print():
    """With the originals (core/originals.py): each matched page gets the
    kind of the original page it was printed from -- a two-sheet statement
    (pages 1-3), a formula sheet handed in among the answer sheets (page 5)
    -- covers stay covers, and identical prints in two files share a kind."""
    from aurora_exam_splitter.core.blank_pages import (
        back_kind,
        is_statement_kind,
        kinds_with_originals,
        original_kind,
        parse_back_kind,
        parse_original_kind,
        with_statement_kinds,
    )
    from aurora_exam_splitter.web.serializers import nombre_tipo

    base = page_kinds([0, 8], 12)
    coincidencias = {
        0: _Coincidencia("A.pdf", 0), 1: _Coincidencia("A.pdf", 1), 2: _Coincidencia("A.pdf", 2),
        3: _Coincidencia("A.pdf", 3), 5: _Coincidencia("A.pdf", 4, copies=(("Formulas.pdf", 0),)),
        8: _Coincidencia("A.pdf", 0), 9: _Coincidencia("A.pdf", 1),
    }
    tipos = kinds_with_originals(base, [0, 8], coincidencias, ["A.pdf", "Formulas.pdf"])
    assert tipos[0] == tipos[8] == PageKind.COVER
    assert tipos[1] == tipos[9] == original_kind("A.pdf", 1)
    assert tipos[2] == original_kind("A.pdf", 2) and tipos[3] == original_kind("A.pdf", 3)
    # The same print in a model's original and in another file (a formula
    # sheet): named after the one that isn't a model.
    assert tipos[5] == original_kind("Formulas.pdf", 0)
    assert tipos[4] == base[4] and tipos[10] == base[10]  # unmatched: answer sheets as before
    assert parse_original_kind(tipos[2]) == ("A.pdf", 2) and parse_original_kind(PageKind.COVER_BACK) is None

    # The second exam's statement sheet (page 10) printed, its back not
    # (the original has no page for it): the statement's, not an answer back
    con_reverso = with_statement_kinds(
        kinds_with_originals(base, [0, 8], {**coincidencias, 10: _Coincidencia("A.pdf", 2)},
                             ["A.pdf", "Formulas.pdf"]), [0, 8])
    assert con_reverso[11] == back_kind(original_kind("A.pdf", 2))
    assert parse_back_kind(con_reverso[11]) == original_kind("A.pdf", 2)
    assert is_statement_kind(con_reverso[11]) and con_reverso[3] == original_kind("A.pdf", 3)
    assert con_reverso[5] == original_kind("Formulas.pdf", 0)  # a printed back keeps its own
    assert nombre_tipo(con_reverso[11], ["A.pdf"], True) == "Enunciado, reverso de la página 3"

    puntos = dict.fromkeys(range(12), 0.0)
    revision = BlankPages([0, 8], 12, puntos, statement=True, sheets=False, kinds=tipos)
    assert revision.statement_kinds() == [original_kind("A.pdf", 1), original_kind("A.pdf", 2),
                                          original_kind("A.pdf", 3), original_kind("Formulas.pdf", 0)]
    revision.set_kind(original_kind("Formulas.pdf", 0), False)  # a kind per original page can be chosen
    assert not revision.kind_removed(original_kind("Formulas.pdf", 0))


def test_upside_down_answer_sheet_fronts_are_found_by_their_header():
    """A front's printed header at the bottom, turned: upside down. Backs
    (no header) and fronts the right way up: not."""
    from aurora_exam_splitter.core.blank_pages import upside_down_sheets

    paginas = [_pagina(), _pagina(impreso=False)]  # cover, cover back
    for _ in range(6):
        paginas += [_hoja(True), _hoja(False)]
    paginas[6] = paginas[6][::-1, ::-1].copy()  # the third front, upside down
    assert upside_down_sheets([0], len(paginas), paginas.__getitem__) == [6]
    sin_cabecera = [_pagina(), _pagina(impreso=False)] + [_pagina(impreso=False)] * 8
    assert upside_down_sheets([0], len(sin_cabecera), sin_cabecera.__getitem__) == []


def test_upside_down_printed_cover_backs_are_found_by_the_others():
    """A printed cover back whose layout, turned, matches the other exams'
    cover backs: upside down. Unprinted backs: nothing to go by."""
    from aurora_exam_splitter.core.blank_pages import upside_down_cover_backs

    cortes, total = [0, 4, 8, 12], 16
    impreso = _pagina(trazos=[(y, 40, 200, 220) for y in range(320, 560, 6)])  # print down to the bottom left
    paginas = []
    for _ in cortes:
        paginas += [_pagina(), impreso.copy(), _pagina(impreso=False), _pagina(impreso=False)]
    paginas[5] = paginas[5][::-1, ::-1].copy()
    assert upside_down_cover_backs(cortes, total, paginas.__getitem__) == [5]
    blancos = [_pagina(impreso=False)] * total
    assert upside_down_cover_backs(cortes, total, blancos.__getitem__) == []


def test_the_previous_pdfs_statement_choices_carry_over_but_never_the_covers():
    """The next group of the same exam starts from the statement choices
    made on the previous PDF (kinds by name); the covers are asked again."""
    anterior = _revision()
    anterior.set_kind(PageKind.COVER_BACK, False)
    anterior.set_kind(PageKind.COVER, True)
    assert anterior.kind_choices() == {PageKind.COVER_BACK: False}

    siguiente = _revision()
    assert not siguiente.carried_kinds()
    siguiente.carry_kind_choices({**anterior.kind_choices(), "otro-tipo": True})
    assert siguiente.carried_kinds()
    assert not siguiente.kind_removed(PageKind.COVER_BACK)
    assert not siguiente.covers_removed()
    # Back to the proposal: Aurora's suggestion, and no "as before" any more.
    siguiente.restore()
    assert siguiente.kind_removed(PageKind.COVER_BACK)
    assert not siguiente.carried_kinds()


def test_carried_choices_come_back_with_undo():
    revision = _revision()
    revision.carry_kind_choices({PageKind.COVER_BACK: False})
    antes = revision.choices_snapshot()
    revision.restore()
    revision.restore_choices(antes)
    assert revision.carried_kinds() and not revision.kind_removed(PageKind.COVER_BACK)


def test_the_statement_found_by_look_and_its_blank_back_are_statement_kinds():
    """Without the originals, the statement's sheets found by look (their
    fronts, blank_pages.position_kind) are statement kinds, and so are their
    backs (the blank back of the statement's last sheet): never answer
    sheets'. Re-scored with a kind changed, the kinds with the same pages
    keep their scores."""
    from aurora_exam_splitter.core.blank_pages import SHEET_KINDS, back_kind, position_kind, score_pages

    cortes, total = [0, 8], 16
    rng = np.random.default_rng(3)
    paginas = {p: (rng.random((120, 90)) < 0.01).astype(np.uint8) * 200 for p in range(total)}
    frentes = {2: position_kind(1), 10: position_kind(1)}
    tipos, puntos = score_pages(cortes, total, lambda p: paginas[p], statement_fronts=frentes)
    assert tipos[2] == tipos[10] == position_kind(1)
    assert tipos[3] == tipos[11] == back_kind(position_kind(1))
    assert tipos[4] in SHEET_KINDS and tipos[5] in SHEET_KINDS
    contadas = []
    otra = dict(puntos)
    otra[1] = 99.0  # a cover back's score that would be kept were it reused
    tipos2, puntos2 = score_pages(cortes, total, lambda p: contadas.append(p) or paginas[p],
                                  statement_fronts={2: position_kind(1)}, previous=(tipos, otra))
    assert tipos2[10] in SHEET_KINDS and puntos2[1] == 99.0  # the cover backs' kind unchanged: kept
    assert 1 not in contadas and 9 not in contadas
