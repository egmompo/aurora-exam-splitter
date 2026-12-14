"""The splits screen's routes (web/aplicacion/cortes.py does the work)."""

from flask import Blueprint, request

from ..aplicacion import cortes as accion
from .comun import estado, ok, png

bp = Blueprint("cortes", __name__)


def _pagina():
    return (request.get_json(silent=True) or {}).get("pagina")


@bp.get("/api/plan")
def obtener_plan():
    return ok(accion.plan(estado()))


@bp.post("/api/plan/anadir-split")
def anadir_split():
    return ok(accion.anadir_corte(estado(), _pagina()))


@bp.post("/api/plan/eliminar-split")
def eliminar_split():
    return ok(accion.quitar_corte(estado(), _pagina()))


@bp.post("/api/plan/confirmar-corte")
def confirmar_corte():
    return ok(accion.confirmar_corte(estado(), _pagina()))


@bp.get("/api/miniatura/<int:pagina>")
def miniatura(pagina: int):
    return png(accion.miniatura(estado(), pagina))


@bp.get("/api/pagina/<int:pagina>")
def pagina_ampliada(pagina: int):
    return png(accion.pagina_ampliada(estado(), pagina))
