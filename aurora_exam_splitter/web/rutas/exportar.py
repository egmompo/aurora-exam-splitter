"""Exportar: writing and zipping the output in one step (by model, group,
or one ZIP), the downloads, and deleting them on «Volver»."""

import shutil
from pathlib import Path

from flask import Blueprint, jsonify, request, send_file

from ...core.exporter import (
    write_moodle_folders,
    write_named_pdfs,
    write_numbered_pdfs,
    write_special_cases,
    zip_output,
)
from ...core.ids import sanitize_filename
from ..modelos import modelos_por_examen
from ..serializers import orden_modelo
from .comun import (
    CARPETA_CASOS_ESPECIALES_NOMBRE,
    CARPETA_SALIDA_NOMBRE,
    borrar_salida,
    error,
    estado,
    requiere_plan,
    revision_paginas_blanco,
)

bp = Blueprint("exportar", __name__)



SIN_GRUPO = "Sin grupo"  # the ZIP of exams whose student has no class group (course table given)


SIN_MODELO = "Sin modelo"  # the ZIP (or folder) of exams without a model


# The single ZIP's name, by what the Moodle tables make (AppState.salida).
NOMBRE_ZIP = {
    "numerados": "aurora_examenes.zip",
    "curso": "aurora_por_estudiante.zip",
    "moodle": "aurora_salida.zip",
}


@bp.post("/api/confirmar")
@requiere_plan
def confirmar():
    state = estado()

    revision = revision_paginas_blanco()
    quitadas = revision.removed_pages() if revision is not None else set()
    # How to organise the download (the confirm screen's options): split
    # by model and/or by group, and one ZIP per part (each ready for
    # Moodle) or a single ZIP with a folder per part (for grading:
    # modelo/grupo/<the students' Moodle folders>). Defaults: both, one
    # ZIP per part.
    opciones = request.get_json(silent=True) or {}
    separar_modelo = opciones.get("separar_modelo", True) is not False
    separar_grupo = opciones.get("separar_grupo", True) is not False
    un_zip = opciones.get("un_zip") is True
    with state.lock:
        salida = state.salida
        # Without the assignment's table nothing goes to Moodle's bulk
        # upload: always a single ZIP, a folder per part.
        un_zip = un_zip or salida != "moodle"
        asignaciones = state.plan.assignments()
        # One ZIP per exam model when there are several (for grading by
        # model), and per class group when the course table
        # was given: each ready for the
        # same Moodle assignment. An exam without a model goes to a "Sin
        # modelo" ZIP, one whose student has no group to a "Sin grupo"
        # one (both still ready for Moodle).
        # Otherwise one ZIP, as always.
        modelos = modelos_por_examen(state, state.plan.boundaries) if separar_modelo else {}

        def modelo_de(inicio: int) -> str | None:
            return (modelos.get(inicio) or SIN_MODELO) if modelos else None

        lotes: dict[tuple[str | None, str | None], list] = {}
        if salida == "numerados":
            # No names: every exam, numbered by its place in the stack.
            fines = [*state.plan.boundaries[1:], state.plan.total_pages]
            for numero, (inicio, fin) in enumerate(zip(state.plan.boundaries, fines, strict=True), start=1):
                lotes.setdefault((None, modelo_de(inicio)), []).append((numero, inicio, fin))
        else:
            for a in asignaciones:
                grupo = state.grupos.get(a.student.id_alumno, SIN_GRUPO) if state.grupos and separar_grupo else None
                lotes.setdefault((grupo, modelo_de(a.start_page)), []).append(a)
        if not lotes:
            lotes[(None, None)] = []
        orden_modelos = sorted({m for m in modelos.values() if m}, key=orden_modelo)
        claves = sorted(lotes, key=lambda c: (c[0] == SIN_GRUPO, c[0] or "", c[1] == SIN_MODELO,
                                              orden_modelos.index(c[1]) if c[1] in orden_modelos else 0))

        pdf = state.pdf
        assert pdf is not None, "hay plan, así que hay PDF"

        def escribir(lote: list, out_dir: Path) -> list[Path]:
            if salida == "numerados":
                return write_numbered_pdfs(lote, pdf, out_dir, skip=quitadas)
            if salida == "curso":
                return write_named_pdfs(lote, pdf, out_dir, skip=quitadas)
            return write_moodle_folders(lote, pdf, out_dir, skip=quitadas)

        try:
            for _, ruta in state.zips:
                ruta.unlink(missing_ok=True)
            state.zips = []
            shutil.rmtree(state.work_dir / CARPETA_SALIDA_NOMBRE, ignore_errors=True)
            escritos_por_zip = []
            carpetas: list[dict] = []  # a single ZIP's folders: [{grupo, modelo, num_carpetas}]
            if un_zip and (len(claves) > 1 or salida != "moodle"):
                raiz = state.work_dir / CARPETA_SALIDA_NOMBRE / "todo"
                for grupo, modelo in claves:
                    out_dir = raiz.joinpath(*(sanitize_filename(x) for x in (modelo, grupo) if x))
                    escritos = escribir(lotes[(grupo, modelo)], out_dir)
                    if grupo or modelo:
                        carpetas.append({"grupo": grupo, "modelo": modelo, "num_carpetas": len(escritos)})
                    escritos_por_zip.append(len(escritos))
                nombre = NOMBRE_ZIP[salida]
                state.zips.append(((None, None), zip_output(raiz, state.work_dir / nombre)))
                escritos_por_zip = [sum(escritos_por_zip)]
            else:
                for grupo, modelo in claves:
                    partes = [sanitize_filename(x) for x in (grupo, modelo) if x]
                    subcarpeta = "_".join(partes) or "todos"
                    out_dir = state.work_dir / CARPETA_SALIDA_NOMBRE / subcarpeta
                    escritos = escribir(lotes[(grupo, modelo)], out_dir)
                    nombre = (f"aurora_{subcarpeta}.zip" if partes
                              else "aurora_salida.zip")
                    state.zips.append(((grupo, modelo), zip_output(out_dir, state.work_dir / nombre)))
                    escritos_por_zip.append(len(escritos))
            written = sum(escritos_por_zip)

            # Separate zip, only created if there's actually something to
            # put in it -- see exporter.write_special_cases()'s docstring
            # for why this never gets merged into the main zip above.
            # (Without the assignment's table there are no Moodle ids to
            # miss: only exams without a student or a model.)
            especiales_dir = state.work_dir / CARPETA_CASOS_ESPECIALES_NOMBRE
            shutil.rmtree(especiales_dir, ignore_errors=True)
            escritos_especiales = [] if salida == "numerados" else write_special_cases(
                asignaciones if salida == "moodle" else [], state.plan.unassigned_splits(), state.pdf,
                especiales_dir, skip=quitadas,
            )
            if escritos_especiales:
                zip_especiales_destino = state.work_dir / "aurora_casos_especiales.zip"
                state.zip_casos_especiales_path = zip_output(especiales_dir, zip_especiales_destino)
            else:
                state.zip_casos_especiales_path = None
        except OSError as exc:
            return error(f"No se pudo generar el archivo .zip: {exc}")

        return jsonify(
            {
                "ok": True,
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
                    state.zip_casos_especiales_path.name
                    if state.zip_casos_especiales_path is not None
                    else None
                ),
            }
        )


