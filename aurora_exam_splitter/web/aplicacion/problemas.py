"""The problems screen (splitting by problem, asked for on upload): which
problem each answer sheet holds, for the current splits, and the user's
choices. The readings come from core/problems.py: each page's «Problema»
box read once during the analysis (AppState.cajas_problema), the rest from
its OCR lines, again for whatever the list is now.

Per exam, its fronts (odd pages from its cover; each back goes with its
front) are either the statement's -- printed: matched to an original, or
without them alike in nearly every exam (problems.statement_fronts) --,
each going where its kind's destination says («Enunciado» by default, or a
list item: a test printed in the statement), or answer sheets, decided by
the block model (problems.posteriors) unless the user chose."""

from collections.abc import Sequence

from ...core import problems
from ...core.blank_pages import original_kind, position_kind
from ...core.originals import model_files
from ..exportacion import ENUNCIADO, OTROS, RESPUESTAS
from ..pipeline import enunciado_por_aspecto
from ..registro import Tipo
from ..serializers import nombre_tipo
from ..state import AppState
from .comun import Rechazo, con_plan, guardar_deshacer, instantanea, revision_paginas_blanco

SUGERIDOS = 3
"""Problems offered first in a sheet's «Asignar a…» box, likeliest first."""

_VACIA = problems.FrontReading(None, None, None, None, False, None)


def activo(state: AppState) -> bool:
    """Splitting asked for on upload: by problem, or the statement apart."""
    return state.problemas is not None or state.enunciado_aparte


def _con_problemas(state: AppState):
    plan = con_plan(state)
    if not activo(state):
        raise Rechazo("No se pidió separar los exámenes.", 404)
    return plan


def _examenes(state: AppState) -> list[tuple[int, int]]:
    plan = con_plan(state)
    fines = [*plan.boundaries[1:], plan.total_pages]
    return list(zip(plan.boundaries, fines, strict=True))


def _lecturas(state: AppState, items: Sequence[str]) -> dict[int, problems.FrontReading]:
    """Every candidate page's readings for this list and its names (cached)."""
    dado = state.conjunto_problemas
    nombres = dado.names_of() if dado is not None and dado.items == list(items) else {}
    clave = (tuple(items), tuple(sorted(nombres.items())))
    if state.cache_problemas is not None and state.cache_problemas[0] == clave:
        return state.cache_problemas[1]
    lecturas = {p: problems.read_front(state.lineas_paginas.get(p, []), caja, items, nombres)
                for p, caja in state.cajas_problema.items()}
    state.cache_problemas = (clave, lecturas)
    return lecturas


def _quitadas(state: AppState) -> set[int]:
    """The pages the cleaning removes (none without it): never shown here.
    Read as built (abrir builds it): the actions run under the state's lock."""
    revision, plan = state.paginas_blanco, state.plan
    if revision is None or plan is None or not state.quitar_paginas or revision.boundaries != plan.boundaries:
        return set()
    return revision.removed_pages()


def conjunto(state: AppState) -> problems.ProblemSet:
    """The problems as the editor gave them; else (numbers found, the
    statement apart) one name and one file each."""
    dado = state.conjunto_problemas
    items = lista(state)
    if dado is not None and dado.items == items:
        return dado
    return problems.one_file_each(items)


def lista(state: AppState) -> list[str]:
    """The list given, else the numbers read in the box in two exams or
    more; with the statement apart, just «Respuestas»."""
    if state.enunciado_aparte:
        return [RESPUESTAS]
    if state.problemas:
        return state.problemas
    lecturas = _lecturas(state, problems.DIGITS)
    return problems.numbers_read([[lecturas.get(p, _VACIA) for p in range(inicio, fin, 2)]
                                  for inicio, fin in _examenes(state)])


def _impresas(state: AppState) -> dict[int, str]:
    """The statement's fronts, each with its kind: by print with the
    originals (an exam model's page, or another printed sheet's, wherever it
    is), else by look at each exam's start within each model ("Enunciado,
    página N"; pipeline.enunciado_por_aspecto: the cleaning's too, so both
    screens agree)."""
    examenes = _examenes(state)
    if state.coincidencias:
        return {p: original_kind(m.file, m.page) for inicio, fin in examenes for p in range(inicio, fin, 2)
                if (m := state.coincidencias.get(p)) is not None}
    frentes = enunciado_por_aspecto(state, con_plan(state).boundaries)
    return {**{inicio: position_kind(0) for inicio, _ in examenes}, **frentes}


