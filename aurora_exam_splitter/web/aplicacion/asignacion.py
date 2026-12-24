"""The students screen: reassigning an exam, the header crops, and which name
zones are empty."""

from ...core.name_zone import BLANK_INK_FRACTION, HEADER_FRACTION, MAX_HEADER_FRACTION, NameZone
from ..registro import Tipo
from ..state import AppState
from .comun import Rechazo, con_plan, guardar_deshacer, instantanea, numero, pagina_del_pdf, respuesta_plan

ESTUDIANTE_EN_OTRO = "al darle ese estudiante a otro examen"


def reasignar(state: AppState, pagina: object, id_alumno: str | None) -> dict:
    """The exam starting at `pagina` to that student (None or "": no
    student), stealing them from another exam if needed (SplitPlan)."""
    plan = con_plan(state)
    id_alumno = id_alumno or None  # "" is "— sin asignar —": no student
    antes = instantanea(state)
    p = numero(pagina)
    robado = plan.page_of(id_alumno)
    try:
        plan.set_assignment(p, id_alumno)
    except (TypeError, ValueError) as exc:
        raise Rechazo(str(exc)) from exc
    if robado is not None and robado != p:  # what was decided there gave way
        state.decisiones.anular(Tipo.ESTUDIANTE, ESTUDIANTE_EN_OTRO, [robado])
    state.decisiones.decidir(Tipo.ESTUDIANTE, p, id_alumno, plan.proposed(p))
    return {"plan": respuesta_plan(state), "deshacer": guardar_deshacer(state, antes)}


def encabezado(state: AppState, pagina: int, x0: object = 0.0, x1: object = 1.0,
               alto: object = HEADER_FRACTION) -> bytes:
    """The top of a page -- where students write their name -- for the
    assign screen, where legibility of handwriting actually matters, as
    PNG. `alto` (page fraction, HEADER_FRACTION = 25% by default, up to
    MAX_HEADER_FRACTION): the frontend grows it to fit the name zone (a
    separate surnames box sat just below 25%), or on the user's «Cabecera:
    Más». Independent of the OCR crops (PdfSource.header_image() for
    detection, 20% or 30%): this renders its own region, so changing one
    never moves the other.

    DPI 180: the card frame zooms into the user-drawn name zone by up to
    2x *client-side* (a CSS transform of this same image, so every card
    keeps the same height whether zoomed or not). 150dpi was already
    sharper than a 1x display needs for the unzoomed view; 180 keeps the
    2x zoom acceptably crisp without the cost of true 2x resolution.

    `x0`, `x1` (page-width fractions) trim the blank side margins: the
    frontend passes the union of the current exam starts' ink extents
    (state.extensiones_tinta), so every card is framed identically and
    anything written in a margin on ANY exam widens all of them rather
    than being cut off. Only the sides are trimmed -- the top strip stays.

    Rendered on demand (not precomputed/cached like state.thumbnails): only
    ever needed for the current boundary pages, a small, bounded set that
    can also change as the user edits splits."""
    pdf = pagina_del_pdf(state, pagina)
    try:
        izquierda, derecha = float(x0), float(x1)  # type: ignore[arg-type]
    except ValueError as exc:
        raise Rechazo("Recorte lateral no válido.") from exc
    if not (0.0 <= izquierda < derecha <= 1.0) or derecha - izquierda < 0.1:
        raise Rechazo("Recorte lateral no válido.")
    try:
        altura = float(alto)  # type: ignore[arg-type]
    except ValueError as exc:
        raise Rechazo("Altura de cabecera no válida.") from exc
    if not (HEADER_FRACTION <= altura <= MAX_HEADER_FRACTION):
        raise Rechazo("Altura de cabecera no válida.")
    return pdf.region_image(pagina, (izquierda, 0.0, derecha, altura), dpi=180)


def zonas_vacias(state: AppState, zona: str) -> list[int]:
    """Which current exam start pages have nothing written inside the name
    zone (`zona` = "x0,y0,x1,y1", page fractions -- core/name_zone.py), so
    the assign screen can show those in its amber "name not found" state
    with the full header. All cards at once; a cheap low-DPI ink check per
    page."""
    plan = con_plan(state)
    pdf = state.pdf
    assert pdf is not None  # a plan comes from a PDF
    try:
        rect = NameZone.parse(zona).page_rect(with_margin=False)
    except ValueError as exc:
        raise Rechazo(str(exc)) from exc
    return [p for p in plan.boundaries if pdf.ink_fraction(p, rect) < BLANK_INK_FRACTION]
