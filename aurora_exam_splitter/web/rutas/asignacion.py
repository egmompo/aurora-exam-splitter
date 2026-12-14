"""The students screen's routes (web/aplicacion/asignacion.py does the work)."""

from flask import Blueprint, request

from ...core.name_zone import HEADER_FRACTION
from ..aplicacion import asignacion as accion
from .comun import estado, ok, png

bp = Blueprint("asignacion", __name__)


@bp.post("/api/plan/reasignar")
def reasignar():
    cuerpo = request.get_json(silent=True) or {}
    return ok(accion.reasignar(estado(), cuerpo.get("pagina"), cuerpo.get("id_alumno")))


@bp.get("/api/encabezado/<int:pagina>")
def encabezado(pagina: int):
    """`?x0=&x1=`: the sides to keep; `?alto=`: how much of the top
    (aplicacion.asignacion.encabezado)."""
    a = request.args
    return png(accion.encabezado(estado(), pagina, a.get("x0", 0.0), a.get("x1", 1.0),
                                 a.get("alto", HEADER_FRACTION)))


@bp.get("/api/zonas-vacias")
def zonas_vacias():
    """`?zona=x0,y0,x1,y1`, page fractions."""
    return ok({"vacias": accion.zonas_vacias(estado(), request.args.get("zona", ""))})
