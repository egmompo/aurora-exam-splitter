"""What every action shares: the refusal it raises, the checks before acting
(a plan, a PDF, a page in it), the plan as the screens read it, undo, the
covers' look, the cleaning review for the current splits, and deleting the
output."""

import shutil
from pathlib import Path
from typing import Protocol

from ...core import cover_look
from ...core.blank_pages import BlankPages
from ...core.originals import exam_models
from ...core.pdf_source import PdfSource
from ...core.split_plan import SplitPlan
from ..modelos import modelos, modelos_por_examen, nombres_de_originales
from ..pipeline import enunciado_por_aspecto, orientar, paginas_en_blanco
from ..registro import Tipo
from ..serializers import serialize_blank_pages, serialize_plan
from ..state import AppState

CARPETA_SALIDA_NOMBRE = "carpetas_para_moodle"
CARPETA_CASOS_ESPECIALES_NOMBRE = "casos_especiales"
NOMBRE_INFORME = "aurora_informe.xlsx"  # the export's report (web/informe.py)
# Why a later step's decisions no longer hold (web/registro.py), as the
# report says it.
CAMBIO_DE_CORTES = "al cambiar los cortes"
CAMBIO_DE_MODELOS = "al cambiar los modelos"
MAXIMO_DESHACER = 200  # review changes kept for undo


class Rechazo(Exception):
    """An action that can't be done as asked: `mensaje` is what the user
    reads, `status` the HTTP status the routes answer with, `campo` the
    upload box it's about (the upload screen shows it there)."""

    def __init__(self, mensaje: str, status: int = 400, campo: str | None = None):
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.status = status
        self.campo = campo


class Archivo(Protocol):
    """A file the user gave: its name, and saving it to a path (werkzeug's
    FileStorage is one; another front end wraps a path or bytes)."""

    filename: str | None

    def save(self, dst: Path) -> None: ...


def con_plan(state: AppState) -> SplitPlan:
    """The splits detected, or a refusal (404)."""
    if state.plan is None:
        raise Rechazo("Todavía no se han detectado los cortes.", 404)
    return state.plan


def con_pdf(state: AppState) -> PdfSource:
    """The scanned PDF loaded, or a refusal."""
    if state.pdf is None:
        raise Rechazo("Primero carga los archivos.")
    return state.pdf


def pagina_del_pdf(state: AppState, pagina: int) -> PdfSource:
    """The scanned PDF, with `pagina` in it (404 otherwise)."""
    pdf = con_pdf(state)
    if not 0 <= pagina < pdf.page_count:
        raise Rechazo("Página fuera de rango.", 404)
    return pdf


def numero(valor: object, mensaje: str | None = None) -> int:
    """A page number from the request; a refusal with `mensaje` (or the
    conversion's own message) when it isn't one."""
    try:
        return int(valor)  # type: ignore[call-overload]
    except (TypeError, ValueError) as exc:
        raise Rechazo(mensaje or str(exc)) from exc


def guardar_archivo(archivo: Archivo, carpeta: Path) -> Path:
    assert archivo.filename
    destino = carpeta / archivo.filename
    archivo.save(destino)
    return destino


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


def respuesta_plan(state: AppState) -> dict:
    """The plan as the screens read it, each exam with its model, and the
    splits the user clicked (their look's doubt is settled)."""
    plan = con_plan(state)
    modelos_examen = modelos_por_examen(state, plan.boundaries)
    return {
        **serialize_plan(plan, modelos_examen, con_grupos=state.con_grupos, salida=state.salida),
        "cortes_revisados": sorted(state.decisiones.valores(Tipo.CORTE)),
        "cortes_confirmados": sorted(state.decisiones.valores(Tipo.CORTE_CONFIRMADO)),
    }


def instantanea(state: AppState) -> dict:
    """Before a change on a review screen: every review field
    (web.state.ReviewState)."""
    return state.review_snapshot()


