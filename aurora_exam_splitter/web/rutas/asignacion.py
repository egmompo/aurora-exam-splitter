"""The students screen: reassigning an exam, the header crops, and which
name zones are empty."""

import io

from flask import Blueprint, jsonify, request, send_file

from ...core.name_zone import BLANK_INK_FRACTION, HEADER_FRACTION, MAX_HEADER_FRACTION, NameZone
from .comun import error, estado, guardar_deshacer, instantanea, requiere_pdf, requiere_plan, respuesta_plan

bp = Blueprint("asignacion", __name__)



@bp.post("/api/plan/reasignar")
@requiere_plan
def reasignar():
    state = estado()
    cuerpo = request.get_json(silent=True) or {}
    id_alumno = cuerpo.get("id_alumno") or None  # "" is "— sin asignar —": no student
    antes = instantanea()
    try:
        state.plan.set_assignment(int(cuerpo.get("pagina")), id_alumno)
    except (TypeError, ValueError) as exc:
        return error(str(exc))
    return jsonify({"ok": True, "plan": respuesta_plan(), "deshacer": guardar_deshacer(antes)})


@bp.get("/api/encabezado/<int:pagina>")
@requiere_pdf
def encabezado(pagina: int):
    """The top of a page -- where students write their name -- for the
    'assign students' screen where legibility of handwriting actually
    matters. `?alto=` (page fraction, HEADER_FRACTION = 25% by default,
    up to MAX_HEADER_FRACTION): the frontend grows it to fit the name
    zone (a separate surnames box sat just below 25%, 2026-11-06), or on
    the user's "Mostrar más cabecera". Independent of the OCR crops
    (PdfSource.header_image() for detection, 20% or 30%): this endpoint
    renders its own region, so changing one never moves the other.

    DPI 180: the card frame zooms into the
    user-drawn name zone by up to 2x *client-side* (a CSS transform of
    this same image, so every card keeps the same height whether zoomed
    or not). 150dpi was already sharper than a 1x display needs for the
    unzoomed view; 180 keeps the 2x zoom acceptably crisp without the
    cost of true 2x resolution.

    Optional `?x0=&x1=` (page-width fractions) trims the blank side
    margins: the frontend passes the union of the current exam starts'
    ink extents (state.extensiones_tinta), so every card is framed
    identically and anything written in a margin on ANY exam widens
    all of them rather than being cut off. Only the sides are trimmed
    -- the top strip stays.

    Rendered on demand (not precomputed/cached like state.thumbnails):
    only ever needed for the current boundary pages, a small, bounded
    set that can also change as the user edits splits."""
    state = estado()
    assert state.pdf is not None  # @requiere_pdf
    if not (0 <= pagina < state.pdf.page_count):
        return error("Página fuera de rango.", 404)
    try:
        x0 = float(request.args.get("x0", 0.0))
        x1 = float(request.args.get("x1", 1.0))
    except ValueError:
        return error("Recorte lateral no válido.")
    if not (0.0 <= x0 < x1 <= 1.0) or x1 - x0 < 0.1:
        return error("Recorte lateral no válido.")
    # `alto`: how much of the page's top to show (page fraction). The
    # frontend grows it past HEADER_FRACTION to fit the name zone, or
    # on request -- a surnames field just below 25% was cut off.
    try:
        alto = float(request.args.get("alto", HEADER_FRACTION))
    except ValueError:
        return error("Altura de cabecera no válida.")
    if not (HEADER_FRACTION <= alto <= MAX_HEADER_FRACTION):
        return error("Altura de cabecera no válida.")
    png_bytes = state.pdf.region_image(pagina, (x0, 0.0, x1, alto), dpi=180)
    return send_file(io.BytesIO(png_bytes), mimetype="image/png")


@bp.get("/api/zonas-vacias")
def zonas_vacias():
    """Which current exam start pages have nothing written inside the
    name zone (`?zona=x0,y0,x1,y1`, page fractions -- core/name_zone.py),
    so the assign screen can show those in
    its amber "name not found" state with the full header. One request
    for all cards; a cheap low-DPI ink check per page."""
    state = estado()
    if state.pdf is None or state.plan is None:
        return error("Todavía no se han detectado los cortes.", 404)
    try:
        zona = NameZone.parse(request.args.get("zona", ""))
    except ValueError as exc:
        return error(str(exc))
    rect = zona.page_rect(with_margin=False)
    vacias = [p for p in state.plan.boundaries if state.pdf.ink_fraction(p, rect) < BLANK_INK_FRACTION]
    return jsonify({"ok": True, "vacias": vacias})
