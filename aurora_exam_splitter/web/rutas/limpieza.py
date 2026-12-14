"""The cleaning screen's routes (web/aplicacion/limpieza.py does the work)."""

from flask import Blueprint, request

from ..aplicacion import limpieza as accion
from .comun import estado, ok, png

bp = Blueprint("limpieza", __name__)


def _cuerpo() -> dict:
    return request.get_json(silent=True) or {}


@bp.get("/api/paginas-blanco")
def paginas_blanco():
    return ok(accion.revision(estado()))


@bp.post("/api/paginas-blanco/pagina")
def paginas_blanco_pagina():
    c = _cuerpo()
    return ok(accion.marcar_pagina(estado(), c.get("pagina"), c.get("quitar")))


@bp.post("/api/paginas-blanco/paginas")
def paginas_blanco_paginas():
    c = _cuerpo()
    return ok(accion.marcar_paginas(estado(), c.get("paginas"), c.get("quitar")))


@bp.post("/api/paginas-blanco/tipo")
def paginas_blanco_tipo():
    c = _cuerpo()
    return ok(accion.marcar_tipo(estado(), c.get("tipo"), c.get("quitar")))


@bp.post("/api/paginas-blanco/ninguna")
def paginas_blanco_ninguna():
    return ok(accion.ninguna(estado()))


@bp.post("/api/paginas-blanco/propuesta")
def paginas_blanco_propuesta():
    return ok(accion.propuesta(estado()))


@bp.get("/api/pagina-contraste/<int:pagina>")
def pagina_contraste(pagina: int):
    """`?dpi=` 40-110."""
    return png(accion.pagina_contraste(estado(), pagina, request.args.get("dpi", 80)))
