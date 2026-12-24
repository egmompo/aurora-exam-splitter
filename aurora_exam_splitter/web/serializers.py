"""Converts core domain objects into the JSON shapes the frontend expects."""

import statistics
from bisect import bisect_right
from pathlib import Path

from ..core.blank_pages import (
    SHEET_KINDS,
    BlankPages,
    PageKind,
    parse_back_kind,
    parse_original_kind,
    parse_position_kind,
)
from ..core.model_words import orden_modelo
from ..core.split_plan import SplitPlan


def serialize_plan(plan: SplitPlan, modelos: dict[int, str | None] | None = None, *,
                   con_grupos: bool = False, salida: str = "moodle") -> dict:
    """`modelos`: each exam's model by start page (two models or more given
    as originals, web.modelos.modelos_por_examen); none otherwise. `con_grupos`:
    the course table gave class groups (each student's is in their record,
    core/roster.py). `salida`: what the Moodle tables make
    (AppState.salida) -- only with the assignment's table can a Moodle id
    be missing."""
    modelos = modelos or {}
    # The proposer (the names read) also gives each exam's best guesses (the
    # "Asignar a…" list's "Sugeridos") and the learned name zone (pre-drawn zoom).
    lector = plan.proposer
    examenes = []
    for stat in plan.stats():
        a = stat.assignment
        leida = lector.name_page(a.start_page, a.student.id_alumno)
        examenes.append(
            {
                "dudoso": plan.is_doubtful(a.start_page),
                # P(this exam is this student), 0..1, or None.
                "probabilidad": lector.probability(a.start_page, a.student.id_alumno),
                # Given by elimination: what's written there reads more like
                # a student another exam took (amber however likely).
                "por_descarte": lector.by_elimination(a.start_page, a.student.id_alumno),
                # The group written on it, read clearly, when it isn't its
                # student's (amber however likely), else None.
                "grupo_escrito_distinto": lector.group_contradiction(a.start_page, a.student.id_alumno),
                "pagina_inicio": a.start_page,
                "pagina_fin": a.end_page,
                # Where its student's name was read best (the assign card
                # opens there when the cover's name zone is empty).
                "pagina_nombre": leida,
                # Per front page of the exam: where its student's name and
                # the group were read, to frame on the assign card.
                "marcas": {
                    str(p): m for p in range(a.start_page, a.end_page, 2)
                    if (m := lector.marks_on_page(p, a.student.id_alumno))
                },
                "num_paginas": a.page_count,
                "atipico": stat.is_outlier,
                # Its model (the original its cover matched), or None.
                "modelo": modelos.get(a.start_page),
                # Its student's class group (course table given), or None.
                "grupo": a.student.grupo,
                "id_moodle": a.id_moodle,
                "alumno": {"id_alumno": a.student.id_alumno, "nombre": a.student.nombre},
            }
        )

    warnings = plan.warnings()
    # Full roster, alphabetical by name -- not exam order -- since this
    # backs the "Asignar a…" box on the assignment screen, where a reviewer
    # looks a student up by name, not by where they sat.
    alumnos = [
        {"id_alumno": s.id_alumno, "nombre": s.nombre, "grupo": s.grupo}
        for s in sorted(plan.roster, key=lambda s: s.nombre.lower())
    ]

    cortes = plan.split_stats()
    return {
        "boundaries": plan.boundaries,
        # The models in play, by name (orden_modelo), with how many exams
        # each (empty without two models or more).
        "modelos": [
            {"nombre": m, "examenes": sum(1 for v in modelos.values() if v == m)}
            for m in sorted({v for v in modelos.values() if v is not None}, key=orden_modelo)
        ],
        "examenes": examenes,
        # Every split's length and outlier flag, with or without a student
        # (without names, "examenes" is empty).
        "cortes": {str(p): {"num_paginas": n, "atipico": a} for p, (n, a) in cortes.items()},
        # The usual length (the median, the outlier rule's yardstick): an
        # outlier's card says how far off it is, and which way.
        "paginas_habituales": statistics.median(n for n, _ in cortes.values()) if cortes else None,
        # Every split's model, with or without a student (without names
        # the exams are exported numbered, by model: "examenes" is empty).
        "modelo_por_corte": {str(p): modelos.get(p) for p in plan.boundaries},
        # The course table gave groups: a ZIP or folder per group (and per model).
        "con_grupos": con_grupos,
        # "numerados" (no names read: no assign screen), "curso" or "moodle".
        "salida": salida,
        # Per exam start page (also for exams without a student, which
        # aren't in "examenes"): its best guesses, best first.
        "sugeridos": {str(p): lector.suggestions(p) for p in plan.boundaries},
        # ...and each suggestion's probability (0..1), when there are some.
        "probabilidades": {
            str(p): {i: lector.probability(p, i) for i in lector.suggestions(p)} for p in plan.boundaries
        },
        # The learned cover name zone, as page fractions [x0, y0, x1, y1]
        # (y over the whole page), or None.
        "zona_sugerida": lector.zone,
        "alumnos": alumnos,
        # Split edits reset assignments to a new proposal (see SplitPlan);
        # the split-review screen uses this to confirm before discarding them.
        # The exams whose student the user chose or confirmed, by first page.
        "asignaciones_manuales": plan.decided_pages(),
        "avisos": {
            "sin_id_moodle": warnings.sin_id_moodle if salida == "moodle" else [],
            "sin_examen": warnings.sin_examen,
        },
    }


# Names of page kinds as the review screen shows them.
NOMBRES_TIPO_PAGINA: dict[str, str] = {
    PageKind.COVER: "Portada",
    PageKind.COVER_BACK: "Reverso de la portada",
    PageKind.SHEET_FRONT: "Hoja de respuestas (cara)",
    PageKind.SHEET_BACK: "Hoja de respuestas (reverso)",
}


