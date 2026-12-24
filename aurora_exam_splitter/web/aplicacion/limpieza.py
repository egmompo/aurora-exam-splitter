"""The cleaning screen: the review of statement pages and blank faces for the
current splits, its choices, and contrast-stretched pages."""

from collections.abc import Callable

from ...core.blank_pages import BlankPages, PageKind
from ..registro import Tipo
from ..state import AppState
from .comun import (
    Rechazo,
    con_revision,
    guardar_deshacer,
    instantanea,
    pagina_del_pdf,
    recordar_enunciado,
    respuesta_paginas_blanco,
)


def revision(state: AppState) -> dict:
    """The review (only with a cleaning option on): statement page kinds
    and, per exam, the answer-sheet faces offered for removal -- blank and
    doubtful only."""
    return respuesta_paginas_blanco(state)


def _apuntar(state: AppState, revision: BlankPages, previas: tuple[dict, dict]) -> None:
    """The choices that changed, to the record (web/registro.py)."""
    def propuesto(tipo: Tipo, clave) -> bool:
        if tipo == Tipo.PAGINA:
            return revision.proposes_removal(clave)
        return clave != PageKind.COVER and revision.suggested_kind_removal(clave)

    paginas, clases = revision.choices()
    pares: list[tuple[Tipo, dict, dict]] = [(Tipo.PAGINA, previas[0], paginas), (Tipo.CLASE, previas[1], clases)]
    for tipo, antes, ahora in pares:
        for clave in antes.keys() - ahora.keys():
            state.decisiones.quitar(tipo, clave)
        for clave, quitar in ahora.items():
            if antes.get(clave) != quitar:
                state.decisiones.decidir(tipo, clave, quitar, propuesto(tipo, clave))


def _cambio(state: AppState, cambio: Callable[[BlankPages], object], recordar: bool = False) -> dict:
    """A change on the review for the current splits, undoable; a bad
    request (TypeError, ValueError) is refused with its message.
    `recordar`: a statement choice, which the session remembers for the
    next PDF (comun.recordar_enunciado)."""
    actual = con_revision(state)
    antes = instantanea(state)
    previas = actual.choices()
    try:
        cambio(actual)
    except (TypeError, ValueError) as exc:
        raise Rechazo(str(exc)) from exc
    _apuntar(state, actual, previas)
    if recordar:
        recordar_enunciado(state, actual)
    return respuesta_paginas_blanco(state, guardar_deshacer(state, antes))


def marcar_pagina(state: AppState, pagina: object, quitar: object) -> dict:
    return _cambio(state, lambda r: r.set_page(int(pagina), bool(quitar)))  # type: ignore[call-overload]


def marcar_paginas(state: AppState, paginas: object, quitar: object) -> dict:
    """Several pages at once («Quitar todas» / «Mantener todas»: a pack of
    doubtful statement pages, or every doubtful answer face). Decided, like
    a click on each (BlankPages.set_pages)."""
    return _cambio(state, lambda r: r.set_pages([int(p) for p in paginas or []], bool(quitar)))  # type: ignore[attr-defined]


def marcar_tipo(state: AppState, tipo: object, quitar: object) -> dict:
    """A whole kind: a built-in one (PageKind) or one per original page
    (blank_pages.original_kind); set_kind checks it."""
    return _cambio(state, lambda r: r.set_kind(str(tipo), bool(quitar)), recordar=True)


def ninguna(state: AppState) -> dict:
    """«No quitar ninguna»."""
    return _cambio(state, lambda r: r.remove_none(), recordar=True)


def propuesta(state: AppState) -> dict:
    """Back to Aurora's proposal."""
    return _cambio(state, lambda r: r.restore(), recordar=True)


def pagina_contraste(state: AppState, pagina: int, dpi: object = 80) -> bytes:
    """A page in grey with its contrast stretched (faint pencil looks blank
    otherwise), as PNG; `dpi` 40-110: small for the cards, large for the
    magnifier."""
    pdf = pagina_del_pdf(state, pagina)
    try:
        resolucion = int(dpi)  # type: ignore[call-overload]
    except ValueError as exc:
        raise Rechazo("Resolución no válida.") from exc
    if not (40 <= resolucion <= 110):
        raise Rechazo("Resolución no válida.")
    return pdf.contrast_image(pagina, dpi=resolucion)
