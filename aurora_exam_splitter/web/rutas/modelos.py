"""The models screen: each exam's model, and the user's choice."""

from flask import Blueprint, jsonify, request

from ..modelos import lecturas_de_modelo
from .comun import error, estado, guardar_deshacer, instantanea, requiere_plan, respuesta_plan

bp = Blueprint("modelos", __name__)



def respuesta_modelos() -> dict:
    """The models screen: the models found and each exam's."""
    state = estado()
    assert state.plan is not None
    nombres, lecturas = lecturas_de_modelo(state, state.plan.boundaries)
    return {
        "modelos": nombres,
        "examenes": [
            {"pagina": p, "modelo": m.modelo, "leido": m.leido, "dudoso": m.dudoso, "elegido": m.elegido,
             "distinto": m.distinto, "caja": list(m.caja) if m.caja else None}
            for p, m in sorted(lecturas.items())
        ],
    }


@bp.get("/api/modelos")
@requiere_plan
def obtener_modelos():
    return jsonify({"ok": True, **respuesta_modelos()})


@bp.post("/api/modelos/elegir")
@requiere_plan
def elegir_modelo():
    """The models screen's choice for one exam: a model found, or None
    ("Sin modelo"). Choosing what was read confirms it; choosing another
    one leaves it amber, and choosing it again confirms that."""
    state = estado()
    datos = request.get_json(silent=True) or {}
    pagina, modelo = datos.get("pagina"), datos.get("modelo")
    with state.lock:
        nombres, _ = lecturas_de_modelo(state, state.plan.boundaries)
        if pagina not in state.plan.boundaries:
            return error("Ese examen no existe.")
        if modelo is not None and modelo not in nombres:
            return error("Modelo no válido.")
        antes = instantanea()
        if pagina in state.modelos_elegidos and state.modelos_elegidos[pagina] == modelo:
            state.modelos_confirmados.add(pagina)  # pressed again: as it is
        else:
            state.modelos_elegidos[pagina] = modelo
            state.modelos_confirmados.discard(pagina)
        return jsonify({"ok": True, **respuesta_modelos(), "plan": respuesta_plan(),
                        "deshacer": guardar_deshacer(antes)})
