"""Which model each exam gets: with two model originals or more, the
originals (the cover's words only confirm); else the words on the covers
(core/model_words.py). The models screen's choices win; one other than the
model read stays amber until pressed again. No Flask: tested directly."""

import dataclasses
from collections import Counter
from collections.abc import Mapping
from pathlib import Path

from ..core.model_words import OTHER, ModelReading, orden_modelo, read_models
from ..core.originals import exam_models, model_files
from .registro import Tipo
from .state import AppState


def lecturas_palabras(state: AppState, boundaries: list[int]) -> dict[int, ModelReading]:
    """The covers' model words (core/model_words.py) for these splits,
    read once per set of splits and words (AppState.cache_palabras)."""
    clave = (tuple(boundaries), tuple(state.palabras_modelo))
    if state.cache_palabras is None or state.cache_palabras[0] != clave:
        state.cache_palabras = (clave, read_models(state.lineas_paginas, boundaries, state.palabras_modelo))
    return state.cache_palabras[1]


def nombre_modelo(archivo: str) -> str:
    """A model original's file name without the extension ("Modelo A.pdf"
    -> "Modelo A"): its name when its covers don't print one."""
    return Path(archivo).stem


def nombres_de_originales(state: AppState, boundaries: list[int],
                          palabras: Mapping[int, ModelReading] | None = None) -> dict[str, str]:
    """Each model original's name on screen and in the ZIPs: what its
    covers print ("Modelo B", core/model_words.py: the most common reading
    among the exams matched to it), else -- nothing read, or a name another
    original already takes -- its file name ("originalB.pdf" used to
    show as "originalB" while the cover said "Modelo B")."""
    if palabras is None:
        palabras = lecturas_palabras(state, boundaries)
    validos = modelos(state, boundaries)
    por_examen = exam_models(boundaries, state.coincidencias)
    leidos: dict[str, str | None] = {}
    for f in validos:
        lecturas = Counter(m for p, g in por_examen.items() if g == f and p in palabras
                           if (m := palabras[p].model) and m != OTHER)
        leidos[f] = lecturas.most_common(1)[0][0] if lecturas else None
    repetidos = {n for n, k in Counter(leidos.values()).items() if k > 1}
    tallos = {nombre_modelo(f) for f in validos}
    return {f: n if n and n not in repetidos and (n == nombre_modelo(f) or n not in tallos) else nombre_modelo(f)
            for f, n in leidos.items()}


def modelos(state: AppState, boundaries: list[int]) -> list[str]:
    """The exam models: originals given as the exam's whose first page an
    exam's cover matched. Never an "other sheet" (formulas...), and -- the
    safety net for a formula sheet dropped among the exam's originals --
    only files whose first page is a cover."""
    examen = {n for n, _ in state.originales}
    return [f for f in model_files(boundaries, state.coincidencias) if f in examen]


@dataclasses.dataclass(frozen=True)
class ModeloExamen:
    """An exam's model on the models screen."""

    modelo: str | None  # what it ends up as: the user's choice, else what was read
    leido: str | None  # from the originals, else from the cover's words (None: unread)
    dudoso: bool  # unread, or the cover's words disagree with its original -- until chosen; or chosen
    # other than what was read -- until chosen again (confirmed)
    elegido: bool  # chosen on the models screen
    distinto: bool  # chosen other than what was read, not confirmed
    caja: tuple[float, float, float, float] | None  # where the words were read, for the zoom


def lecturas_de_modelo(state: AppState, boundaries: list[int]) -> tuple[list[str], dict[int, ModeloExamen]]:
    """The models (alphabetically, «Otro» last) and each exam's -- only
    with two models or more ([] and {} otherwise: nothing to tell apart).
    The originals decide when two of them or more are models, the cover's
    words (core/model_words.py) only confirm: a cover whose words differ
    from what its original's other covers say is doubtful. Without
    originals, the words decide. The models screen's choices win."""
    palabras = lecturas_palabras(state, boundaries)
    validos = modelos(state, boundaries)
    discrepa: set[int] = set()
    leido: dict[int, str | None]
    if len(validos) >= 2:
        nombre = nombres_de_originales(state, boundaries, palabras)
        leido = {p: (nombre[f] if f in validos else None)
                 for p, f in exam_models(boundaries, state.coincidencias).items()}
        nombres = [nombre[f] for f in validos]
        for m in nombres:
            suyas = [p for p, v in leido.items() if v == m and p in palabras and palabras[p].model]
            habitual = Counter(palabras[p].model for p in suyas).most_common(1)
            discrepa |= {p for p in suyas if habitual and palabras[p].model != habitual[0][0]}
    elif palabras:
        leido = {p: palabras[p].model for p in boundaries}
        nombres = [m for m in dict.fromkeys(leido[p] for p in sorted(boundaries)) if m is not None]
    else:
        return [], {}
    nombres = sorted(nombres, key=orden_modelo)
    resultado = {}
    for p in boundaries:
        decision = state.decisiones.ver(Tipo.MODELO, p)
        elegido = decision is not None
        # A model chosen other than the one read (a misclick shows): amber
        # until pressed again.
        distinto = (decision is not None and leido.get(p) is not None and decision.valor != leido.get(p)
                    and not decision.confirmada)
        resultado[p] = ModeloExamen(
            modelo=decision.valor if decision is not None else leido.get(p),
            leido=leido.get(p),
            dudoso=distinto or (not elegido and (leido.get(p) is None or p in discrepa)),
            elegido=elegido,
            distinto=distinto,
            caja=palabras[p].box if p in palabras else None,
        )
    return nombres, resultado


def modelos_por_examen(state: AppState, boundaries: list[int]) -> dict[int, str | None]:
    """Each exam's model (start page -> model name, or None: "Sin modelo")
    -- only when there are two models or more: with one, there's nothing
    to tell apart (and a single ZIP)."""
    return {p: m.modelo for p, m in lecturas_de_modelo(state, boundaries)[1].items()}
