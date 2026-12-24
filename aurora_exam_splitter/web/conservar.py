"""What a new analysis of the same scans keeps of the review before it: a
table, an original or an option changed on the upload screen needn't undo
the user's work. The splits clicked are applied over the ones detected; the
students chosen stay in the exams with the same pages, if still in the
table; models, cleaning and problems, where they still mean something. The
rest is kept in the record as overridden (web/registro.py). What was read
of each page is remembered apart (PdfSource.recall). No Flask."""

import copy
import dataclasses
from typing import Any

from ..core.blank_pages import BlankPages
from ..core.split_plan import SplitPlan
from .exportacion import ENUNCIADO, OTROS, RESPUESTAS
from .modelos import lecturas_de_modelo
from .registro import Registro, Tipo
from .state import AppState

NUEVO_ANALISIS = "al analizar de nuevo con otros archivos u opciones"


@dataclasses.dataclass(frozen=True)
class RevisionAnterior:
    """A finished review, set aside when its scans are analysed again."""

    escaneos: str  # AppState.firma_escaneos: only the same scans can take it
    impresos: str  # AppState.firma_impresos
    decisiones: Registro
    examenes: frozenset[tuple[int, int]]  # each exam's [first, last) pages
    paginas_blanco: BlankPages | None
    orientacion: tuple[list[int], list[int]]  # pages turned, sheets swapped: its scores hold for them
    problemas_pedidos: dict | None  # as the upload screen sent them
    problemas: list[str] | None  # as the review left them («Cambiar» on the problems screen)
    conjunto_problemas: Any
    enunciado_aparte: bool


def _examenes(plan: SplitPlan) -> frozenset[tuple[int, int]]:
    return frozenset(zip(plan.boundaries, [*plan.boundaries[1:], plan.total_pages], strict=True))


def orientacion(pdf) -> tuple[list[int], list[int]]:
    return pdf.turned_pages, pdf.swapped_sheets


def recoger(state: AppState) -> RevisionAnterior | None:
    """The current review, or the one already set aside when the analysis
    after it didn't finish (cancelled, a table refused)."""
    if state.plan is None or state.pdf is None:
        return state.revision_anterior
    return RevisionAnterior(
        state.firma_escaneos, state.firma_impresos, copy.copy(state.decisiones), _examenes(state.plan),
        state.paginas_blanco, orientacion(state.pdf), state.problemas_pedidos, state.problemas,
        state.conjunto_problemas, state.enunciado_aparte)


def contar(state: AppState) -> dict[str, int]:
    """How many decisions of each later step the review has: the upload
    screen asks before a change that could lose some."""
    pasos = {
        "modelos": (Tipo.MODELO,),
        "estudiantes": (Tipo.ESTUDIANTE,),
        "limpieza": (Tipo.PAGINA, Tipo.CLASE),
        "problemas": (Tipo.PROBLEMA, Tipo.PROBLEMA_CONFIRMADO, Tipo.DESTINO),
    }
    return {paso: sum(len(state.decisiones.valores(t)) for t in tipos) for paso, tipos in pasos.items()}


def cortes(anterior: RevisionAnterior | None, detectados: list[int]) -> list[int]:
    """The splits detected, with the ones the user added or removed."""
    if anterior is None:
        return detectados
    elegidos = anterior.decisiones.valores(Tipo.CORTE)
    return sorted({p for p in detectados if elegidos.get(p, True)} | {p for p, activo in elegidos.items() if activo})


def reponer(state: AppState, anterior: RevisionAnterior, detectados: list[int]) -> None:
    """The decisions of `anterior` that still hold, on the new analysis just
    saved in `state` (its splits already `cortes`)."""
    plan = state.plan
    assert plan is not None
    decisiones = state.decisiones = copy.copy(anterior.decisiones)
    for p in decisiones.valores(Tipo.CORTE):
        decisiones.con_propuesta(Tipo.CORTE, p, p in detectados)

    # Students: exams with the same pages, a student still in the table
    iguales = {inicio for inicio, _ in _examenes(plan) & anterior.examenes}
    ids = {s.id_alumno for s in plan.roster}
    elegidos = decisiones.valores(Tipo.ESTUDIANTE)
    fijas = {p: a for p, a in elegidos.items() if ids and p in iguales and (a is None or a in ids)}
    plan.keep_picks(fijas)
    decisiones.anular(Tipo.ESTUDIANTE, NUEVO_ANALISIS, elegidos.keys() - fijas.keys())

    # Models: a name still among them
    nombres, _ = lecturas_de_modelo(state, plan.boundaries)
    decisiones.anular(Tipo.MODELO, NUEVO_ANALISIS, [
        p for p, m in decisiones.valores(Tipo.MODELO).items() if not nombres or (m is not None and m not in nombres)])

    # Cleaning
    if state.paginas_blanco is not None and anterior.paginas_blanco is not None:
        state.paginas_blanco.keep_choices(anterior.paginas_blanco)
    paginas, clases = state.paginas_blanco.choices() if state.paginas_blanco is not None else ({}, {})
    for tipo, siguen in ((Tipo.PAGINA, set(paginas)), (Tipo.CLASE, set(clases))):
        decisiones.anular(tipo, NUEVO_ANALISIS, decisiones.valores(tipo).keys() - siguen)

    _reponer_problemas(state, anterior, decisiones)


def _reponer_problemas(state: AppState, anterior: RevisionAnterior, decisiones: Registro) -> None:
    """The sheets' problems still on the list (every one while Aurora finds
    the numbers); a confirmation only of the same proposal; a statement
    page's destination while its kinds are named alike."""
    activo = state.problemas is not None or state.enunciado_aparte
    propios = [RESPUESTAS] if state.enunciado_aparte else state.problemas

    def vale(x: str) -> bool:
        return activo and (x in (ENUNCIADO, OTROS) or (x in propios if propios else x != RESPUESTAS))

    for tipo in (Tipo.PROBLEMA, Tipo.DESTINO):
        decisiones.anular(tipo, NUEVO_ANALISIS, [
            k for k, v in decisiones.valores(tipo).items() if not all(map(vale, (v,) if isinstance(v, str) else v))])
    if anterior.impresos != state.firma_impresos:
        decisiones.anular(Tipo.DESTINO, NUEVO_ANALISIS)
    misma_lista = (anterior.problemas, anterior.enunciado_aparte) == (state.problemas, state.enunciado_aparte)
    if not (activo and misma_lista):
        decisiones.anular(Tipo.PROBLEMA_CONFIRMADO, NUEVO_ANALISIS)
    if not activo:
        decisiones.anular(Tipo.PAGINA_SEPARADA, NUEVO_ANALISIS)
