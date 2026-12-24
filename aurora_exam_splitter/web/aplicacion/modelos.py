"""The models screen: each exam's model, and the user's choice."""

from ..modelos import lecturas_de_modelo
from ..registro import Tipo
from ..state import AppState
from .comun import Rechazo, con_plan, guardar_deshacer, instantanea, respuesta_plan


def modelos(state: AppState) -> dict:
    """The models found and each exam's."""
    plan = con_plan(state)
    nombres, lecturas = lecturas_de_modelo(state, plan.boundaries)
    return {
        "modelos": nombres,
        "examenes": [
            {"pagina": p, "modelo": m.modelo, "leido": m.leido, "dudoso": m.dudoso, "elegido": m.elegido,
             "distinto": m.distinto, "caja": list(m.caja) if m.caja else None}
            for p, m in sorted(lecturas.items())
        ],
    }


def elegir(state: AppState, pagina: object, modelo: str | None) -> dict:
    """One exam's model: a model found, or None ("Sin modelo"). Choosing
    what was read confirms it; choosing another one leaves it amber, and
    choosing it again confirms that."""
    plan = con_plan(state)
    with state.lock:
        nombres, lecturas = lecturas_de_modelo(state, plan.boundaries)
        if pagina not in plan.boundaries:
            raise Rechazo("Ese examen no existe.")
        if modelo is not None and modelo not in nombres:
            raise Rechazo("Modelo no válido.")
        p = int(pagina)  # type: ignore[call-overload]  # one of the splits: a page number
        antes = instantanea(state)
        anterior = state.decisiones.ver(Tipo.MODELO, p)
        otra_vez = anterior is not None and anterior.valor == modelo  # pressed again: as it is
        state.decisiones.decidir(Tipo.MODELO, p, modelo, lecturas[p].leido, confirmada=otra_vez)
        return {**modelos(state), "plan": respuesta_plan(state), "deshacer": guardar_deshacer(state, antes)}
