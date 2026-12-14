"""The models screen's routes (web/aplicacion/modelos.py does the work)."""

from flask import Blueprint, request

from ..aplicacion import modelos as accion
from .comun import estado, ok

bp = Blueprint("modelos", __name__)


@bp.get("/api/modelos")
def obtener_modelos():
    return ok(accion.modelos(estado()))


@bp.post("/api/modelos/elegir")
def elegir_modelo():
    datos = request.get_json(silent=True) or {}
    return ok(accion.elegir(estado(), datos.get("pagina"), datos.get("modelo")))
