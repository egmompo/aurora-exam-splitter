"""The cleaning screen: the review of statement pages and blank faces for
the current splits, its choices, and contrast-stretched pages."""

import io

from flask import Blueprint, request, send_file

from .comun import (
    error,
    estado,
    guardar_deshacer,
    instantanea,
    recordar_enunciado,
    requiere_pdf,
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


@bp.post("/api/paginas-blanco/pagina")
def paginas_blanco_pagina():
    revision = revision_paginas_blanco()
    if revision is None:
        return error("No se han pedido quitar páginas en blanco.", 404)
    antes = instantanea()
    cuerpo = request.get_json(silent=True) or {}
    try:
        revision.set_page(int(cuerpo.get("pagina")), bool(cuerpo.get("quitar")))
    except (TypeError, ValueError) as exc:
        return error(str(exc))
    return respuesta_paginas_blanco(guardar_deshacer(antes))


@bp.post("/api/paginas-blanco/paginas")
def paginas_blanco_paginas():
    """Several pages at once (the cleaning screen's "Quitar todas" /
    "Mantener todas": a pack of doubtful statement pages, or every
    doubtful answer face): {paginas:
    [...], quitar: bool}. Not decided: they stay amber
    (BlankPages.set_pages)."""
    revision = revision_paginas_blanco()
    if revision is None:
        return error("No se han pedido quitar páginas en blanco.", 404)
    antes = instantanea()
    cuerpo = request.get_json(silent=True) or {}
    try:
        paginas = [int(p) for p in cuerpo.get("paginas") or []]
        revision.set_pages(paginas, bool(cuerpo.get("quitar")))
    except (TypeError, ValueError) as exc:
        return error(str(exc))
    return respuesta_paginas_blanco(guardar_deshacer(antes))


@bp.post("/api/paginas-blanco/tipo")
def paginas_blanco_tipo():
    revision = revision_paginas_blanco()
    if revision is None:
        return error("No se han pedido quitar páginas en blanco.", 404)
    antes = instantanea()
    cuerpo = request.get_json(silent=True) or {}
    try:
        # Any kind the review offers: the built-in ones (PageKind) or one
        # per original page (blank_pages.original_kind); set_kind checks.
        revision.set_kind(str(cuerpo.get("tipo")), bool(cuerpo.get("quitar")))
    except (TypeError, ValueError) as exc:
        return error(str(exc))
    recordar_enunciado(revision)
    return respuesta_paginas_blanco(guardar_deshacer(antes))


@bp.post("/api/paginas-blanco/ninguna")
def paginas_blanco_ninguna():
    revision = revision_paginas_blanco()
    if revision is None:
        return error("No se han pedido quitar páginas en blanco.", 404)
    antes = instantanea()
    revision.remove_none()
    recordar_enunciado(revision)
    return respuesta_paginas_blanco(guardar_deshacer(antes))


@bp.post("/api/paginas-blanco/propuesta")
def paginas_blanco_propuesta():
    revision = revision_paginas_blanco()
    if revision is None:
        return error("No se han pedido quitar páginas en blanco.", 404)
    antes = instantanea()
    revision.restore()
    recordar_enunciado(revision)
    return respuesta_paginas_blanco(guardar_deshacer(antes))


@bp.get("/api/pagina-contraste/<int:pagina>")
@requiere_pdf
def pagina_contraste(pagina: int):
    """A page in grey with its contrast stretched (the blank-pages
    screen: faint pencil looks blank otherwise). `?dpi=` 40-110: small
    for the cards, large for the magnifier."""
    state = estado()
    assert state.pdf is not None  # @requiere_pdf
    if not (0 <= pagina < state.pdf.page_count):
        return error("Página fuera de rango.", 404)
    try:
        dpi = int(request.args.get("dpi", 80))
    except ValueError:
        return error("Resolución no válida.")
    if not (40 <= dpi <= 110):
        return error("Resolución no válida.")
    return send_file(io.BytesIO(state.pdf.contrast_image(pagina, dpi=dpi)), mimetype="image/png")
