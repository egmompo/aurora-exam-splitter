"""Exportar's routes (web/aplicacion/exportar.py does the work)."""

from flask import Blueprint, request

from ..aplicacion import exportar as accion
from .comun import descarga, estado, ok

bp = Blueprint("exportar", __name__)


def _estructura():
    return (request.get_json(silent=True) or {}).get("estructura")


@bp.post("/api/vista-descarga")
def vista_descarga():
    """{estructura: {orden, sin_usar, corte}} (none: the default)."""
    return ok(accion.vista(estado(), _estructura()))


@bp.post("/api/confirmar")
def confirmar():
    """{estructura: {orden, sin_usar, corte}} (none: the default)."""
    return ok(accion.confirmar(estado(), _estructura()))


@bp.get("/api/descargar-zip")
def descargar_zip():
    """`?n=`: the main ZIP number n (0 by default)."""
    return descarga(accion.zip_principal(estado(), request.args.get("n", 0)))


@bp.get("/api/descargar-informe")
def descargar_informe():
    return descarga(accion.informe_xlsx(estado()))


@bp.get("/api/descargar-zip-casos-especiales")
def descargar_zip_casos_especiales():
    return descarga(accion.zip_casos_especiales(estado()))


@bp.post("/api/confirmar/limpiar")
def limpiar_confirmacion():
    accion.limpiar(estado())
    return ok()
