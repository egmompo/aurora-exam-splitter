"""The problems screen's routes (web/aplicacion/problemas.py does the work)."""

from flask import Blueprint, request

from ..aplicacion import problemas as accion
from .comun import estado, ok

bp = Blueprint("problemas", __name__)


@bp.get("/api/problemas")
def obtener_problemas():
    return ok(accion.abrir(estado()))


@bp.post("/api/problemas/elegir")
def elegir_problemas():
    datos = request.get_json(silent=True) or {}
    return ok(accion.elegir(estado(), datos.get("pagina"), datos.get("problemas")))


@bp.post("/api/problemas/confirmar")
def confirmar_problemas():
    datos = request.get_json(silent=True) or {}
    return ok(accion.confirmar(estado(), datos.get("pagina")))


@bp.post("/api/problemas/enunciado")
def destino_enunciado():
    datos = request.get_json(silent=True) or {}
    return ok(accion.destino_enunciado(estado(), datos.get("clase"), datos.get("destino")))


@bp.post("/api/problemas/separar")
def separar_pagina():
    datos = request.get_json(silent=True) or {}
    return ok(accion.separar(estado(), datos.get("pagina"), bool(datos.get("separar", True))))


@bp.post("/api/problemas/lista")
def cambiar_lista():
    datos = request.get_json(silent=True) or {}
    return ok(accion.cambiar_lista(estado(), datos.get("texto")))
