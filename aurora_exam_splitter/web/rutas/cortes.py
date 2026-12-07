"""The splits screen: the plan, adding and removing splits, «Confirmar» on
a split card, thumbnails and the enlarged page; undo, for every review
screen."""

import io

from flask import Blueprint, jsonify, request, send_file

from ...core.originals import unused_files
from .comun import (
    aspecto,
    aspecto_tras_editar,
    error,
    estado,
    guardar_deshacer,
    instantanea,
    recordar_enunciado,
    requiere_pdf,
    requiere_plan,
    respuesta_plan,
)

bp = Blueprint("cortes", __name__)



@bp.post("/api/deshacer")
def deshacer():
    """Puts back the copy made before change number `id`, dropping it
    and every later one: {id} -> the plan and the covers' look."""
    state = estado()
    numero = (request.get_json(silent=True) or {}).get("id")
    with state.lock:
        k = next((i for i, (n, _) in enumerate(state.deshacer) if n == numero), None)
        if k is None or state.plan is None:
            return error("Ese cambio ya no se puede deshacer.")
        instantanea = state.deshacer[k][1]
        del state.deshacer[k:]
        state.restore_review(instantanea)
        if instantanea["paginas_blanco"] is not None and state.paginas_blanco is not None:
            recordar_enunciado(state.paginas_blanco)
    return jsonify({"ok": True, "plan": respuesta_plan(), "aspecto_portada": aspecto()})


@bp.get("/api/plan")
@requiere_plan
def obtener_plan():
    state = estado()
    return jsonify(
        {
            "ok": True,
            "plan": respuesta_plan(),
            # Lets the frontend cache-bust /api/miniatura/<pagina> URLs
            # across re-uploads: that endpoint's path is identical for
            # every upload (same page numbers), so a browser's in-memory
            # image cache can reuse a previously-decoded image for the
            # same URL within one page session, even with Cache-Control
            # already set to no-cache on the response (that governs
            # HTTP-layer revalidation, not this same-document reuse).
            "generacion": state.upload_generation,
            # For the assign screen's header frames: per-page horizontal
            # ink extent of the header crop (to trim blank side margins
            # to the union over the current exam starts, client-side,
            # since splits can still change) and the page size (frame
            # aspect ratio). Only needed once per upload, so here rather
            # than in serialize_plan(), which every split edit returns.
            "extensiones_tinta": {str(p): list(e) for p, e in state.extensiones_tinta.items()},
            "tamano_pagina": list(state.pdf.page_size(0)) if state.pdf is not None else None,
            # Second opinion on the splits (core/cover_look.py): each
            # candidate page's look, as "portada" / "dudosa" / "no".
            "aspecto_portada": aspecto(),
            # Pages found scanned upside down and turned (boundary_detector).
            "paginas_giradas": state.pdf.turned_pages if state.pdf is not None else [],
            # Sheets scanned back first (a face-down statement), swapped:
            # each pair's first page (boundary_detector._face_down).
            "hojas_intercambiadas": state.pdf.swapped_sheets if state.pdf is not None else [],
            # Each scanned PDF and where it starts (one or several
            # joined): every card names its page in its own file
            # ("página 52 de examenes102.pdf"), and with several the
            # splits screen marks each start.
            "escaneos": [{"nombre": n, "pagina": p} for n, p in state.escaneos],
            "num_paginas": state.pdf.page_count if state.pdf else 0,
            # The exam's originals no scanned page matched (core/originals.py).
            "originales_sin_uso": unused_files([n for n, _ in state.impresos], state.coincidencias)
            if state.impresos and state.oscuridades else [],
        }
    )


@bp.post("/api/plan/anadir-split")
@requiere_plan
def anadir_split():
    state = estado()
    pagina = request.get_json(silent=True) or {}
    antes = instantanea()
    try:
        state.plan.add_split(int(pagina.get("pagina")))
    except (TypeError, ValueError) as exc:
        return error(str(exc))
    aspecto_tras_editar()
    state.cortes_revisados.add(int(pagina.get("pagina")))  # clicked: decided (revision.js warns)
    return jsonify({"ok": True, "plan": respuesta_plan(), "aspecto_portada": aspecto(),
                    "deshacer": guardar_deshacer(antes)})


@bp.post("/api/plan/eliminar-split")
@requiere_plan
def eliminar_split():
    state = estado()
    pagina = request.get_json(silent=True) or {}
    antes = instantanea()
    try:
        state.plan.remove_split(int(pagina.get("pagina")))
    except (TypeError, ValueError) as exc:
        return error(str(exc))
    aspecto_tras_editar()
    state.cortes_revisados.add(int(pagina.get("pagina")))  # clicked: decided (revision.js warns)
    return jsonify({"ok": True, "plan": respuesta_plan(), "aspecto_portada": aspecto(),
                    "deshacer": guardar_deshacer(antes)})


@bp.post("/api/plan/confirmar-corte")
@requiere_plan
def confirmar_corte():
    """The splits screen's «Confirmar»: {pagina} -> that card is fine as
    it is (no amber: its look, its page count, before the first split)."""
    state = estado()
    try:
        pagina = int((request.get_json(silent=True) or {}).get("pagina"))
    except (TypeError, ValueError):
        return error("Falta la página.")
    antes = instantanea()
    state.cortes_confirmados.add(pagina)
    return jsonify({"ok": True, "plan": respuesta_plan(), "deshacer": guardar_deshacer(antes)})


@bp.get("/api/miniatura/<int:pagina>")
@requiere_pdf
def miniatura(pagina: int):
    state = estado()
    assert state.pdf is not None  # @requiere_pdf
    if not (0 <= pagina < state.pdf.page_count):
        return error("Página fuera de rango.", 404)
    png_bytes = state.thumbnails.get(pagina)
    if png_bytes is None:
        png_bytes = state.pdf.thumbnail(pagina)
    return send_file(io.BytesIO(png_bytes), mimetype="image/png")


@bp.get("/api/pagina/<int:pagina>")
@requiere_pdf
def pagina_ampliada(pagina: int):
    """A whole page, large enough to read (the splits screen's
    magnifier). Rendered on demand -- only ever for the one page the
    user opens -- at 110dpi: ~1300px tall for A4, fills most screens."""
    state = estado()
    assert state.pdf is not None  # @requiere_pdf
    if not (0 <= pagina < state.pdf.page_count):
        return error("Página fuera de rango.", 404)
    return send_file(io.BytesIO(state.pdf.thumbnail(pagina, dpi=110)), mimetype="image/png")
