"""Exportar: the preview of the download as arranged, writing and zipping it
in one step, the files to download, and deleting them on «Volver»."""

from pathlib import Path, PurePosixPath

from ...core.exporter import write_exam_pdfs, zip_output
from ...core.problems import file_suffix
from ..exportacion import (
    ENUNCIADO,
    OTROS,
    Secciones,
    casos_especiales,
    distribuir,
    estructura,
    niveles,
    por_problemas,
    vista_previa,
)
from ..informe import columna_problema, escribir_xlsx, informe, nombre_de_pagina
from ..modelos import modelos_por_examen
from ..state import AppState
from . import problemas
from .comun import (
    CARPETA_CASOS_ESPECIALES_NOMBRE,
    CARPETA_SALIDA_NOMBRE,
    NOMBRE_INFORME,
    Rechazo,
    borrar_salida,
    con_plan,
    revision_paginas_blanco,
)


def _disposicion(state: AppState, pedida: dict | None, quitadas: set[int]):
    """This run's levels, the arrangement made valid for them, each exam's
    model, the ZIPs as laid out (web/exportacion.py) and the special cases
    -- split by problem or the statement apart, every PDF cut into its
    parts as the problems step decided (`decision`: None without it), the
    part a level of its own («Sección»)."""
    plan = con_plan(state)
    modelos_examen = modelos_por_examen(state, plan.boundaries)
    decision, secciones = None, None
    if problemas.activo(state):
        decision = problemas.decidir(state)
        # each problem to its file (several in one: by the file's first problem)
        conjunto = problemas.conjunto(state)
        archivo = conjunto.file_of()
        destinos = {p: tuple(dict.fromkeys(archivo.get(x, x) for x in v)) for p, v in decision["paginas"].items()}
        orden = [ENUNCIADO, *(f[0] for f in conjunto.files), OTROS]
        secciones = Secciones(destinos, orden, conjunto.suffixes(), frozenset(quitadas))
        decision["archivos_orden"], decision["sufijos"] = orden, secciones.sufijos
    disponibles = niveles(state.salida, bool(modelos_examen), state.con_grupos, secciones is not None)
    arreglo = estructura(pedida, disponibles)
    zips = distribuir(plan, state.salida, modelos_examen, state.con_grupos, arreglo, secciones)
    especiales = _especiales(state, plan)
    if especiales is not None and secciones is not None:
        especiales = por_problemas(especiales, secciones)
    return plan, modelos_examen, disponibles, arreglo, zips, especiales, decision


def _quitadas(state: AppState) -> set[int]:
    revision = revision_paginas_blanco(state)
    return revision.removed_pages() if revision is not None else set()


def vista(state: AppState, pedida: dict | None = None) -> dict:
    """The Exportar screen for this arrangement (None: the default): the
    levels, each ZIP's tree and size, whether Moodle will take it."""
    quitadas = _quitadas(state)
    _, _, disponibles, arreglo, zips, especiales, decision = _disposicion(state, pedida, quitadas)
    pdf = state.pdf
    assert pdf is not None, "hay plan, así que hay PDF"
    return vista_previa(zips, state.salida, arreglo, disponibles, pdf.bytes_per_page(), quitadas, especiales,
                        por_partes=decision["modo"] if decision is not None else None)


def _anotar(destinos: dict, por_problema: dict, nombre_zip: str, a, quitadas: set[int],
            sufijos: dict | None = None) -> None:
    """Where a PDF went, for the report: its exam's (ZIP, file), or split
    in parts the exam's files as a pattern («…/202699007-MC-*.pdf»; a
    section folder as «*» too), every ZIP they went to, and each part's
    pages left in its file."""
    if a.problema is None:
        destinos[a.inicio] = (nombre_zip, a.ruta.as_posix())
        return
    sufijo = (sufijos or {}).get(a.problema) or file_suffix(a.problema)
    final = f"-{sufijo}{a.ruta.suffix}"
    carpetas = ["*" if c == sufijo else c for c in a.ruta.parent.parts]
    base = PurePosixPath(*carpetas, a.ruta.name[: -len(final)] + "-*.pdf")
    antes = destinos.get(a.inicio)
    zips = list(dict.fromkeys([*(antes[0].split(", ") if antes else []), nombre_zip]))
    destinos[a.inicio] = (", ".join(zips), base.as_posix())
    por_problema.setdefault(a.inicio, {})[a.problema] = [p for p in a.paginas if p not in quitadas]


