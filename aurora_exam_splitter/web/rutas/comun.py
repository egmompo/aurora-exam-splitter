"""What the routes share: the session's state, JSON errors, the plan as the
frontend reads it, undo, and the cleaning review for the current splits."""

import functools
import shutil
from pathlib import Path

from flask import current_app, jsonify

from ...core import cover_look
from ...core.blank_pages import BlankPages
from ...core.originals import exam_models
from ..exportacion import previstos
from ..modelos import modelos, modelos_por_examen, nombres_de_originales
from ..pipeline import paginas_en_blanco
from ..serializers import serialize_blank_pages, serialize_plan
from ..state import AppState

ESTADO = "aurora"  # app.extensions key


def estado() -> AppState:
    """The session's state (one per app: create_app puts it there)."""
    return current_app.extensions[ESTADO]


def requiere_plan(ruta):
    """For a route that needs the splits detected (404 otherwise)."""

    @functools.wraps(ruta)
    def envuelta(*args, **kwargs):
        if estado().plan is None:
            return error("Todavía no se han detectado los cortes.", 404)
        return ruta(*args, **kwargs)

    return envuelta


def requiere_pdf(ruta):
    """For a route that needs the scanned PDF loaded."""

    @functools.wraps(ruta)
    def envuelta(*args, **kwargs):
        if estado().pdf is None:
            return error("Primero carga los archivos.")
        return ruta(*args, **kwargs)

    return envuelta


def pagina_del_pdf(ruta):
    """For a route on one page (`<int:pagina>`) of the scanned PDF: loaded,
    and the page in it (404 otherwise)."""

    @functools.wraps(ruta)
    @requiere_pdf
    def envuelta(pagina: int, *args, **kwargs):
        pdf = estado().pdf
        assert pdf is not None  # @requiere_pdf
        if not 0 <= pagina < pdf.page_count:
            return error("Página fuera de rango.", 404)
        return ruta(pagina, *args, **kwargs)

    return envuelta


CARPETA_SALIDA_NOMBRE = "carpetas_para_moodle"
CARPETA_CASOS_ESPECIALES_NOMBRE = "casos_especiales"
NOMBRE_INFORME = "aurora_informe.xlsx"  # the export's report (web/informe.py)
MAXIMO_DESHACER = 200  # review changes kept for undo


def borrar_salida(state: AppState) -> None:
    """The output folders, every ZIP made and their report, if any (call
    under state.lock)."""
    shutil.rmtree(state.work_dir / CARPETA_SALIDA_NOMBRE, ignore_errors=True)
    shutil.rmtree(state.work_dir / CARPETA_CASOS_ESPECIALES_NOMBRE, ignore_errors=True)
    for _, ruta in state.zips:
        ruta.unlink(missing_ok=True)
    (state.work_dir / NOMBRE_INFORME).unlink(missing_ok=True)
    if state.zip_casos_especiales_path is not None and state.zip_casos_especiales_path.exists():
        state.zip_casos_especiales_path.unlink()
    state.zips = []
    state.zip_casos_especiales_path = None
    state.informe = None  # the report describes those ZIPs


def error(mensaje: str, status: int = 400):
    return jsonify({"ok": False, "error": mensaje}), status


def error_campo(campo: str, mensaje: str, status: int = 400):
    return jsonify({"ok": False, "campo": campo, "error": mensaje}), status


def guardar_archivo(file_storage, dest_dir: Path) -> Path:
    dest = dest_dir / file_storage.filename
    file_storage.save(dest)
    return dest


def respuesta_plan() -> dict:
    """The plan as the frontend reads it, each exam with its model, the
    splits the user clicked (their look's doubt is settled), and the
    export's parts (web/exportacion.py)."""
    state = estado()
    assert state.plan is not None
    modelos_examen = modelos_por_examen(state, state.plan.boundaries)
    return {
        **serialize_plan(state.plan, modelos_examen, con_grupos=state.con_grupos, salida=state.salida),
        "cortes_revisados": sorted(state.cortes_revisados),
        "cortes_confirmados": sorted(state.cortes_confirmados),
        # What Exportar would make, for each choice of its options.
        "previstos": previstos(state.plan, state.salida, modelos_examen, state.con_grupos),
    }


def instantanea() -> dict:
    """Before a change on a review screen: every review field
    (web.state.ReviewState)."""
    state = estado()
    return state.review_snapshot()


def guardar_deshacer(instantanea: dict) -> int:
    state = estado()
    state.numero_deshacer += 1
    state.deshacer.append((state.numero_deshacer, instantanea))
    del state.deshacer[:-MAXIMO_DESHACER]
    return state.numero_deshacer


def aspecto() -> dict[str, str]:
    """Each candidate page's look, as "portada" / "dudosa" / "no"."""
    state = estado()
    return {str(p): cover_look.kind(v) for p, v in state.aspecto_portada.items()}


def aspecto_tras_editar() -> None:
    """The splits changed: the second opinion against the median look
    of the splits as they are now (cover_look.consensus)."""
    state = estado()
    if state.plan is not None and state.huellas_portada and state.anclas_portada:
        referencia = cover_look.consensus(state.huellas_portada, state.plan.boundaries, state.anclas_portada)
        state.aspecto_portada = cover_look.similarities(state.huellas_portada, referencia)


def revision_paginas_blanco():
    """The blank-pages review for the CURRENT splits: re-scored (and the
    user's choices dropped) if they changed since it was built."""
    state = estado()
    if state.plan is None or not state.quitar_paginas or not state.oscuridades:
        return None
    with state.lock:
        if state.paginas_blanco is None or state.paginas_blanco.boundaries != state.plan.boundaries:
            state.paginas_blanco = paginas_en_blanco(state, state.plan.boundaries)
        return state.paginas_blanco


def recordar_enunciado(revision: BlankPages) -> None:
    """After a statement choice changed (or was undone): this PDF's
    choices replace what the session remembered for its kinds."""
    state = estado()
    elegidas = revision.kind_choices()
    for tipo in revision.statement_kinds():
        if tipo in elegidas:
            state.enunciado_recordado[tipo] = elegidas[tipo]
        else:
            state.enunciado_recordado.pop(tipo, None)


def respuesta_paginas_blanco(deshacer: int | None = None):
    state = estado()
    revision = revision_paginas_blanco()
    if revision is None:
        return error("No se han pedido quitar páginas en blanco.", 404)
    assert state.plan is not None  # revision_paginas_blanco checked it
    por_examen = exam_models(state.plan.boundaries, state.coincidencias)
    return jsonify({"ok": True, **serialize_blank_pages(
        revision, state.plan, modelos=por_examen, model_files=modelos(state, state.plan.boundaries),
        con_originales=bool(state.impresos), nombres_modelo=nombres_de_originales(state, state.plan.boundaries),
    ), **({"deshacer": deshacer} if deshacer is not None else {})})