def nombre_tipo(kind: str, model_files: list[str], con_originales: bool) -> str:
    """A page kind's name on screen. Pages printed from an original: "Enunciado,
    página 2" for an exam model's own pages, "<file>, página 1" for another
    original (a formula sheet). With originals, a cover back none matched is
    unprinted."""
    reverso = parse_back_kind(kind)
    if reverso is not None:
        delante = nombre_tipo(reverso, model_files, con_originales)  # "Enunciado, página 3"
        return delante.replace(", página ", ", reverso de la página ")
    posicion = parse_position_kind(kind)
    if posicion is not None:  # the statement by look, without the originals
        hoja, modelo = posicion
        return f"Enunciado, página {2 * hoja + 1}" + (f" ({modelo})" if modelo else "")
    original = parse_original_kind(kind)
    if original is not None:
        archivo, pagina = original
        if archivo in model_files:
            return f"Enunciado, página {pagina + 1}"
        return f"{Path(archivo).stem}, página {pagina + 1}"
    if kind == PageKind.COVER_BACK and con_originales:
        return "Reverso de la portada (sin imprimir)"
    return NOMBRES_TIPO_PAGINA.get(kind, kind)


def serialize_blank_pages(paginas: BlankPages, plan: SplitPlan, *, modelos: dict[int, str | None] | None = None,
                          model_files: list[str] | None = None, con_originales: bool = False,
                          nombres_modelo: dict[str, str] | None = None) -> dict:
    """The blank-pages review screen. With the statement option: the cover
    (all removed or none, the user's explicit choice) and the statement page
    kinds (suggested, chosen, their offered pages), grouped -- with two
    exam models or more -- by model (`modelos`: each exam's model file by
    start page), kinds found in exams of several models (a formula sheet,
    an unprinted cover back) under "Todos los exámenes", each model under
    its name (`nombres_modelo`: file -> name, web.modelos.nombres_de_originales;
    else the file's); and per exam, the offered answer-sheet faces. Only blank and doubtful pages are offered
    (BlankPages.candidates)."""
    modelos = modelos or {}
    model_files = model_files or []
    nombres_modelo = nombres_modelo or {}
    alumno_de = {a.start_page: a.student.nombre for a in plan.assignments()}
    candidatos = paginas.candidates()
    inicios = sorted(paginas.boundaries)

    def examen_de(p: int) -> int:
        # A bisection: this ran once per page and exam -- with 349 exams,
        # most of a cleaning click's second (07).
        k = bisect_right(inicios, p)
        return inicios[k - 1] if k else 0

    def nombre(kind: str) -> str:
        return nombre_tipo(kind, model_files, con_originales)

    def pagina(c) -> dict:
        return {
            "pagina": c.page,
            "tipo": str(c.kind),
            "nombre_tipo": nombre(c.kind),
            "clase": str(c.mark_class),
            "quitar": c.remove,
            "decidida": c.decided,
            "marcas": c.score,
        }

    # Each offered page grouped once, by kind and by exam.
    por_tipo: dict[str, list] = {}
    por_examen: dict[int, list] = {}
    for c in candidatos:
        por_tipo.setdefault(c.kind, []).append(c)
        if c.kind in SHEET_KINDS:
            por_examen.setdefault(examen_de(c.page), []).append(c)
    tipos = []
    grupos: dict[str | None, list[str]] = {}
    varios_modelos = len(model_files) >= 2
    for tipo in paginas.statement_kinds():
        todas = paginas.pages_of(tipo)
        tipos.append(
            {
                "tipo": str(tipo),
                "nombre": nombre(tipo),
                "pagina_ejemplo": todas[0],
                "num_examenes": len(todas),
                "num_con_marcas": round(paginas.marked_share(tipo) * len(todas)),
                "sugerencia_quitar": paginas.suggested_kind_removal(tipo),
                "quitar": paginas.kind_removed(tipo),
                "paginas": [pagina(c) for c in por_tipo.get(tipo, [])],
            }
        )
        de_modelos = {modelos.get(examen_de(p)) for p in todas}
        grupo = next(iter(de_modelos)) if varios_modelos and len(de_modelos) == 1 else None
        grupos.setdefault(grupo, []).append(str(tipo))

    portadas = paginas.pages_of(PageKind.COVER) if paginas.statement else []
    return {
        "opciones": {"enunciado": paginas.statement, "hojas": paginas.sheets},
        "con_originales": con_originales,
        # Some statement choice came from the previous PDF of the session.
        "enunciado_como_antes": paginas.carried_kinds(),
        # The cover: kept unless the user removes every one (they carry the
        # student's name and grade).
        "portada": {"pagina_ejemplo": portadas[0], "num_examenes": len(portadas), "quitar": paginas.covers_removed()}
        if portadas else None,
        "tipos": tipos,
        # Common kinds first (None), then one group per model, by name.
        "grupos": [
            {"modelo": n, "tipos": ids}
            for n, ids in sorted(
                ((nombres_modelo.get(g, Path(g).stem) if g else None, ids) for g, ids in grupos.items()),
                key=lambda par: (par[0] is not None, orden_modelo(par[0] or "")),
            )
        ],
        "examenes": [
            {"pagina_inicio": inicio, "alumno": alumno_de.get(inicio), "paginas": hojas}
            for inicio in inicios
            if (hojas := [pagina(c) for c in por_examen.get(inicio, [])])
        ],
        "num_quitadas": len(paginas.removed_pages()),
    }
