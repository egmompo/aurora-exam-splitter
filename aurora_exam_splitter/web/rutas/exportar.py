"""Exportar's routes (web/aplicacion/exportar.py does the work)."""

from flask import Blueprint, request

from ..aplicacion import exportar as accion
from .comun import descarga, estado, ok

bp = Blueprint("exportar", __name__)


@bp.post("/api/confirmar")
def confirmar():
    """{separar_modelo, separar_grupo, un_zip}: by default split both ways,
    one ZIP per part."""
    opciones = request.get_json(silent=True) or {}
    return ok(accion.confirmar(
        estado(),
        separar_modelo=opciones.get("separar_modelo", True) is not False,
        separar_grupo=opciones.get("separar_grupo", True) is not False,
        un_zip=opciones.get("un_zip") is True,
    ))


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