def _titulos(conjunto) -> dict[str, str]:
    """The report's column for a file of several problems, by its first:
    «Problemas 3 y 4», «Problema 5 y bonus»."""
    def y(partes: list[str]) -> str:
        return f"{', '.join(partes[:-1])} y {partes[-1]}"

    return {f[0]: f"Problemas {y(list(f))}" if all(x.isdigit() for x in f) else y([columna_problema(x) for x in f])
            for f in conjunto.files if len(f) > 1}


def _especiales(state: AppState, plan):
    return casos_especiales(plan, state.salida, lambda p: nombre_de_pagina(p, state.escaneos))


def confirmar(state: AppState, pedida: dict | None = None) -> dict:
    """Writes and zips the download as arranged (`pedida`: the Exportar
    screen's levels, unused levels and ZIP point; None: the default), and
    the special cases apart."""
    quitadas = _quitadas(state)
    with state.lock:
        plan, modelos_examen, _, arreglo, zips, especiales, decision = _disposicion(state, pedida, quitadas)
        salida = state.salida
        sufijos = decision["sufijos"] if decision is not None else None
        pdf = state.pdf
        assert pdf is not None, "hay plan, así que hay PDF"
        # Where each exam's PDF went, by start page: (ZIP, its path in it),
        # for the report (web/informe.py); with problems, each one's pages.
        destinos: dict[int, tuple[str, str]] = {}
        por_problema: dict[int, dict[str, list[int]]] = {}
        try:
            borrar_salida(state)
            for k, z in enumerate(zips):
                carpeta = state.work_dir / CARPETA_SALIDA_NOMBRE / str(k)
                carpeta.mkdir(parents=True, exist_ok=True)  # an empty run still makes its ZIP
                write_exam_pdfs([(a.paginas, carpeta / a.ruta) for a in z.archivos], pdf, skip=quitadas)
                state.zips.append(((None, None), zip_output(carpeta, state.work_dir / z.nombre)))
                for a in z.archivos:
                    _anotar(destinos, por_problema, z.nombre, a, quitadas, sufijos)

            # The special cases, apart: only when there are any
            # (web/exportacion.casos_especiales: their names, the same as
            # the preview's).
            if especiales is not None:
                especiales_dir = state.work_dir / CARPETA_CASOS_ESPECIALES_NOMBRE
                especiales_dir.mkdir(parents=True, exist_ok=True)
                write_exam_pdfs([(a.paginas, especiales_dir / a.ruta) for a in especiales.archivos], pdf,
                                skip=quitadas)
                state.zip_casos_especiales_path = zip_output(especiales_dir, state.work_dir / especiales.nombre)
                for a in especiales.archivos:
                    _anotar(destinos, por_problema, especiales.nombre, a, quitadas, sufijos)
            else:
                state.zip_casos_especiales_path = None
            columnas = None
            if decision is not None:
                sin_revisar = {e["inicio"]: [x for h in e["hojas"] if h["duda"]
                                             for x in (h["problemas"] or ["Sin problema"])]
                               for e in decision["examenes"]}
                columnas = (decision["archivos_orden"], por_problema, sin_revisar)
            state.informe = informe(plan, state.escaneos, quitadas, modelos_examen, destinos,
                                    con_nombres=salida != "numerados", problemas=columnas,
                                    titulos=_titulos(problemas.conjunto(state)) if decision is not None else None,
                                    decisiones=state.decisiones,
                                    paginas_problema=decision["paginas"] if decision is not None else None)
        except OSError as exc:
            raise Rechazo(f"No se pudo generar el archivo .zip: {exc}") from exc

        return {
            "num_pdf": sum(len(z.archivos) for z in zips),
            "salida": salida,
            "nombre_zip": zips[0].nombre,  # the first (or only) main ZIP
            "estructura": arreglo.como_dict(),
            # Every main ZIP, in order.
            "zips": [{"nombre": z.nombre, "num_pdf": len(z.archivos)} for z in zips],
            "num_casos_especiales": len(especiales.archivos) if especiales else 0,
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
