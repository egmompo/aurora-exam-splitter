"""The upload screen: checking a dropped file, the upload, starting and
stopping the analysis and its progress, «Quitar los archivos cargados»."""

import shutil
import tempfile
import threading
from pathlib import Path

from flask import Blueprint, jsonify, request

from ...core.boundary_detector import candidate_boundary_pages
from ...core.groups import read_course
from ...core.moodle_map import read_moodle_map
from ...core.pdf_source import PdfSource, join_pdfs
from ...core.roster import students_from_moodle
from ..pipeline import (
    ejecutar_deteccion,
)
from ..state import STAGE_NAMES, STAGE_OCR, STAGE_PAGES
from .comun import (
    borrar_salida,
    error,
    error_campo,
    estado,
    guardar_archivo,
    requiere_pdf,
)

bp = Blueprint("subir", __name__)



EXTENSIONES_HOJA_CALCULO = {".ods", ".xlsx", ".xls", ".csv"}


def _extension_valida(filename: str, permitidas: set[str]) -> bool:
    return Path(filename).suffix.lower() in permitidas


@bp.post("/api/subir")
def subir():
    # The scanned exams: one PDF, or several sub-stacks of one stack,
    # joined in the order sent (the upload screen's numbered list).
    state = estado()
    pdf_files = [f for f in request.files.getlist("pdf") if f and f.filename]
    # Moodle's two tables, both optional (what
    # each combination makes: AppState.salida): the assignment's
    # ("moodle": participant ids, for bulk upload) and the course's
    # ("grupos": names and class groups, core/groups.py).
    moodle_file = request.files.get("moodle")
    if moodle_file is not None and not moodle_file.filename:
        moodle_file = None
    grupos_file = request.files.get("grupos")
    if grupos_file is not None and not grupos_file.filename:
        grupos_file = None
    # The words that tell the exam's models apart (optional; model_words.py).
    palabras_modelo = [p.strip() for p in request.form.getlist("palabras_modelo") if p.strip()]
    quitar_enunciado = request.form.get("quitar_enunciado") == "1"
    quitar_hojas = request.form.get("quitar_hojas") == "1"
    # The exam's original PDFs (optional): the reference cover, each
    # exam's model, and cleaning the statement; and other printed sheets
    # handed in with it (formulas...), matched for cleaning only.
    originales = [f for f in request.files.getlist("originales") if f and f.filename]
    extras = [f for f in request.files.getlist("extras") if f and f.filename]

    if not pdf_files:
        return error("Falta el PDF con los exámenes escaneados.")
    if any(not _extension_valida(f.filename, {".pdf"}) for f in pdf_files):
        return error_campo("pdf", "Los exámenes escaneados deben ser PDF.")
    if len({f.filename for f in pdf_files}) < len(pdf_files):
        return error_campo("pdf", "Hay dos PDF escaneados con el mismo nombre: renombra uno.")
    if moodle_file is not None and not _extension_valida(moodle_file.filename, EXTENSIONES_HOJA_CALCULO):
        return error_campo("moodle", "Formato no soportado: usa .ods, .xlsx, .xls o .csv.")
    if grupos_file is not None and not _extension_valida(grupos_file.filename, EXTENSIONES_HOJA_CALCULO):
        return error_campo("grupos", "Formato no soportado: usa .ods, .xlsx, .xls o .csv.")
    if any(not _extension_valida(f.filename, {".pdf"}) for f in originales):
        return error_campo("originales", "Los originales del examen deben ser PDF.")
    if any(not _extension_valida(f.filename, {".pdf"}) for f in extras):
        return error_campo("extras", "Las otras hojas impresas deben ser PDF.")
    nombres = [f.filename for f in (*originales, *extras)]
    if len(set(nombres)) < len(nombres):
        # Each is named after its file: two alike can't be told apart.
        campo = "originales" if len({f.filename for f in originales}) < len(originales) else "extras"
        return error_campo(campo, "Hay dos archivos con el mismo nombre: renombra uno.")

    # A detection still running (its analysis cancelled, or never
    # waited for): stopped and waited for before its files go.
    state.stop_detection()
    with state.lock:
        state.reset_upload()

        carpeta_escaneos = state.work_dir / "escaneos"
        shutil.rmtree(carpeta_escaneos, ignore_errors=True)  # a previous upload's
        carpeta_escaneos.mkdir()
        rutas_escaneos = [guardar_archivo(f, carpeta_escaneos) for f in pdf_files]
        if moodle_file is not None:
            moodle_path = guardar_archivo(moodle_file, state.work_dir)
            try:
                state.moodle_map, state.moodle_names = read_moodle_map(moodle_path)
            except Exception as exc:  # noqa: BLE001
                return error_campo("moodle", f"No se pudo leer la tabla de la tarea: {exc}")
            if not state.moodle_names:
                return error_campo("moodle", "La tabla de la tarea no contiene estudiantes válidos.")

        nombres_curso: dict[str, str] = {}
        if grupos_file is not None:
            ruta_grupos = guardar_archivo(grupos_file, state.work_dir)
            try:
                curso = read_course(ruta_grupos)
            except Exception as exc:  # noqa: BLE001
                return error_campo("grupos", f"No se pudo leer la tabla de grupos: {exc}")
            state.grupos, nombres_curso = curso.groups, curso.names
            if state.moodle_map and not (set(curso.names) | set(curso.groups)) & set(state.moodle_map):
                return error_campo("grupos", "Ningún estudiante de la tabla de grupos está en la de la tarea.")
            if not state.moodle_map and not nombres_curso:
                return error_campo("grupos", "La tabla de grupos no trae los nombres de los estudiantes.")

        # The candidates: the assignment's students, else the course's;
        # the names written on the exams decide. Neither table: no one -- the exams are only split.
        state.roster = students_from_moodle(state.moodle_names or nombres_curso)

        for f, ruta in zip(pdf_files, rutas_escaneos, strict=True):
            try:
                with PdfSource(ruta):
                    pass
            except Exception as exc:  # noqa: BLE001
                return error_campo("pdf", f"No se pudo abrir {f.filename}: {exc}")
        if len(rutas_escaneos) == 1:
            pdf_path, inicios = rutas_escaneos[0], [0]
        else:
            pdf_path = state.work_dir / "escaneos_unidos.pdf"
            try:
                inicios = join_pdfs(rutas_escaneos, pdf_path)
            except Exception as exc:  # noqa: BLE001
                return error_campo("pdf", f"No se pudieron unir los PDF escaneados: {exc}")
        try:
            state.pdf = PdfSource(pdf_path)
        except Exception as exc:  # noqa: BLE001
            return error_campo("pdf", f"No se pudo abrir el PDF: {exc}")
        state.escaneos = [(f.filename, inicio) for f, inicio in zip(pdf_files, inicios, strict=True)]

        carpeta_originales = state.work_dir / "originales"
        carpeta_originales.mkdir(exist_ok=True)
        for campo, archivos, destino in (("originales", originales, state.originales),
                                         ("extras", extras, state.extras)):
            for f in archivos:
                ruta = guardar_archivo(f, carpeta_originales)
                try:
                    with PdfSource(ruta):
                        pass
                except Exception as exc:  # noqa: BLE001
                    return error_campo(campo, f"No se pudo abrir {f.filename}: {exc}")
                destino.append((f.filename, ruta))

        state.palabras_modelo = palabras_modelo
        state.quitar_enunciado = quitar_enunciado
        state.quitar_hojas = quitar_hojas

        return jsonify(
            {
                "ok": True,
                "paginas_totales": state.pdf.page_count,
                "num_estudiantes": len(state.roster),
                "salida": state.salida,
                "quitar_paginas": state.quitar_paginas,
                "generacion": state.upload_generation,
                # The detection job's stages, in order, for the
                # processing screen's rows (one bar each).
                "etapas": [STAGE_OCR] + ([STAGE_NAMES] if state.roster else [])
                + ([STAGE_PAGES] if state.quitar_paginas or state.impresos else []),
            }
        )


