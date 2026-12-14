"""Undo, for every review screen: the copy of the review made before a change
(comun.instantanea) put back."""

from ..state import AppState
from .comun import Rechazo, aspecto, recordar_enunciado, respuesta_plan


def deshacer(state: AppState, numero: object) -> dict:
    """Puts back the copy made before change number `numero`, dropping it
    and every later one: the plan and the covers' look."""
    with state.lock:
        k = next((i for i, (n, _) in enumerate(state.deshacer) if n == numero), None)
        if k is None or state.plan is None:
            raise Rechazo("Ese cambio ya no se puede deshacer.")
        instantanea = state.deshacer[k][1]
        del state.deshacer[k:]
        state.restore_review(instantanea)
        if instantanea["paginas_blanco"] is not None and state.paginas_blanco is not None:
            recordar_enunciado(state, state.paginas_blanco)
    return {"plan": respuesta_plan(state), "aspecto_portada": aspecto(state)}
