"""The upload screen's routes (web/aplicacion/subir.py does the work)."""

from flask import Blueprint, request

from ..aplicacion import subir as accion
from .comun import estado, ok

bp = Blueprint("subir", __name__)


def _archivo(nombre: str):
    archivo = request.files.get(nombre)
    return archivo if archivo is not None and archivo.filename else None


def _archivos(nombre: str) -> list:
    return [f for f in request.files.getlist(nombre) if f and f.filename]


@bp.post("/api/subir")
def subir():
    return ok(accion.subir(
        estado(),
        pdfs=_archivos("pdf"),
        moodle=_archivo("moodle"),
        grupos=_archivo("grupos"),
        palabras_modelo=request.form.getlist("palabras_modelo"),
        quitar_enunciado=request.form.get("quitar_enunciado") == "1",
        quitar_hojas=request.form.get("quitar_hojas") == "1",
        originales=_archivos("originales"),
        extras=_archivos("extras"),
        # How each exam is split: «problemas» with the list as typed ("" --
        # Aurora finds them), «enunciado» (the statement apart), else not at all
        problemas=request.form.get("problemas") if request.form.get("separacion") == "problemas" else None,
        enunciado_aparte=request.form.get("separacion") == "enunciado",
    ))


@bp.post("/api/comprobar-problemas")
def comprobar_problemas():
    return ok(accion.comprobar_lista((request.get_json(silent=True) or {}).get("texto")))


@bp.post("/api/casilla-problema")
def casilla_problema():
    return ok(accion.casilla_problema(estado(), request.files.get("pdf")))


@bp.post("/api/inspeccionar")
def inspeccionar():
    return ok(accion.inspeccionar(estado(), request.form.get("tipo"), request.files.get("archivo")))


@bp.post("/api/detectar")
def detectar():
    accion.detectar(estado())
    return ok()


@bp.post("/api/detener")
def detener():
    accion.detener(estado())
    return ok()


@bp.get("/api/progreso")
def progreso():
    return ok({"progreso": accion.progreso(estado())})


@bp.get("/api/paginas-candidatas")
def paginas_candidatas():
    return ok({"paginas": accion.paginas_candidatas(estado())})


@bp.post("/api/quitar-archivos")
def quitar_archivos():
    accion.quitar_archivos(estado())
    return ok()