def guardar_deshacer(state: AppState, antes: dict) -> int:
    """Keeps `antes` (an instantanea) as the undo point of the change just
    made; its number, for the screen's undo button."""
    state.numero_deshacer += 1
    state.deshacer.append((state.numero_deshacer, antes))
    del state.deshacer[:-MAXIMO_DESHACER]
    return state.numero_deshacer


def aspecto(state: AppState) -> dict[str, str]:
    """Each candidate page's look, as "portada" / "dudosa" / "no"."""
    return {str(p): cover_look.kind(v) for p, v in state.aspecto_portada.items()}


def aspecto_tras_editar(state: AppState) -> None:
    """The splits changed: the second opinion against the median look
    of the splits as they are now (cover_look.consensus)."""
    if state.plan is not None and state.huellas_portada and state.anclas_portada:
        referencia = cover_look.consensus(state.huellas_portada, state.plan.boundaries, state.anclas_portada)
        state.aspecto_portada = cover_look.similarities(state.huellas_portada, referencia)


def revision_paginas_blanco(state: AppState) -> BlankPages | None:
    """The blank-pages review for the CURRENT splits and models: re-scored
    (keeping the user's choices that still hold) if they changed since it was built --
    the splits, or, without the originals, the statement's pages found by
    look within each model (a model changed: only the kinds that changed
    are re-scored). First, with or without a cleaning, the pages turned the
    right way up for these splits (pipeline.orientar): every later screen
    and the export come through here."""
    with state.lock:
        orientar(state)  # the pages the right way up for these splits first
    if state.plan is None or not state.quitar_paginas or not state.oscuridades:
        return None
    with state.lock:
        cortes = state.plan.boundaries
        actual = state.paginas_blanco
        if actual is None or actual.boundaries != cortes:
            _nueva_limpieza(state, paginas_en_blanco(state, cortes), CAMBIO_DE_CORTES)
        elif not state.coincidencias:
            frentes = enunciado_por_aspecto(state, cortes)
            if frentes != actual.statement_fronts:
                _nueva_limpieza(state, paginas_en_blanco(state, cortes, frentes_enunciado=frentes, anterior=actual),
                                CAMBIO_DE_MODELOS)
        return state.paginas_blanco


def _nueva_limpieza(state: AppState, revision: BlankPages, motivo: str) -> None:
    """A review for other splits or models in place of the current one: the
    choices that still hold kept (BlankPages.keep_choices), the others
    marked as overridden in the record."""
    if state.paginas_blanco is not None:
        revision.keep_choices(state.paginas_blanco)
    state.paginas_blanco = revision
    paginas, clases = revision.choices()
    for tipo, siguen in ((Tipo.PAGINA, set(paginas)), (Tipo.CLASE, set(clases))):
        state.decisiones.anular(tipo, motivo, state.decisiones.valores(tipo).keys() - siguen)


def con_revision(state: AppState) -> BlankPages:
    """The cleaning review, or a refusal (404) when no cleaning was asked."""
    revision = revision_paginas_blanco(state)
    if revision is None:
        raise Rechazo("No se han pedido quitar páginas en blanco.", 404)
    return revision


def recordar_enunciado(state: AppState, revision: BlankPages) -> None:
    """After a statement choice changed (or was undone): this PDF's
    choices replace what the session remembered for its kinds."""
    elegidas = revision.kind_choices()
    for tipo in revision.statement_kinds():
        if tipo in elegidas:
            state.enunciado_recordado[tipo] = elegidas[tipo]
        else:
            state.enunciado_recordado.pop(tipo, None)


def respuesta_paginas_blanco(state: AppState, deshacer: int | None = None) -> dict:
    """The cleaning screen: the review for the current splits."""
    revision = con_revision(state)
    plan = con_plan(state)
    por_examen = exam_models(plan.boundaries, state.coincidencias)
    return {
        **serialize_blank_pages(
            revision, plan, modelos=por_examen, model_files=modelos(state, plan.boundaries),
            con_originales=bool(state.impresos), nombres_modelo=nombres_de_originales(state, plan.boundaries),
        ),
        **({"deshacer": deshacer} if deshacer is not None else {}),
    }