def _nombre_clase(state: AppState, clase: str) -> str:
    modelos = model_files(con_plan(state).boundaries, state.coincidencias)
    return nombre_tipo(clase, modelos, True)


def decidir(state: AppState) -> dict:
    """Every exam's pages by problem, for the current splits: the screen's
    data, and what the export splits by (`paginas`: page -> its problems)."""
    items = lista(state)
    aparte = state.enunciado_aparte  # every answer sheet to «Respuestas», nothing read
    lecturas = {} if aparte else _lecturas(state, items)
    impresas = _impresas(state)
    destinos_validos = {ENUNCIADO, OTROS, *items}
    examenes = []
    paginas: dict[int, tuple[str, ...]] = {}
    quitadas = _quitadas(state)
    de_pagina = state.decisiones.valores(Tipo.PROBLEMA)
    confirmados = state.decisiones.valores(Tipo.PROBLEMA_CONFIRMADO)
    de_clase = state.decisiones.valores(Tipo.DESTINO)
    separadas = state.decisiones.valores(Tipo.PAGINA_SEPARADA)
    propuestas: dict[int, tuple[str, ...]] = {}  # each page's, whatever was chosen for it
    for inicio, fin in _examenes(state):
        frentes = list(range(inicio, fin, 2))
        respuestas = [p for p in frentes if p not in impresas and p not in quitadas]
        post = ([None] * len(respuestas) if aparte
                else problems.posteriors([problems.evidence(lecturas.get(p, _VACIA), items) for p in respuestas]))
        hojas: list[dict] = []
        tiene: set[str] = set()
        for p, q in zip(respuestas, post, strict=True):
            lectura = lecturas.get(p, _VACIA)
            dos = None if aparte else problems.two_problems(lectura)
            duda_lectura = None if q is None else problems.doubt(lectura, q)
            if q is None:
                propuestos: tuple[str, ...] = (RESPUESTAS,)
            elif dos and all(x in items for x in dos):
                propuestos = dos
            elif duda_lectura == "sin problema":
                propuestos = ()  # no guess: the likeliest still lead its «Asignar a…»
            else:
                propuestos = (items[int(q.argmax())],)
            propuestas[p] = propuestos
            elegido = p in de_pagina  # the user's, even none (its pills all removed)
            elegidos = tuple(x for x in de_pagina.get(p, ()) if x in destinos_validos)
            if elegido and not elegidos:
                propuestos, duda = (), "sin problema"
            elif elegidos:
                duda = None
            elif p in confirmados and propuestos:
                duda = None
            elif len(propuestos) == 2:
                duda = "dos problemas"
            else:
                duda = duda_lectura
            orden = [] if q is None else sorted(range(len(items)), key=lambda i: -q[i])[:SUGERIDOS]
            tiene.update(elegidos or propuestos)
            hojas.append({
                "pagina": p,
                "problemas": list(elegidos or propuestos),
                "elegido": elegido,
                "duda": duda,
                "sugeridos": [] if q is None else [[items[i], round(float(q[i]) * 100)] for i in orden],
                "con_reverso": p + 1 < fin and p + 1 not in quitadas,
            })
            paginas[p] = elegidos or propuestos
        # An answer sheet's back whose front the cleaning removed (a sheet
        # scanned the other way up) takes its place: a sheet of its own,
        # «Sin problema» until given one (backs aren't read).
        for f in frentes:
            b = f + 1
            if f in quitadas and f not in impresas and b < fin and b not in quitadas:
                elegidos = tuple(x for x in de_pagina.get(b, ()) if x in destinos_validos)
                tiene.update(elegidos)
                hojas.append({"pagina": b, "problemas": list(elegidos), "elegido": b in de_pagina,
                              "duda": None if elegidos else "sin problema", "sugeridos": [],
                              "con_reverso": False, "reverso": True})
                paginas[b] = elegidos
        hojas.sort(key=lambda h: h["pagina"])
        enunciado = []
        destino_impreso: dict[int, str] = {}
        for p in frentes:
            if p in impresas:
                # the panel's destination for its kind, unless this exam's own (one sheet)
                propio = [x for x in de_pagina.get(p, ()) if x in destinos_validos]
                propuestas[p] = (de_clase.get(impresas[p], ENUNCIADO),)
                destino = propio[0] if propio else propuestas[p][0]
                destino = destino if destino in destinos_validos else ENUNCIADO
                destino_impreso[p] = destino
                if p in quitadas:
                    continue
                enunciado.append({"pagina": p, "clase": impresas[p], "destino": destino, "propio": bool(propio),
                                  "separada": p in separadas or bool(propio)})
                paginas[p] = (destino,)
                tiene.add(destino)
        # Each back follows its front, unless given its own problem (the
        # bonus on the back of problem 5's sheet, or of the cover).
        reversos = []
        for f in frentes:
            b = f + 1
            if b >= fin or b in quitadas or (f in quitadas and f not in impresas):
                continue
            propuestas[b] = paginas.get(f, ())
            propios = tuple(x for x in de_pagina.get(b, ()) if x in destinos_validos)
            if propios:
                paginas[b] = propios
                tiene.update(propios)
            elif f in quitadas:
                # a printed front removed, its back kept (a mark on the blank
                # back of the statement's last sheet): still its statement's
                paginas[b] = (destino_impreso[f],)
                tiene.add(destino_impreso[f])
            if propios or b in separadas:  # shown only once separated (from the magnifier)
                reversos.append({"pagina": b, "frente": f, "problemas": list(propios or paginas.get(f, ())),
                                 "propio": bool(propios)})
        faltan = [x for x in items if x not in tiene]
        examenes.append({"inicio": inicio, "enunciado": enunciado, "hojas": hojas, "faltan": faltan,
                         "reversos": reversos, "quitadas": sorted(p for p in quitadas if inicio <= p < fin)})
    clases: dict[str, dict] = {}
    for p, clase in sorted(impresas.items()):
        if p in quitadas:
            continue
        c = clases.setdefault(clase, {"clase": clase, "nombre": _nombre_clase(state, clase), "pagina_ejemplo": p,
                                      "num_examenes": 0,
                                      "destino": de_clase.get(clase, ENUNCIADO)})
        c["num_examenes"] += 1
    cuentas = {x: sum(x in {y for p in range(inicio, fin) if p not in quitadas for y in paginas.get(p, ())}
                      for inicio, fin in _examenes(state)) for x in items}
    return {
        "lista": items,
        "lista_dada": state.problemas != [],
        # the editor's: each problem's names, the files they go to
        **conjunto(state).as_dict(),
        "modo": "enunciado" if aparte else "problemas",
        "cuentas": cuentas,
        "paginas_enunciado": list(clases.values()),
        "examenes": examenes,
        "paginas": {p: list(v) for p, v in paginas.items()},
        "propuestas": propuestas,
    }


