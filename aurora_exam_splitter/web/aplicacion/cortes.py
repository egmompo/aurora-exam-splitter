"""The splits screen: the plan, adding and removing splits, «Confirmar» on a
split card, thumbnails and the enlarged page."""

from collections.abc import Callable

from ...core.originals import unused_files
from ...core.split_plan import SplitPlan
from ..pipeline import aspecto_tras_editar
from ..registro import Tipo
from ..state import AppState
from .comun import (
    CAMBIO_DE_CORTES,
    Rechazo,
    aspecto,
    con_plan,
    guardar_deshacer,
    instantanea,
    numero,
    pagina_del_pdf,
    respuesta_plan,
)


def plan(state: AppState) -> dict:
    """Everything the review screens need once per run: the plan and what
    the analysis found around it."""
    con_plan(state)
    return {
        "plan": respuesta_plan(state),
        # Lets the frontend cache-bust /api/miniatura/<pagina> URLs across
        # re-uploads: that endpoint's path is identical for every upload
        # (same page numbers), so a browser's in-memory image cache can
        # reuse a previously-decoded image for the same URL within one
        # page session, even with Cache-Control already set to no-cache on
        # the response (that governs HTTP-layer revalidation, not this
        # same-document reuse).
        "generacion": state.upload_generation,
        # For the assign screen's header frames: per-page horizontal ink
        # extent of the header crop (to trim blank side margins to the
        # union over the current exam starts, client-side, since splits
        # can still change) and the page size (frame aspect ratio). Only
        # needed once per upload, so here rather than in serialize_plan(),
        # which every split edit returns.
        "extensiones_tinta": {str(p): list(e) for p, e in state.extensiones_tinta.items()},
        "tamano_pagina": list(state.pdf.page_size(0)) if state.pdf is not None else None,
        # Second opinion on the splits (core/cover_look.py): each
        # candidate page's look, as "portada" / "dudosa" / "no".
        "aspecto_portada": aspecto(state),
        # Pages found scanned upside down and turned (boundary_detector).
        "paginas_giradas": state.pdf.turned_pages if state.pdf is not None else [],
        # Sheets scanned back first (a face-down statement), swapped: each
        # pair's first page (boundary_detector._face_down).
        "hojas_intercambiadas": state.pdf.swapped_sheets if state.pdf is not None else [],
        # Each scanned PDF and where it starts (one or several joined):
        # every card names its page in its own file ("página 52 de
        # examenes102.pdf"), and with several the splits screen marks each
        # start.
        "escaneos": [{"nombre": n, "pagina": p} for n, p in state.escaneos],
        "num_paginas": state.pdf.page_count if state.pdf else 0,
        # The exam's originals no scanned page matched (core/originals.py).
        "originales_sin_uso": unused_files([n for n, _ in state.impresos], state.coincidencias)
        if state.impresos and state.oscuridades else [],
    }


def _editar_corte(state: AppState, pagina: object, editar: Callable[[SplitPlan, int], object]) -> dict:
    """A split added or removed: the look's second opinion against the new
    splits, and the page settled by the click (revision.js still warns when
    the click goes against its look)."""
    actual = con_plan(state)
    antes = instantanea(state)
    p = numero(pagina)
    cortes = actual.boundaries
    try:
        editar(actual, p)
    except (TypeError, ValueError) as exc:
        raise Rechazo(str(exc)) from exc
    aspecto_tras_editar(state)
    anterior = state.decisiones.ver(Tipo.CORTE, p)
    propuesto = anterior.propuesto if anterior is not None else p in cortes  # untouched until now: Aurora's
    state.decisiones.decidir(Tipo.CORTE, p, p in actual.boundaries, propuesto)
    if actual.boundaries != cortes:  # the students proposed again where the exam changed (SplitPlan)
        state.decisiones.anular(Tipo.ESTUDIANTE, CAMBIO_DE_CORTES, [
            e for e in state.decisiones.valores(Tipo.ESTUDIANTE) if not actual.holds_decision(e)])
    return {"plan": respuesta_plan(state), "aspecto_portada": aspecto(state),
            "deshacer": guardar_deshacer(state, antes)}


def anadir_corte(state: AppState, pagina: object) -> dict:
    return _editar_corte(state, pagina, lambda plan, p: plan.add_split(p))


def quitar_corte(state: AppState, pagina: object) -> dict:
    return _editar_corte(state, pagina, lambda plan, p: plan.remove_split(p))


def confirmar_corte(state: AppState, pagina: object) -> dict:
    """The splits screen's «Confirmar»: that card is fine as it is (no
    amber: its look, its page count, before the first split)."""
    con_plan(state)
    p = numero(pagina, "Falta la página.")
    antes = instantanea(state)
    state.decisiones.decidir(Tipo.CORTE_CONFIRMADO, p)
    return {"plan": respuesta_plan(state), "deshacer": guardar_deshacer(state, antes)}


def miniatura(state: AppState, pagina: int) -> bytes:
    """A page's thumbnail (PNG): the one cached during the analysis, else
    rendered now."""
    pdf = pagina_del_pdf(state, pagina)
    png = state.thumbnails.get(pagina)
    return png if png is not None else pdf.thumbnail(pagina)


def pagina_ampliada(state: AppState, pagina: int) -> bytes:
    """A whole page, large enough to read (the magnifier), as PNG. Rendered
    on demand -- only ever for the one page the user opens -- at 110dpi:
    ~1300px tall for A4, fills most screens."""
    return pagina_del_pdf(state, pagina).thumbnail(pagina, dpi=110)
