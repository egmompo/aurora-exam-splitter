"""Exportar: writing and zipping the output in one step (by model, group, or
one ZIP), the files to download, and deleting them on «Volver»."""

from pathlib import Path

from ...core.exporter import (
    write_moodle_folders,
    write_named_pdfs,
    write_numbered_pdfs,
    write_special_cases,
    zip_output,
)
from ...core.ids import sanitize_filename
from ..exportacion import Lote, escritos, lotes
from ..informe import escribir_xlsx, informe, nombre_de_pagina
from ..modelos import modelos_por_examen
from ..state import AppState
from .comun import (
    CARPETA_CASOS_ESPECIALES_NOMBRE,
    CARPETA_SALIDA_NOMBRE,
    NOMBRE_INFORME,
    Rechazo,
    borrar_salida,
    con_plan,
    revision_paginas_blanco,
)

# The single ZIP's name, by what the Moodle tables make (AppState.salida).
NOMBRE_ZIP = {
    "numerados": "aurora_examenes.zip",
    "curso": "aurora_por_estudiante.zip",
    "moodle": "aurora_salida.zip",
}


def confirmar(state: AppState, separar_modelo: bool = True, separar_grupo: bool = True,
              un_zip: bool = False) -> dict:
    """Writes and zips the output. How to organise it (the Exportar
    screen's options): split by model and/or by group, and one ZIP per
    part (each ready for Moodle) or a single ZIP with a folder per part
    (for grading: modelo/grupo/<the students' Moodle folders>)."""
    plan = con_plan(state)
    revision = revision_paginas_blanco(state)
    quitadas = revision.removed_pages() if revision is not None else set()
    with state.lock:
        salida = state.salida
        # Without the assignment's table nothing goes to Moodle's bulk
        # upload: always a single ZIP, a folder per part.
        un_zip = un_zip or salida != "moodle"
        # One part per exam model when there are several (for grading by
        # model), and per class group when the course table was given
        # (web/exportacion.py: the parts and their order).
        modelos_examen = modelos_por_examen(state, plan.boundaries)
        partes = lotes(plan, salida, modelos_examen, state.con_grupos,
                       por_modelo=separar_modelo, por_grupo=separar_grupo)
        pdf = state.pdf
        assert pdf is not None, "hay plan, así que hay PDF"

        # Where each exam's PDF went, by start page: (ZIP, its path in it),
        # for the report (web/informe.py).
        destinos: dict[int, tuple[str, str]] = {}

        def escribir(lote: Lote, out_dir: Path, raiz: Path, nombre_zip: str) -> int:
            if salida == "numerados":
                rutas = write_numbered_pdfs(lote.examenes, pdf, out_dir, skip=quitadas)
                inicios = [inicio for _, inicio, _ in lote.examenes]
            elif salida == "curso":
                rutas = write_named_pdfs(lote.examenes, pdf, out_dir, skip=quitadas)
                inicios = [a.start_page for a in lote.examenes]
            else:  # only those with a Moodle id: the rest are special cases
                rutas = write_moodle_folders(lote.examenes, pdf, out_dir, skip=quitadas)
                inicios = [a.start_page for a in lote.examenes if a.id_moodle is not None]
            for inicio, ruta in zip(inicios, rutas, strict=True):
                destinos[inicio] = (nombre_zip, ruta.relative_to(raiz).as_posix())
            return escritos(lote, salida)

        try:
            borrar_salida(state)
            escritos_por_zip = []
            carpetas: list[dict] = []  # a single ZIP's folders: [{grupo, modelo, num_carpetas}]
            if un_zip and (len(partes) > 1 or salida != "moodle"):
                raiz = state.work_dir / CARPETA_SALIDA_NOMBRE / "todo"
                for lote in partes:
                    carpeta = raiz.joinpath(*(sanitize_filename(x) for x in (lote.modelo, lote.grupo) if x))
                    n = escribir(lote, carpeta, raiz, NOMBRE_ZIP[salida])
                    if lote.grupo or lote.modelo:
                        carpetas.append({"grupo": lote.grupo, "modelo": lote.modelo, "num_carpetas": n})
                    escritos_por_zip.append(n)
                state.zips.append(((None, None), zip_output(raiz, state.work_dir / NOMBRE_ZIP[salida])))
                escritos_por_zip = [sum(escritos_por_zip)]
            else:
                for lote in partes:
                    nombres = [sanitize_filename(x) for x in (lote.grupo, lote.modelo) if x]
                    subcarpeta = "_".join(nombres) or "todos"
                    out_dir = state.work_dir / CARPETA_SALIDA_NOMBRE / subcarpeta
                    nombre = f"aurora_{subcarpeta}.zip" if nombres else "aurora_salida.zip"
                    escritos_por_zip.append(escribir(lote, out_dir, out_dir, nombre))
                    state.zips.append(((lote.grupo, lote.modelo), zip_output(out_dir, state.work_dir / nombre)))
            written = sum(escritos_por_zip)

            # Separate zip, only created if there's actually something to
            # put in it -- see exporter.write_special_cases()'s docstring
            # for why this never gets merged into the main zip above.
            # (Without the assignment's table there are no Moodle ids to
            # miss: only exams without a student or a model.)
            especiales_dir = state.work_dir / CARPETA_CASOS_ESPECIALES_NOMBRE
            sin_moodle = [a for a in plan.assignments() if a.id_moodle is None] if salida == "moodle" else []
            sin_estudiante = plan.unassigned_splits() if salida != "numerados" else []
            escritos_especiales = [] if salida == "numerados" else write_special_cases(
                sin_moodle, sin_estudiante, pdf, especiales_dir, skip=quitadas,
                page_name=lambda p: nombre_de_pagina(p, state.escaneos),
            )
            if escritos_especiales:
                zip_especiales_destino = state.work_dir / "aurora_casos_especiales.zip"
                state.zip_casos_especiales_path = zip_output(especiales_dir, zip_especiales_destino)
                # write_special_cases' order: no Moodle id, then no student.
                inicios = [a.start_page for a in sin_moodle] + [u.start_page for u in sin_estudiante]
                for inicio, ruta in zip(inicios, escritos_especiales, strict=True):
                    destinos[inicio] = (state.zip_casos_especiales_path.name, ruta.name)
            else:
                state.zip_casos_especiales_path = None
            state.informe = informe(plan, state.escaneos, quitadas, modelos_examen, destinos,
                                    con_nombres=salida != "numerados")
        except OSError as exc:
            raise Rechazo(f"No se pudo generar el archivo .zip: {exc}") from exc

        return {
            "num_carpetas_creadas": written,
            "salida": salida,
            "nombre_zip": state.zips[0][1].name,
            # A single ZIP with a folder per group and/or model: those
            # folders (empty otherwise).
            "carpetas": carpetas,
            # Every main ZIP: one, or one per group and/or model.
            "zips": [
                {"grupo": g, "modelo": m, "nombre": ruta.name, "num_carpetas": n}
                for ((g, m), ruta), n in zip(state.zips, escritos_por_zip, strict=True)
            ],
            "num_casos_especiales": len(escritos_especiales),
            "num_paginas_quitadas": len(quitadas),
            "nombre_zip_casos_especiales": (
                state.zip_casos_especiales_path.name if state.zip_casos_especiales_path is not None else None
            ),
        }