@bp.post("/api/inspeccionar")
def inspeccionar():
    """Reads ONE dropped file right away and returns a one-line summary
    ("28 páginas", "6 estudiantes") for its dropzone -- so a wrong file or a
    list that can't be read shows up immediately, not after a 1-2 minute
    OCR run. Uses the very same readers as /api/subir and stores
    nothing: the file goes to a throwaway temp file inside the per-run
    work dir, deleted before returning. The real upload still happens
    on "Analizar los exámenes". (A second local transfer of the PDF is cheap
    on 127.0.0.1.)"""
    state = estado()
    tipo = request.form.get("tipo")
    archivo = request.files.get("archivo")
    tipos = ("pdf", "moodle", "grupos", "originales", "extras")
    if tipo not in tipos or archivo is None or not archivo.filename:
        return error("Petición no válida.")
    es_pdf = tipo in ("pdf", "originales", "extras")
    permitidas = {".pdf"} if es_pdf else EXTENSIONES_HOJA_CALCULO
    if not _extension_valida(archivo.filename, permitidas):
        if es_pdf:
            return error_campo(tipo, "El archivo debe ser un PDF.")
        return error_campo(tipo, "Formato no soportado: usa .ods, .xlsx, .xls o .csv.")

    with tempfile.NamedTemporaryFile(
        dir=state.work_dir, prefix="inspeccion_", suffix=Path(archivo.filename).suffix.lower(), delete=False
    ) as tmp:
        ruta = Path(tmp.name)
    try:
        archivo.save(ruta)
        if es_pdf:
            try:
                with PdfSource(ruta) as pdf:
                    n = pdf.page_count
            except Exception as exc:  # noqa: BLE001 - surfaced to the user on that dropzone
                return error_campo(tipo, f"No se pudo abrir el PDF: {exc}")
            return jsonify({"ok": True, "resumen": f"{n} página{'' if n == 1 else 's'}", "paginas": n})
        if tipo == "grupos":
            try:
                curso = read_course(ruta)
            except Exception as exc:  # noqa: BLE001
                return error_campo("grupos", f"No se pudo leer la tabla de grupos: {exc}")
            n = len(set(curso.names) | set(curso.groups))
            if n == 0:
                return error_campo("grupos", "La tabla de grupos no contiene estudiantes.")
            k = len(set(curso.groups.values()))
            grupos = f" · {k} grupo{'' if k == 1 else 's'}" if k else " · sin grupos"
            return jsonify({"ok": True, "resumen": f"{n} estudiante{'' if n == 1 else 's'}{grupos}", "grupos": k})
        try:
            mapa, _ = read_moodle_map(ruta)
        except Exception as exc:  # noqa: BLE001
            return error_campo("moodle", f"No se pudo leer la tabla de la tarea: {exc}")
        n = len(mapa)
        return jsonify({"ok": True, "resumen": f"{n} estudiante{'' if n == 1 else 's'}"})
    finally:
        ruta.unlink(missing_ok=True)


