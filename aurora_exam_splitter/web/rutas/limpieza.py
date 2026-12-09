"""The cleaning screen: the review of statement pages and blank faces for
the current splits, its choices, and contrast-stretched pages."""

import functools
import io
from typing import Any

from flask import Blueprint, request, send_file

from ...core.blank_pages import BlankPages
from .comun import (
    error,
    estado,
    guardar_deshacer,
    instantanea,
    pagina_del_pdf,
    recordar_enunciado,
    respuesta_paginas_blanco,
    revision_paginas_blanco,
)

bp = Blueprint("limpieza", __name__)


@bp.get("/api/paginas-blanco")
def paginas_blanco():
    """The blank-pages review screen (only with an option enabled on
    upload): statement page kinds and, per exam, the answer-sheet faces
    offered for removal -- blank and doubtful only."""
    return respuesta_paginas_blanco()


def cambio_de_limpieza(recordar: bool = False):
    """A change on the cleaning screen: `cambio(revision, cuerpo)` on the
    review for the current splits, undoable; a bad request (TypeError,
    ValueError) answers its message. `recordar`: a statement choice, which
    the session remembers for the next PDF (comun.recordar_enunciado)."""

    def decorador(cambio):
        @functools.wraps(cambio)
        def ruta():
            revision = revision_paginas_blanco()
            if revision is None:
                return error("No se han pedido quitar páginas en blanco.", 404)
            antes = instantanea()
            try:
                cambio(revision, request.get_json(silent=True) or {})
            except (TypeError, ValueError) as exc:
                return error(str(exc))
            if recordar:
                recordar_enunciado(revision)
            return respuesta_paginas_blanco(guardar_deshacer(antes))

        return ruta

    return decorador


@bp.post("/api/paginas-blanco/pagina")
@cambio_de_limpieza()
def paginas_blanco_pagina(revision: BlankPages, cuerpo: Any) -> None:
    revision.set_page(int(cuerpo.get("pagina")), bool(cuerpo.get("quitar")))


@bp.post("/api/paginas-blanco/paginas")
@cambio_de_limpieza()
def paginas_blanco_paginas(revision: BlankPages, cuerpo: Any) -> None:
    """Several pages at once (the cleaning screen's "Quitar todas" /
    "Mantener todas": a pack of doubtful statement pages, or every
    doubtful answer face): {paginas: [...], quitar: bool}. Decided, like a
    click on each (BlankPages.set_pages)."""
    revision.set_pages([int(p) for p in cuerpo.get("paginas") or []], bool(cuerpo.get("quitar")))


@bp.post("/api/paginas-blanco/tipo")
@cambio_de_limpieza(recordar=True)
def paginas_blanco_tipo(revision: BlankPages, cuerpo: Any) -> None:
    # Any kind the review offers: the built-in ones (PageKind) or one
    # per original page (blank_pages.original_kind); set_kind checks.
    revision.set_kind(str(cuerpo.get("tipo")), bool(cuerpo.get("quitar")))


@bp.post("/api/paginas-blanco/ninguna")
@cambio_de_limpieza(recordar=True)
def paginas_blanco_ninguna(revision: BlankPages, cuerpo: Any) -> None:
    revision.remove_none()


@bp.post("/api/paginas-blanco/propuesta")
@cambio_de_limpieza(recordar=True)
def paginas_blanco_propuesta(revision: BlankPages, cuerpo: Any) -> None:
    revision.restore()


@bp.get("/api/pagina-contraste/<int:pagina>")
@pagina_del_pdf
def pagina_contraste(pagina: int):
    """A page in grey with its contrast stretched (the blank-pages
    screen: faint pencil looks blank otherwise). `?dpi=` 40-110: small
    for the cards, large for the magnifier."""
    state = estado()
    assert state.pdf is not None  # @pagina_del_pdf
    try:
        dpi = int(request.args.get("dpi", 80))
    except ValueError:
        return error("Resolución no válida.")
    if not (40 <= dpi <= 110):
        return error("Resolución no válida.")
    return send_file(io.BytesIO(state.pdf.contrast_image(pagina, dpi=dpi)), mimetype="image/png")