def zip_principal(state: AppState, n: object = 0) -> Path:
    """The main ZIP number `n` (0 by default; one per part when split)."""
    try:
        k = int(n)  # type: ignore[call-overload]
    except ValueError as exc:
        raise Rechazo("Petición no válida.") from exc
    if not 0 <= k < len(state.zips) or not state.zips[k][1].exists():
        raise Rechazo("Todavía no se ha generado el archivo .zip.", 404)
    return state.zips[k][1]


def informe_xlsx(state: AppState) -> Path:
    """The report of the last export (web/informe.py), as .xlsx: written
    now, from what that export made."""
    with state.lock:
        if state.informe is None:
            raise Rechazo("Todavía no se ha generado ningún ZIP.", 404)
        return escribir_xlsx(state.informe, state.work_dir / NOMBRE_INFORME)


def zip_casos_especiales(state: AppState) -> Path:
    if state.zip_casos_especiales_path is None or not state.zip_casos_especiales_path.exists():
        raise Rechazo("Todavía no se ha generado el archivo .zip de casos especiales.", 404)
    return state.zip_casos_especiales_path


def limpiar(state: AppState) -> None:
    """Deletes the output folders and every ZIP, if they exist. Exportar's
    «Volver» and «Volver a la pantalla principal» leave that screen
    whether or not a ZIP was ever made, so this is a best-effort,
    idempotent cleanup, not gated on a plan or a ZIP."""
    with state.lock:
        borrar_salida(state)
