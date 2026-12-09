"""How the export is split: which exams go to which ZIP (or folder of the
single ZIP), by class group and model, and in what order. One place for
both the export itself (POST /api/confirmar) and the Exportar screen's
preview (`previstos`, in every plan response). No Flask: tested directly."""

from dataclasses import dataclass

from ..core.model_words import orden_modelo
from ..core.split_plan import SplitPlan

SIN_GRUPO = "Sin grupo"  # exams whose student has no class group (course table given)
SIN_MODELO = "Sin modelo"  # exams without a model


@dataclass(frozen=True)
class Lote:
    """One ZIP, or one folder of the single ZIP: its group and model (None
    when not split that way) and its exams -- (number, start, end) when
    numbered, else ExamAssignment."""

    grupo: str | None
    modelo: str | None
    examenes: list


def lotes(plan: SplitPlan, salida: str, modelos: dict[int, str | None], con_grupos: bool, *,
          por_modelo: bool, por_grupo: bool) -> list[Lote]:
    """The parts, in order: groups by name («Sin grupo» last), then models
    by name («Sin modelo» last). `modelos`: each exam's model by start page
    (web.modelos.modelos_por_examen: empty without two models or more);
    `con_grupos`: the course table gave groups (each student's, in their
    record); `salida`: AppState.salida. Always at least one part."""
    modelos = modelos if por_modelo else {}

    def modelo_de(inicio: int) -> str | None:
        return (modelos.get(inicio) or SIN_MODELO) if modelos else None

    partes: dict[tuple[str | None, str | None], list] = {}
    if salida == "numerados":
        # No names: every exam, numbered by its place in the stack.
        fines = [*plan.boundaries[1:], plan.total_pages]
        for numero, (inicio, fin) in enumerate(zip(plan.boundaries, fines, strict=True), start=1):
            partes.setdefault((None, modelo_de(inicio)), []).append((numero, inicio, fin))
    else:
        for a in plan.assignments():
            grupo = (a.student.grupo or SIN_GRUPO) if con_grupos and por_grupo else None
            partes.setdefault((grupo, modelo_de(a.start_page)), []).append(a)
    if not partes:
        partes[(None, None)] = []
    orden = sorted({m for m in modelos.values() if m}, key=orden_modelo)
    claves = sorted(partes, key=lambda c: (c[0] == SIN_GRUPO, c[0] or "", c[1] == SIN_MODELO,
                                           orden.index(c[1]) if c[1] in orden else 0))
    return [Lote(g, m, partes[(g, m)]) for g, m in claves]


def escritos(lote: Lote, salida: str) -> int:
    """How many PDFs a part gets: for Moodle, only exams with a Moodle id
    (the rest go to the special cases, exporter.write_special_cases)."""
    if salida == "moodle":
        return sum(1 for a in lote.examenes if a.id_moodle is not None)
    return len(lote.examenes)


def previstos(plan: SplitPlan, salida: str, modelos: dict[int, str | None], con_grupos: bool) -> dict:
    """The Exportar screen's preview, for each choice of its options:
    "gm" (by group and model), "g", "m" and "" (neither) -> the parts as
    [{grupo, modelo, n}], n the PDFs each gets."""
    return {
        ("g" if g else "") + ("m" if m else ""): [
            {"grupo": lote.grupo, "modelo": lote.modelo, "n": escritos(lote, salida)}
            for lote in lotes(plan, salida, modelos, con_grupos, por_modelo=m, por_grupo=g)
        ]
        for g in (True, False) for m in (True, False)
    }