@bp.get("/api/descargar-zip")
def descargar_zip():
    """The main ZIP number `n` (0 by default; one per model when there
    are several)."""
    state = estado()
    try:
        n = int(request.args.get("n", 0))
    except ValueError:
        return error("Petición no válida.")
    if not 0 <= n < len(state.zips) or not state.zips[n][1].exists():
        return error("Todavía no se ha generado el archivo .zip.", 404)
    ruta = state.zips[n][1]
    return send_file(ruta, as_attachment=True, download_name=ruta.name)


@bp.get("/api/descargar-zip-casos-especiales")
def descargar_zip_casos_especiales():
    state = estado()
    if state.zip_casos_especiales_path is None or not state.zip_casos_especiales_path.exists():
        return error("Todavía no se ha generado el archivo .zip de casos especiales.", 404)
    return send_file(
        state.zip_casos_especiales_path,
        as_attachment=True,
        download_name=state.zip_casos_especiales_path.name,
    )


@bp.post("/api/confirmar/limpiar")
def limpiar_confirmacion():
    """Deletes the per-student output folders and both zips (main +
    special cases), if they exist. Called by the review/confirm
    screen's 'Volver' and 'Volver a la pantalla principal' buttons -- both leave that
    screen unconditionally (whether or not a zip was ever generated),
    so this is a best-effort, idempotent cleanup rather than something
    gated on state.plan or either zip path being set.
    """
    state = estado()
    with state.lock:
        borrar_salida(state)
    return jsonify({"ok": True})
