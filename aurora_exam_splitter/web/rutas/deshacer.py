"""Undo's route (web/aplicacion/deshacer.py does the work)."""

from flask import Blueprint, request

from ..aplicacion import deshacer as accion
from .comun import estado, ok

bp = Blueprint("deshacer", __name__)


@bp.post("/api/deshacer")
def deshacer():
    """{id}: the change to undo, with every later one."""
    return ok(accion.deshacer(estado(), (request.get_json(silent=True) or {}).get("id")))
