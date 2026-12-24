"""Pages turned the right way up for the CURRENT splits
(web.pipeline.orientar_para_cortes / orientar): a split edit or an undo
turns them again, both ways."""

import numpy as np

from aurora_exam_splitter.web import pipeline


class _Pdf:
    """Just what the orientation touches: turning a page, its header's ink."""

    def recall(self, what, page_index, compute):
        return compute()

    def __init__(self, paginas: int):
        self.page_count = paginas
        self.giradas: set[int] = set()

    def turn_upside_down(self, p: int) -> None:
        self.giradas ^= {p}

    def horizontal_ink_extent(self, p: int, zona) -> tuple[float, float]:
        return (0.1, 0.9)


def test_the_turns_follow_the_splits_and_turn_back(monkeypatch):
    # Stand-in rules: page 3 is upside down when page 2 is a cover (it's
    # then a cover back), page 6 whatever the splits.
    monkeypatch.setattr(pipeline, "upside_down_cover_backs", lambda cortes, total, d: [3] if 2 in cortes else [])
    monkeypatch.setattr(pipeline, "upside_down_sheets", lambda cortes, total, d: [6])
    pdf = _Pdf(8)
    marca = np.zeros((4, 4), np.uint8)
    marca[0, 0] = 255
    oscuridades = {p: pipeline.comprimir(marca) for p in range(8)}
    miniaturas = {3: b"png", 6: b"png", 5: b"png"}
    extensiones: dict = {}

    giradas = pipeline.orientar_para_cortes(pdf, [0, 2], oscuridades, set(), miniaturas, extensiones)
    assert giradas == {3, 6} and pdf.giradas == {3, 6}
    assert pipeline.descomprimir(oscuridades[3])[-1, -1] == 255  # its measure turned too
    assert miniaturas == {5: b"png"} and extensiones == {6: (0.1, 0.9)}  # odd pages have none

    # The split at page 2 removed: page 3 back as scanned, page 6 left alone.
    giradas = pipeline.orientar_para_cortes(pdf, [0], oscuridades, giradas, miniaturas, extensiones)
    assert giradas == {6} and pdf.giradas == {6}
    assert pipeline.descomprimir(oscuridades[3])[0, 0] == 255

    # The same splits again: nothing moves.
    assert pipeline.orientar_para_cortes(pdf, [0], oscuridades, giradas, miniaturas, extensiones) == {6}
    assert pdf.giradas == {6} and pipeline.descomprimir(oscuridades[6])[-1, -1] == 255