def abrir(state: AppState) -> dict:
    """The screen on arriving (GET /api/problemas): the cleaning's review
    for the current splits built first, so its removed pages are left out."""
    _con_problemas(state)
    revision_paginas_blanco(state)
    return vista(state)


def vista(state: AppState) -> dict:
    """The problems screen's data (GET /api/problemas)."""
    _con_problemas(state)
    return _para_la_pantalla(decidir(state))


def _para_la_pantalla(datos: dict) -> dict:
    return {k: v for k, v in datos.items() if k not in ("paginas", "propuestas")}


def _hoja(state: AppState, pagina: object) -> int:
    """`pagina` as an answer sheet's front of the current splits."""
    if _clase_de_pagina(state, pagina) != "hoja":
        raise Rechazo("Esa página no es una hoja de respuestas.")
    return pagina  # type: ignore[return-value]  # checked: an int


def _clase_de_pagina(state: AppState, pagina: object) -> str | None:
    """What a page of the current splits is here: an answer sheet's front
    («hoja»), a statement sheet's front («enunciado»), any sheet's back
    («reverso»); None outside every exam."""
    if not isinstance(pagina, int) or isinstance(pagina, bool):
        raise Rechazo("Falta la página.")
    quitadas = _quitadas(state)
    if pagina in quitadas:
        raise Rechazo("Esa página se quita en la limpieza.")
    for inicio, fin in _examenes(state):
        if inicio <= pagina < fin:
            if (pagina - inicio) % 2:
                delante = pagina - 1
                return "hoja" if delante in quitadas and delante not in _impresas(state) else "reverso"
            return "enunciado" if pagina in _impresas(state) else "hoja"
    return None


