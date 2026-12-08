"""Undo, for every review screen: the copy of the review made before a
change (comun.instantanea) put back."""

from flask import Blueprint, jsonify, request

from .comun import aspecto, error, estado, recordar_enunciado, respuesta_plan

bp = Blueprint("deshacer", __name__)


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