@bp.post("/api/detectar")
def detectar():
    state = estado()
    with state.lock:
        if state.pdf is None:
            return error("Primero carga los archivos.")
        if state.detection_thread is not None and state.detection_thread.is_alive():
            return error("Ya hay una detección en curso.", 409)

        generation = state.upload_generation
        state.set_progress({"etapa": STAGE_OCR, "actual": 0, "total": 0})

        thread = threading.Thread(target=ejecutar_deteccion, args=(state, generation), daemon=True)
        state.detection_thread = thread
        thread.start()

    return jsonify({"ok": True})


@bp.post("/api/detener")
def detener():
    """«Cancelar» on the processing screen: the analysis stops (within
    a page) and this answers once it has, so the next one starts clean."""
    state = estado()
    state.stop_detection()
    return jsonify({"ok": True})


@bp.get("/api/progreso")
def progreso():
    state = estado()
    return jsonify({"ok": True, "progreso": state.get_progress()})


@bp.get("/api/paginas-candidatas")
@requiere_pdf
def paginas_candidatas():
    state = estado()
    assert state.pdf is not None  # @requiere_pdf
    return jsonify({"ok": True, "paginas": candidate_boundary_pages(state.pdf.page_count)})


@bp.post("/api/quitar-archivos")
def quitar_archivos():
    """«Quitar los archivos cargados»: any analysis stopped, every
    uploaded file, the review and its output gone, and this session's
    memory of the exam (the «Enunciado» choices) with them."""
    state = estado()
    state.stop_detection()
    with state.lock:
        borrar_salida(state)
        state.reset_upload()
        state.forget_exam()
        shutil.rmtree(state.work_dir / "escaneos", ignore_errors=True)
        shutil.rmtree(state.work_dir / "originales", ignore_errors=True)
    return jsonify({"ok": True})