def elegir(state: AppState, pagina: object, elegidos: object) -> dict:
    """A sheet's problem(s), chosen in its «Asignar a…» box or by dragging a
    pill onto it: one, or two on one sheet (in the order written);
    «Enunciado» -- a statement page without the originals, not recognised
    as one --; «Otros» (a draft: no problem's, to «-otros.pdf»); or none
    (its pills removed: «Sin problema»)."""
    _con_problemas(state)
    with state.lock:
        clase = _clase_de_pagina(state, pagina)
        if clase is None:
            raise Rechazo("Esa página no es de ningún examen.")
        p = int(pagina)  # type: ignore[call-overload]  # checked: an int
        validos = {*lista(state), ENUNCIADO, OTROS}
        if (not isinstance(elegidos, list) or len(elegidos) > (1 if clase == "enunciado" else 2)
                or len(set(elegidos)) != len(elegidos)
                or any(x not in validos for x in elegidos)
                or (len(elegidos) > 1 and ({ENUNCIADO, OTROS} & set(elegidos)))):
            raise Rechazo("Elige uno o dos problemas de la lista.")
        antes = instantanea(state)
        if not elegidos and clase != "hoja":
            # a back follows its front again, a statement sheet its kind's destination
            state.decisiones.quitar(Tipo.PROBLEMA, p)
        else:
            state.decisiones.decidir(Tipo.PROBLEMA, p, tuple(elegidos))
        state.decisiones.quitar(Tipo.PROBLEMA_CONFIRMADO, p)
        datos = decidir(state)
        if state.decisiones.ver(Tipo.PROBLEMA, p) is not None:
            state.decisiones.con_propuesta(Tipo.PROBLEMA, p, datos["propuestas"].get(p, ()))
        return {**_para_la_pantalla(datos), "deshacer": guardar_deshacer(state, antes)}


def confirmar(state: AppState, pagina: object) -> dict:
    """A sheet's proposal accepted as it is («Confirmar»); a sheet without
    one has nothing to accept (it's given one, or «Otros»)."""
    _con_problemas(state)
    with state.lock:
        p = _hoja(state, pagina)
        hoja = next(h for e in decidir(state)["examenes"] for h in e["hojas"] if h["pagina"] == p)
        if not hoja["problemas"]:
            raise Rechazo("Esta hoja no tiene problema: elige uno, u «Otras hojas».")
        antes = instantanea(state)
        state.decisiones.decidir(Tipo.PROBLEMA_CONFIRMADO, p)
        return {**vista(state), "deshacer": guardar_deshacer(state, antes)}


def destino_enunciado(state: AppState, clase: object, destino: object) -> dict:
    """Where a statement page kind goes, for every exam: «Enunciado» or a
    list item (a test printed in the statement)."""
    _con_problemas(state)
    with state.lock:
        if clase not in set(_impresas(state).values()):
            raise Rechazo("Esa página del enunciado no existe.")
        if destino != ENUNCIADO and destino not in lista(state):
            raise Rechazo("Ese destino no está en la lista.")
        antes = instantanea(state)
        state.decisiones.decidir(Tipo.DESTINO, str(clase), str(destino), ENUNCIADO)
        return {**vista(state), "deshacer": guardar_deshacer(state, antes)}


def separar(state: AppState, pagina: object, separar: object) -> dict:
    """A back or a statement sheet shown as a card of its own («Separar esta
    página», from the magnifier), to give it its own problem; joined again
    («Juntar con su hoja») it's hidden -- unless it has its own problem."""
    _con_problemas(state)
    with state.lock:
        clase = _clase_de_pagina(state, pagina)
        if clase not in ("reverso", "enunciado"):
            raise Rechazo("Solo se separan los reversos y las hojas del enunciado.")
        p = int(pagina)  # type: ignore[call-overload]  # checked: an int
        antes = instantanea(state)
        if separar:
            state.decisiones.decidir(Tipo.PAGINA_SEPARADA, p)
        else:
            state.decisiones.quitar(Tipo.PAGINA_SEPARADA, p)
        return {**vista(state), "deshacer": guardar_deshacer(state, antes)}


def cambiar_lista(state: AppState, datos: object) -> dict:
    """The problems changed on the problems screen («Cambiar», the
    editor): every sheet proposed again from the same readings (nothing
    read again); choices of problems no longer listed are left out, the
    others kept."""
    _con_problemas(state)
    if state.enunciado_aparte:
        raise Rechazo("Con el enunciado aparte no hay lista de problemas.")
    if not isinstance(datos, dict):
        raise Rechazo("Faltan los problemas.", campo="problemas")
    try:
        nuevo = problems.problem_set(datos.get("nombres"), datos.get("archivos"))
    except problems.ProblemListError as exc:
        raise Rechazo(str(exc), campo="problemas") from exc
    with state.lock:
        state.problemas = nuevo.items
        state.conjunto_problemas = nuevo
        return vista(state)
