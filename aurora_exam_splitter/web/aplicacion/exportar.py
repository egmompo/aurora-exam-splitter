"""Exportar: the preview of the download as arranged, writing and zipping it
in one step, the files to download, and deleting them on «Volver»."""

from pathlib import Path

from ...core.exporter import write_exam_pdfs, write_special_cases, zip_output
from ..exportacion import distribuir, estructura, niveles, vista_previa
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


def _disposicion(state: AppState, pedida: dict | None):
    """This run's levels, the arrangement made valid for them, each exam's
    model, and the ZIPs as laid out (web/exportacion.py)."""
    plan = con_plan(state)
    modelos_examen = modelos_por_examen(state, plan.boundaries)
    disponibles = niveles(state.salida, bool(modelos_examen), state.con_grupos)
    arreglo = estructura(pedida, disponibles)
    zips = distribuir(plan, state.salida, modelos_examen, state.con_grupos, arreglo)
    return plan, modelos_examen, disponibles, arreglo, zips


def _quitadas(state: AppState) -> set[int]:
    revision = revision_paginas_blanco(state)
    return revision.removed_pages() if revision is not None else set()


def vista(state: AppState, pedida: dict | None = None) -> dict:
    """The Exportar screen for this arrangement (None: the default): the
    levels, each ZIP's tree and size, whether Moodle will take it."""
    _, _, disponibles, arreglo, zips = _disposicion(state, pedida)
    pdf = state.pdf
    assert pdf is not None, "hay plan, así que hay PDF"
    return vista_previa(zips, state.salida, arreglo, disponibles, pdf.bytes_per_page(), _quitadas(state))


def confirmar(state: AppState, pedida: dict | None = None) -> dict:
    """Writes and zips the download as arranged (`pedida`: the Exportar
    screen's levels, unused levels and ZIP point; None: the default), and
    the special cases apart."""
    quitadas = _quitadas(state)
    with state.lock:
        plan, modelos_examen, _, arreglo, zips = _disposicion(state, pedida)
        salida = state.salida
        pdf = state.pdf
        assert pdf is not None, "hay plan, así que hay PDF"
        # Where each exam's PDF went, by start page: (ZIP, its path in it),
        # for the report (web/informe.py).
        destinos: dict[int, tuple[str, str]] = {}
        try:
            borrar_salida(state)
            for k, z in enumerate(zips):
                carpeta = state.work_dir / CARPETA_SALIDA_NOMBRE / str(k)
                carpeta.mkdir(parents=True, exist_ok=True)  # an empty run still makes its ZIP
                write_exam_pdfs([(a.inicio, a.fin, carpeta / a.ruta) for a in z.archivos], pdf, skip=quitadas)
                state.zips.append(((None, None), zip_output(carpeta, state.work_dir / z.nombre)))
                for a in z.archivos:
                    destinos[a.inicio] = (z.nombre, a.ruta.as_posix())

            # Separate zip, only created if there's actually something to
            # put in it -- see exporter.write_special_cases()'s docstring.
            # (Without the assignment's table there are no Moodle ids to
            # miss: only exams without a student.)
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
            "num_pdf": sum(len(z.archivos) for z in zips),
            "salida": salida,
            "nombre_zip": zips[0].nombre,  # the first (or only) main ZIP
            "estructura": arreglo.como_dict(),
            # Every main ZIP, in order.
            "zips": [{"nombre": z.nombre, "num_pdf": len(z.archivos)} for z in zips],
            "num_casos_especiales": len(escritos_especiales),
            "num_paginas_quitadas": len(quitadas),
            "nombre_zip_casos_especiales": (
                state.zip_casos_especiales_path.name if state.zip_casos_especiales_path is not None else None
            ),
        }


def zip_principal(state: AppState, n: object = 0) -> Path:
    """The main ZIP number `n` (0 by default)."""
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
