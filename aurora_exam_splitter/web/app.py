"""Flask app: upload -> detect (background job + progress: the splits, then
the names) -> review/edit -> confirm (writes + zips in one step) -> download.

All routes are JSON APIs except '/', which serves the single-page UI.
"""

import dataclasses
import io
import json
import mimetypes
import shutil
import tempfile
import threading
import time
import uuid
from collections import Counter
from collections.abc import Mapping
from pathlib import Path

from flask import Flask, jsonify, request, send_file

from ..core import cover_look
from ..core.blank_pages import BlankPages, score_pages, upside_down_cover_backs, upside_down_sheets
from ..core.boundary_detector import RapidOcrBoundaryDetector, candidate_boundary_pages
from ..core.ctc_scorer import CtcLineScorer
from ..core.exporter import write_moodle_folders, write_named_pdfs, write_numbered_pdfs, write_special_cases, zip_output
from ..core.groups import read_course
from ..core.ids import sanitize_filename
from ..core.model_words import OTHER, ModelReading, read_models
from ..core.moodle_map import read_moodle_map
from ..core.name_reader import NameReader
from ..core.name_zone import BLANK_INK_FRACTION, HEADER_FRACTION, MAX_HEADER_FRACTION, NameZone
from ..core.originals import Originals, exam_models, model_files, unused_files
from ..core.pdf_source import PdfSource, join_pdfs
from ..core.roster import students_from_moodle
from ..core.split_plan import NoReading, SplitPlan
from ..version import app_version
from .serializers import orden_modelo, serialize_blank_pages, serialize_plan
from .state import STAGE_DONE, STAGE_ERROR, STAGE_NAMES, STAGE_OCR, STAGE_PAGES, AppState

EXTENSIONES_HOJA_CALCULO = {".ods", ".xlsx", ".xls", ".csv"}
CARPETA_SALIDA_NOMBRE = "carpetas_para_moodle"
CARPETA_CASOS_ESPECIALES_NOMBRE = "casos_especiales"
SIN_GRUPO = "Sin grupo"  # the ZIP of exams whose student has no class group (course table given)
SIN_MODELO = "Sin modelo"
MAXIMO_DESHACER = 200  # review changes kept for undo  # the ZIP (or folder) of exams without a model
# The single ZIP's name, by what the Moodle tables make (AppState.salida).
NOMBRE_ZIP = {
    "numerados": "aurora_examenes.zip",
    "curso": "aurora_por_estudiante.zip",
    "moodle": "aurora_salida.zip",
}


# The detection pass reads the top 30% of each candidate page at 200 dpi
# (rather than the detector's default 20% at 150 -- same time per page)
# so the band includes the answer sheets' name fields too.
LECTURA_FRACCION = 0.30
LECTURA_DPI = 200


def detector_lectura_nombres(
    ocr_engine=None, originals: list[Path] | None = None, model_words: list[str] | None = None
) -> RapidOcrBoundaryDetector:
    """The app's detection pass: taller band, 200 dpi, red and blue swapped
    (see RapidOcrBoundaryDetector), so it also reads the names. One place, so the tests
    measure exactly what the app runs."""
    return RapidOcrBoundaryDetector(
        header_height_fraction=LECTURA_FRACCION, dpi=LECTURA_DPI, swap_red_blue=True,
        ocr_engine=ocr_engine, originals=originals or [], model_words=model_words or [],
    )


def lector_de_nombres(pdf: PdfSource, page_lines: dict, roster: list,
                      grupos: dict[str, str] | None = None) -> NameReader:
    """The name reader the app uses: every Moodle student as a candidate,
    names scored directly against each handwriting line with the
    recogniser's character probabilities (ctc_scorer.py), on the same
    pixels the reading detector read; with Moodle's course table
    (`grupos`), the group written on the exams counts too. One place, for
    the tests too."""

    def banda(pagina: int):
        return pdf.header_pixels(pagina, height_fraction=LECTURA_FRACCION, dpi=LECTURA_DPI)

    return NameReader(
        page_lines,
        [(s.id_alumno, s.nombre_completo) for s in roster],
        scorer=CtcLineScorer(banda, LECTURA_FRACCION),
        groups=grupos,
    )


def _comprimir(oscuridad) -> bytes:
    """A darkness array as PNG bytes: mostly white, so a few tens of KB per
    page instead of ~300 KB raw -- kept in memory for the whole run."""
    import cv2

    ok, png = cv2.imencode(".png", oscuridad)
    if not ok:
        raise RuntimeError("No se pudo guardar la medida de una página.")
    return png.tobytes()


def _descomprimir(png: bytes):
    import cv2
    import numpy as np

    return cv2.imdecode(np.frombuffer(png, dtype=np.uint8), cv2.IMREAD_UNCHANGED)


def paginas_en_blanco(state: AppState, boundaries: list[int], on_progress=None) -> BlankPages:
    """The blank-pages review for these splits, from the darkness measured
    during detection (state.oscuridades). One place, for the tests too."""
    assert state.pdf is not None
    tipos, puntos = score_pages(
        boundaries, state.pdf.page_count, lambda p: _descomprimir(state.oscuridades[p]), on_progress,
        matches=state.coincidencias, files=[n for n, _ in state.impresos],
    )
    return BlankPages(boundaries, state.pdf.page_count, puntos, kinds=tipos,
                      statement=state.quitar_enunciado, sheets=state.quitar_hojas)


def _cargar_originales(archivos: list[tuple[str, Path]]) -> Originals:
    """The originals' pages as darkness arrays, ready to match against."""
    paginas = {}
    for nombre, ruta in archivos:
        with PdfSource(ruta) as pdf:
            for i in range(pdf.page_count):
                paginas[(nombre, i)] = pdf.darkness(i)
    return Originals(paginas)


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
        elegido = p in state.modelos_elegidos
        # A model chosen other than the one read (a misclick shows): amber
        # until pressed again.
        distinto = (elegido and leido.get(p) is not None and state.modelos_elegidos[p] != leido.get(p)
                    and p not in state.modelos_confirmados)
        resultado[p] = ModeloExamen(
            modelo=state.modelos_elegidos[p] if elegido else leido.get(p),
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


def _extension_valida(filename: str, permitidas: set[str]) -> bool:
    return Path(filename).suffix.lower() in permitidas


def _borrar_salida(state: AppState) -> None:
    """The output folders and every ZIP made, if any (call under state.lock)."""
    shutil.rmtree(state.work_dir / CARPETA_SALIDA_NOMBRE, ignore_errors=True)
    shutil.rmtree(state.work_dir / CARPETA_CASOS_ESPECIALES_NOMBRE, ignore_errors=True)
    for _, ruta in state.zips:
        ruta.unlink(missing_ok=True)
    if state.zip_casos_especiales_path is not None and state.zip_casos_especiales_path.exists():
        state.zip_casos_especiales_path.unlink()
    state.zips = []
    state.zip_casos_especiales_path = None


class _Detenido(Exception):
    """A detection job whose upload went stale (a new upload, or
    «Cancelar»): raised from its progress callbacks so it stops at its next
    page instead of running to the end for nothing."""


def _ejecutar_deteccion(state: AppState, generation: int) -> None:
    """Runs in a background thread, kicked off by POST /api/detectar.
    Reports progress via state.set_progress() so GET /api/progreso can be
    polled. Checks `generation` before committing any result, so a stale
    job (user re-uploaded while this was still running) silently discards
    its output instead of clobbering newer state.
    """
    try:
        assert state.pdf is not None, "solo se lanza tras /api/subir, que ya ha fijado state.pdf"
        pdf = state.pdf
        candidatas = candidate_boundary_pages(pdf.page_count)
        thumbnails: dict[int, bytes] = {}
        extensiones: dict[int, tuple[float, float]] = {}

        def on_progress(actual: int, total: int) -> None:
            # Called once per candidate page, right after OCR read it. The
            # review screen's thumbnail for that same page is rendered here
            # too, and its header's ink extent recorded (assign screen side
            # trim) -- one OCR pass, one progress count (thumbnails cost
            # ~38ms/page vs OCR's ~800ms, measured on the sample PDFs; reading
            # names adds its own "nombres" stage afterwards). Progress is
            # reported over the WHOLE document: only odd pages are analyzed
            # (candidate 0-indexed page p -> physical page p+1, i.e.
            # 1, 3, 5, ...), but the user sees "page N of <all pages>".
            if state.upload_generation != generation:
                raise _Detenido
            pagina = candidatas[actual - 1]
            thumbnails[pagina] = pdf.thumbnail(pagina)
            extension = pdf.horizontal_ink_extent(pagina, (0.0, 0.0, 1.0, HEADER_FRACTION))
            if extension is not None:
                extensiones[pagina] = extension
            state.set_progress({"etapa": STAGE_OCR, "actual": pagina + 1, "total": pdf.page_count})

        # The same pass also reads the names: a taller band (the answer
        # sheets' name fields too) at 200 dpi -- free-style handwriting
        # needs it, and it costs the same time per page as a narrower
        # 150 dpi band (RapidOCR resizes internally; measured,
        # on the test stacks).
        detector = detector_lectura_nombres(
            state.get_ocr_engine(), originals=[ruta for _, ruta in state.originales],
            model_words=state.palabras_modelo,
        )
        boundaries = detector.detect(pdf, on_progress=on_progress)

        if state.upload_generation != generation:
            return
        # Covers turned and sheets swapped (face-down statements) happen
        # after the pass that cached their thumbnail and ink extent: drop
        # the thumbnails (drawn again on demand) and measure again.
        for p in {*detector.upside_down, *detector.face_down, *(q + 1 for q in detector.face_down)}:
            thumbnails.pop(p, None)
            extensiones.pop(p, None)
            if p % 2 == 0 and (extension := pdf.horizontal_ink_extent(p, (0.0, 0.0, 1.0, HEADER_FRACTION))):
                extensiones[p] = extension

        # A second, shorter pass scores each handwriting line against every
        # name (lector_de_nombres), with its own progress stage -- when
        # there are names: without a Moodle table the exams are only split.
        lector: NameReader | NoReading = NoReading()
        if state.roster:
            lector = lector_de_nombres(pdf, detector.page_lines, state.roster, state.grupos)

            def progreso_nombres(hechas: int, total: int) -> None:
                if state.upload_generation != generation:
                    raise _Detenido
                state.set_progress({"etapa": STAGE_NAMES, "actual": hechas, "total": total})

            lector.prepare(boundaries, pdf.page_count, on_progress=progreso_nombres)
        if state.upload_generation != generation:
            return
        plan = SplitPlan(
            total_pages=pdf.page_count,
            boundaries=boundaries,
            roster=state.roster,
            moodle_map=state.moodle_map,
            proposer=lector,
        )
        if state.upload_generation != generation:
            return

        oscuridades: dict[int, bytes] = {}
        paginas_blanco = None
        if state.quitar_paginas or state.impresos:
            # Leaving blank pages out, or the exam's originals given: every
            # page measured once (cheap: tens of ms per page) -- matched to
            # the originals (each exam's model, one ZIP per model), and with
            # a cleaning option scored for the detected splits; split edits
            # re-score from these (core/blank_pages.py).
            total = pdf.page_count
            pasos = 2 * total if state.quitar_paginas else total
            # With the exam's originals: each page matched to the page it
            # was printed from, on the same darkness (core/originals.py).
            originales = _cargar_originales(state.impresos) if state.impresos else None
            coincidencias = {}
            for p in range(total):
                if state.upload_generation != generation:
                    return
                oscuridad = pdf.darkness(p)
                oscuridades[p] = _comprimir(oscuridad)
                if originales is not None and (coincidencia := originales.match(oscuridad)) is not None:
                    coincidencias[p] = coincidencia
                state.set_progress({"etapa": STAGE_PAGES, "actual": p + 1, "total": pasos})

            def progreso_puntos(hechas: int, _total: int) -> None:
                if state.upload_generation != generation:
                    raise _Detenido
                state.set_progress({"etapa": STAGE_PAGES, "actual": total + hechas * total // max(_total, 1),
                                    "total": 2 * total})

            # Pages scanned upside down besides the covers (turned during
            # detection): statement and formula pages an original matched
            # turned, printed cover backs that match the others' turned, and
            # answer-sheet fronts with their printed header at the bottom.
            # Turned now -- in the PDF (so the student's PDF reads upright)
            # and in their measured darkness, before scoring.
            oscuridad_de = lambda p: _descomprimir(oscuridades[p])  # noqa: E731
            giradas = sorted(
                {p for p, m in coincidencias.items() if m.turned and p not in boundaries}
                | set(upside_down_cover_backs(boundaries, total, oscuridad_de))
                | set(upside_down_sheets(boundaries, total, oscuridad_de))
            )
            for p in giradas:
                pdf.turn_upside_down(p)
                oscuridades[p] = _comprimir(_descomprimir(oscuridades[p])[::-1, ::-1])
                if p in coincidencias:
                    coincidencias[p] = dataclasses.replace(coincidencias[p], turned=False)
                thumbnails.pop(p, None)  # rendered before the turn: drawn again on demand
            state.oscuridades = oscuridades
            state.coincidencias = coincidencias
            if state.quitar_paginas:
                paginas_blanco = paginas_en_blanco(state, boundaries, progreso_puntos)
                # The statement choices made on the previous PDF of the
                # session (the next group of the same exam).
                paginas_blanco.carry_kind_choices(state.enunciado_recordado)
            if state.upload_generation != generation:
                return
        state.plan = plan
        state.paginas_blanco = paginas_blanco
        state.thumbnails = thumbnails
        state.extensiones_tinta = extensiones
        state.aspecto_portada = detector.cover_scores
        state.huellas_portada = detector.fingerprints
        state.anclas_portada = detector.anchors
        state.lineas_paginas = detector.page_lines
        state.set_progress({"etapa": STAGE_DONE})
    except Exception as exc:  # noqa: BLE001 - surfaced to the user via /api/progreso
        if state.upload_generation == generation:
            state.set_progress({"etapa": STAGE_ERROR, "mensaje": str(exc)})


# The frontend is ES modules (static/js/), and browsers refuse to run a
# module script unless it's served with a JavaScript MIME type. Flask guesses
# it from the OS's own type table, and on some Windows machines the registry
# maps .js to text/plain -- which would leave the packaged app a blank page
# there. Register it explicitly, before anything is served.
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("image/webp", ".webp")  # the help's Moodle screenshots; same registry risk


def create_app() -> tuple[Flask, AppState]:
    app = Flask(__name__)
    state = AppState()

    @app.before_request
    def _touch_activity():
        state.touch()

    def _error(mensaje: str, status: int = 400):
        return jsonify({"ok": False, "error": mensaje}), status

    def _error_campo(campo: str, mensaje: str, status: int = 400):
        return jsonify({"ok": False, "campo": campo, "error": mensaje}), status

    def _save_upload(file_storage, dest_dir: Path) -> Path:
        dest = dest_dir / file_storage.filename
        file_storage.save(dest)
        return dest

    def _plan() -> dict:
        """The plan as the frontend reads it, each exam with its model, and
        the splits the user clicked (their look's doubt is settled)."""
        assert state.plan is not None
        return {
            **serialize_plan(state.plan, modelos_por_examen(state, state.plan.boundaries), state.grupos,
                             salida=state.salida),
            "cortes_revisados": sorted(state.cortes_revisados),
            "cortes_confirmados": sorted(state.cortes_confirmados),
        }

    # -- undo ---------------------------------------------------------------
    # Before each change on a review screen, everything it can change is
    # copied (_instantanea) and, once the change went through, numbered
    # (_guardar): the response says the number, the browser's undo history
    # keeps it, and /api/deshacer puts that copy back -- ambers included
    # (undo by the opposite action left them
    # confirmed).

    def _instantanea() -> dict:
        blancas = state.paginas_blanco
        return {
            "plan": state.plan.snapshot() if state.plan is not None else None,
            "aspecto": state.aspecto_portada,
            "modelos": dict(state.modelos_elegidos),
            "modelos_confirmados": set(state.modelos_confirmados),
            "revisados": set(state.cortes_revisados),
            "confirmados": set(state.cortes_confirmados),
            "blancas": (blancas, blancas.choices_snapshot()) if blancas is not None else None,
        }

    def _guardar(instantanea: dict) -> int:
        state.numero_deshacer += 1
        state.deshacer.append((state.numero_deshacer, instantanea))
        del state.deshacer[:-MAXIMO_DESHACER]
        return state.numero_deshacer

    @app.post("/api/deshacer")
    def deshacer():
        """Puts back the copy made before change number `id`, dropping it
        and every later one: {id} -> the plan and the covers' look."""
        numero = (request.get_json(silent=True) or {}).get("id")
        with state.lock:
            k = next((i for i, (n, _) in enumerate(state.deshacer) if n == numero), None)
            if k is None or state.plan is None:
                return _error("Ese cambio ya no se puede deshacer.")
            instantanea = state.deshacer[k][1]
            del state.deshacer[k:]
            if instantanea["plan"] is not None:
                state.plan.restore(instantanea["plan"])
            state.aspecto_portada = instantanea["aspecto"]
            state.modelos_elegidos = instantanea["modelos"]
            state.modelos_confirmados = instantanea["modelos_confirmados"]
            state.cortes_revisados = instantanea["revisados"]
            state.cortes_confirmados = instantanea["confirmados"]
            if instantanea["blancas"] is not None:
                revision, elecciones = instantanea["blancas"]
                revision.restore_choices(elecciones)
                state.paginas_blanco = revision
                _recordar_enunciado(revision)
        return jsonify({"ok": True, "plan": _plan(), "aspecto_portada": _aspecto()})

    def _aspecto() -> dict[str, str]:
        """Each candidate page's look, as "portada" / "dudosa" / "no"."""
        return {str(p): cover_look.kind(v) for p, v in state.aspecto_portada.items()}

    def _aspecto_tras_editar() -> None:
        """The splits changed: the second opinion against the median look
        of the splits as they are now (cover_look.consensus)."""
        if state.plan is not None and state.huellas_portada and state.anclas_portada:
            referencia = cover_look.consensus(state.huellas_portada, state.plan.boundaries, state.anclas_portada)
            state.aspecto_portada = cover_look.similarities(state.huellas_portada, referencia)

    @app.get("/")
    def index():
        return app.send_static_file("index.html")

    # This run of the app: the page drops the settings a browser kept from
    # another run (same port by chance), so every launch starts from the
    # factory settings (static/configuracion-de-fabrica.json).
    lanzamiento = uuid.uuid4().hex

    @app.get("/api/configuracion")
    def configuracion():
        assert app.static_folder is not None
        with open(Path(app.static_folder) / "configuracion-de-fabrica.json", encoding="utf-8") as f:
            fabrica = json.load(f)
        return jsonify({"ok": True, "lanzamiento": lanzamiento, "fabrica": fabrica})

    @app.get("/api/version")
    def version():
        # For the "Acerca de" dialog: the release tag in a packaged build.
        return jsonify({"ok": True, "version": app_version()})

    @app.post("/api/subir")
    def subir():
        # The scanned exams: one PDF, or several sub-stacks of one stack,
        # joined in the order sent (the upload screen's numbered list).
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
            return _error("Falta el PDF con los exámenes escaneados.")
        if any(not _extension_valida(f.filename, {".pdf"}) for f in pdf_files):
            return _error_campo("pdf", "Los exámenes escaneados deben ser PDF.")
        if len({f.filename for f in pdf_files}) < len(pdf_files):
            return _error_campo("pdf", "Hay dos PDF escaneados con el mismo nombre: renombra uno.")
        if moodle_file is not None and not _extension_valida(moodle_file.filename, EXTENSIONES_HOJA_CALCULO):
            return _error_campo("moodle", "Formato no soportado: usa .ods, .xlsx, .xls o .csv.")
        if grupos_file is not None and not _extension_valida(grupos_file.filename, EXTENSIONES_HOJA_CALCULO):
            return _error_campo("grupos", "Formato no soportado: usa .ods, .xlsx, .xls o .csv.")
        if any(not _extension_valida(f.filename, {".pdf"}) for f in originales):
            return _error_campo("originales", "Los originales del examen deben ser PDF.")
        if any(not _extension_valida(f.filename, {".pdf"}) for f in extras):
            return _error_campo("extras", "Las otras hojas impresas deben ser PDF.")
        nombres = [f.filename for f in (*originales, *extras)]
        if len(set(nombres)) < len(nombres):
            # Each is named after its file: two alike can't be told apart.
            campo = "originales" if len({f.filename for f in originales}) < len(originales) else "extras"
            return _error_campo(campo, "Hay dos archivos con el mismo nombre: renombra uno.")

        # A detection still running (its analysis cancelled, or never
        # waited for): stopped and waited for before its files go.
        state.stop_detection()
        with state.lock:
            state.reset_upload()

            carpeta_escaneos = state.work_dir / "escaneos"
            shutil.rmtree(carpeta_escaneos, ignore_errors=True)  # a previous upload's
            carpeta_escaneos.mkdir()
            rutas_escaneos = [_save_upload(f, carpeta_escaneos) for f in pdf_files]
            if moodle_file is not None:
                moodle_path = _save_upload(moodle_file, state.work_dir)
                try:
                    state.moodle_map, state.moodle_names = read_moodle_map(moodle_path)
                except Exception as exc:  # noqa: BLE001
                    return _error_campo("moodle", f"No se pudo leer la tabla de la tarea: {exc}")
                if not state.moodle_names:
                    return _error_campo("moodle", "La tabla de la tarea no contiene estudiantes válidos.")

            nombres_curso: dict[str, str] = {}
            if grupos_file is not None:
                ruta_grupos = _save_upload(grupos_file, state.work_dir)
                try:
                    curso = read_course(ruta_grupos)
                except Exception as exc:  # noqa: BLE001
                    return _error_campo("grupos", f"No se pudo leer la tabla de grupos: {exc}")
                state.grupos, nombres_curso = curso.groups, curso.names
                if state.moodle_map and not (set(curso.names) | set(curso.groups)) & set(state.moodle_map):
                    return _error_campo("grupos", "Ningún estudiante de la tabla de grupos está en la de la tarea.")
                if not state.moodle_map and not nombres_curso:
                    return _error_campo("grupos", "La tabla de grupos no trae los nombres de los estudiantes.")

            # The candidates: the assignment's students, else the course's;
            # the names written on the exams decide. Neither table: no one -- the exams are only split.
            state.roster = students_from_moodle(state.moodle_names or nombres_curso)

            for f, ruta in zip(pdf_files, rutas_escaneos, strict=True):
                try:
                    with PdfSource(ruta):
                        pass
                except Exception as exc:  # noqa: BLE001
                    return _error_campo("pdf", f"No se pudo abrir {f.filename}: {exc}")
            if len(rutas_escaneos) == 1:
                pdf_path, inicios = rutas_escaneos[0], [0]
            else:
                pdf_path = state.work_dir / "escaneos_unidos.pdf"
                try:
                    inicios = join_pdfs(rutas_escaneos, pdf_path)
                except Exception as exc:  # noqa: BLE001
                    return _error_campo("pdf", f"No se pudieron unir los PDF escaneados: {exc}")
            try:
                state.pdf = PdfSource(pdf_path)
            except Exception as exc:  # noqa: BLE001
                return _error_campo("pdf", f"No se pudo abrir el PDF: {exc}")
            state.escaneos = [(f.filename, inicio) for f, inicio in zip(pdf_files, inicios, strict=True)]

            carpeta_originales = state.work_dir / "originales"
            carpeta_originales.mkdir(exist_ok=True)
            for campo, archivos, destino in (("originales", originales, state.originales),
                                             ("extras", extras, state.extras)):
                for f in archivos:
                    ruta = _save_upload(f, carpeta_originales)
                    try:
                        with PdfSource(ruta):
                            pass
                    except Exception as exc:  # noqa: BLE001
                        return _error_campo(campo, f"No se pudo abrir {f.filename}: {exc}")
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

    @app.post("/api/inspeccionar")
    def inspeccionar():
        """Reads ONE dropped file right away and returns a one-line summary
        ("28 páginas", "6 estudiantes") for its dropzone -- so a wrong file or a
        list that can't be read shows up immediately, not after a 1-2 minute
        OCR run. Uses the very same readers as /api/subir and stores
        nothing: the file goes to a throwaway temp file inside the per-run
        work dir, deleted before returning. The real upload still happens
        on "Analizar los exámenes". (A second local transfer of the PDF is cheap
        on 127.0.0.1.)"""
        tipo = request.form.get("tipo")
        archivo = request.files.get("archivo")
        tipos = ("pdf", "moodle", "grupos", "originales", "extras")
        if tipo not in tipos or archivo is None or not archivo.filename:
            return _error("Petición no válida.")
        es_pdf = tipo in ("pdf", "originales", "extras")
        permitidas = {".pdf"} if es_pdf else EXTENSIONES_HOJA_CALCULO
        if not _extension_valida(archivo.filename, permitidas):
            if es_pdf:
                return _error_campo(tipo, "El archivo debe ser un PDF.")
            return _error_campo(tipo, "Formato no soportado: usa .ods, .xlsx, .xls o .csv.")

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
                    return _error_campo(tipo, f"No se pudo abrir el PDF: {exc}")
                return jsonify({"ok": True, "resumen": f"{n} página{'' if n == 1 else 's'}", "paginas": n})
            if tipo == "grupos":
                try:
                    curso = read_course(ruta)
                except Exception as exc:  # noqa: BLE001
                    return _error_campo("grupos", f"No se pudo leer la tabla de grupos: {exc}")
                n = len(set(curso.names) | set(curso.groups))
                if n == 0:
                    return _error_campo("grupos", "La tabla de grupos no contiene estudiantes.")
                k = len(set(curso.groups.values()))
                grupos = f" · {k} grupo{'' if k == 1 else 's'}" if k else " · sin grupos"
                return jsonify({"ok": True, "resumen": f"{n} estudiante{'' if n == 1 else 's'}{grupos}", "grupos": k})
            try:
                mapa, _ = read_moodle_map(ruta)
            except Exception as exc:  # noqa: BLE001
                return _error_campo("moodle", f"No se pudo leer la tabla de la tarea: {exc}")
            n = len(mapa)
            return jsonify({"ok": True, "resumen": f"{n} estudiante{'' if n == 1 else 's'}"})
        finally:
            ruta.unlink(missing_ok=True)

    @app.post("/api/detectar")
    def detectar():
        with state.lock:
            if state.pdf is None:
                return _error("Primero carga los archivos.")
            if state.detection_thread is not None and state.detection_thread.is_alive():
                return _error("Ya hay una detección en curso.", 409)

            generation = state.upload_generation
            state.set_progress({"etapa": STAGE_OCR, "actual": 0, "total": 0})

            thread = threading.Thread(target=_ejecutar_deteccion, args=(state, generation), daemon=True)
            state.detection_thread = thread
            thread.start()

        return jsonify({"ok": True})

    @app.post("/api/detener")
    def detener():
        """«Cancelar» on the processing screen: the analysis stops (within
        a page) and this answers once it has, so the next one starts clean."""
        state.stop_detection()
        return jsonify({"ok": True})

    @app.get("/api/progreso")
    def progreso():
        return jsonify({"ok": True, "progreso": state.get_progress()})

    @app.get("/api/plan")
    def obtener_plan():
        if state.plan is None:
            return _error("Todavía no se han detectado los cortes.", 404)
        return jsonify(
            {
                "ok": True,
                "plan": _plan(),
                # Lets the frontend cache-bust /api/miniatura/<pagina> URLs
                # across re-uploads: that endpoint's path is identical for
                # every upload (same page numbers), so a browser's in-memory
                # image cache can reuse a previously-decoded image for the
                # same URL within one page session, even with Cache-Control
                # already set to no-cache on the response (that governs
                # HTTP-layer revalidation, not this same-document reuse).
                "generacion": state.upload_generation,
                # For the assign screen's header frames: per-page horizontal
                # ink extent of the header crop (to trim blank side margins
                # to the union over the current exam starts, client-side,
                # since splits can still change) and the page size (frame
                # aspect ratio). Only needed once per upload, so here rather
                # than in serialize_plan(), which every split edit returns.
                "extensiones_tinta": {str(p): list(e) for p, e in state.extensiones_tinta.items()},
                "tamano_pagina": list(state.pdf.page_size(0)) if state.pdf is not None else None,
                # Second opinion on the splits (core/cover_look.py): each
                # candidate page's look, as "portada" / "dudosa" / "no".
                "aspecto_portada": _aspecto(),
                # Pages found scanned upside down and turned (boundary_detector).
                "paginas_giradas": state.pdf.turned_pages if state.pdf is not None else [],
                # Sheets scanned back first (a face-down statement), swapped:
                # each pair's first page (boundary_detector._face_down).
                "hojas_intercambiadas": state.pdf.swapped_sheets if state.pdf is not None else [],
                # Each scanned PDF and where it starts (one or several
                # joined): every card names its page in its own file
                # ("página 52 de examenes102.pdf"), and with several the
                # splits screen marks each start.
                "escaneos": [{"nombre": n, "pagina": p} for n, p in state.escaneos],
                "num_paginas": state.pdf.page_count if state.pdf else 0,
                # The exam's originals no scanned page matched (core/originals.py).
                "originales_sin_uso": unused_files([n for n, _ in state.impresos], state.coincidencias)
                if state.impresos and state.oscuridades else [],
            }
        )

    @app.get("/api/paginas-candidatas")
    def paginas_candidatas():
        if state.pdf is None:
            return _error("Primero carga los archivos.")
        return jsonify({"ok": True, "paginas": candidate_boundary_pages(state.pdf.page_count)})

    @app.post("/api/plan/anadir-split")
    def anadir_split():
        if state.plan is None:
            return _error("Todavía no se han detectado los cortes.", 404)
        pagina = request.get_json(silent=True) or {}
        antes = _instantanea()
        try:
            state.plan.add_split(int(pagina.get("pagina")))
        except (TypeError, ValueError) as exc:
            return _error(str(exc))
        _aspecto_tras_editar()
        # Clicked: its look's doubt settled -- unless it plainly doesn't look
        # like a cover: a split there stays amber («No parece una portada»)
        # until «Confirmar» (a misclick otherwise said nothing).
        nueva = int(pagina.get("pagina"))
        if nueva not in state.aspecto_portada or cover_look.kind(state.aspecto_portada[nueva]) != "no":
            state.cortes_revisados.add(nueva)
        return jsonify({"ok": True, "plan": _plan(), "aspecto_portada": _aspecto(), "deshacer": _guardar(antes)})

    @app.post("/api/plan/eliminar-split")
    def eliminar_split():
        if state.plan is None:
            return _error("Todavía no se han detectado los cortes.", 404)
        pagina = request.get_json(silent=True) or {}
        antes = _instantanea()
        try:
            state.plan.remove_split(int(pagina.get("pagina")))
        except (TypeError, ValueError) as exc:
            return _error(str(exc))
        _aspecto_tras_editar()
        state.cortes_revisados.add(int(pagina.get("pagina")))  # clicked: its look's doubt settled
        return jsonify({"ok": True, "plan": _plan(), "aspecto_portada": _aspecto(), "deshacer": _guardar(antes)})

    @app.post("/api/plan/confirmar-corte")
    def confirmar_corte():
        """The splits screen's «Confirmar»: {pagina} -> that card is fine as
        it is (no amber: its look, its page count, before the first split)."""
        if state.plan is None:
            return _error("Todavía no se han detectado los cortes.", 404)
        try:
            pagina = int((request.get_json(silent=True) or {}).get("pagina"))
        except (TypeError, ValueError):
            return _error("Falta la página.")
        antes = _instantanea()
        state.cortes_confirmados.add(pagina)
        return jsonify({"ok": True, "plan": _plan(), "deshacer": _guardar(antes)})

    def _modelos() -> dict:
        """The models screen: the models found and each exam's."""
        assert state.plan is not None
        nombres, lecturas = lecturas_de_modelo(state, state.plan.boundaries)
        return {
            "modelos": nombres,
            "examenes": [
                {"pagina": p, "modelo": m.modelo, "leido": m.leido, "dudoso": m.dudoso, "elegido": m.elegido,
                 "distinto": m.distinto, "caja": list(m.caja) if m.caja else None}
                for p, m in sorted(lecturas.items())
            ],
        }

    @app.get("/api/modelos")
    def obtener_modelos():
        if state.plan is None:
            return _error("Todavía no se han detectado los cortes.", 404)
        return jsonify({"ok": True, **_modelos()})

    @app.post("/api/modelos/elegir")
    def elegir_modelo():
        """The models screen's choice for one exam: a model found, or None
        ("Sin modelo"). Choosing what was read confirms it; choosing another
        one leaves it amber, and choosing it again confirms that."""
        if state.plan is None:
            return _error("Todavía no se han detectado los cortes.", 404)
        datos = request.get_json(silent=True) or {}
        pagina, modelo = datos.get("pagina"), datos.get("modelo")
        with state.lock:
            nombres, _ = lecturas_de_modelo(state, state.plan.boundaries)
            if pagina not in state.plan.boundaries:
                return _error("Ese examen no existe.")
            if modelo is not None and modelo not in nombres:
                return _error("Modelo no válido.")
            antes = _instantanea()
            if pagina in state.modelos_elegidos and state.modelos_elegidos[pagina] == modelo:
                state.modelos_confirmados.add(pagina)  # pressed again: as it is
            else:
                state.modelos_elegidos[pagina] = modelo
                state.modelos_confirmados.discard(pagina)
            return jsonify({"ok": True, **_modelos(), "plan": _plan(), "deshacer": _guardar(antes)})

    @app.post("/api/plan/reasignar")
    def reasignar():
        if state.plan is None:
            return _error("Todavía no se han detectado los cortes.", 404)
        cuerpo = request.get_json(silent=True) or {}
        id_alumno = cuerpo.get("id_alumno") or None  # "" is "— sin asignar —": no student
        antes = _instantanea()
        try:
            state.plan.set_assignment(int(cuerpo.get("pagina")), id_alumno)
        except (TypeError, ValueError) as exc:
            return _error(str(exc))
        return jsonify({"ok": True, "plan": _plan(), "deshacer": _guardar(antes)})

    @app.get("/api/miniatura/<int:pagina>")
    def miniatura(pagina: int):
        if state.pdf is None:
            return _error("Primero carga los archivos.")
        if not (0 <= pagina < state.pdf.page_count):
            return _error("Página fuera de rango.", 404)
        png_bytes = state.thumbnails.get(pagina)
        if png_bytes is None:
            png_bytes = state.pdf.thumbnail(pagina)
        return send_file(io.BytesIO(png_bytes), mimetype="image/png")

    @app.get("/api/pagina/<int:pagina>")
    def pagina_ampliada(pagina: int):
        """A whole page, large enough to read (the splits screen's
        magnifier). Rendered on demand -- only ever for the one page the
        user opens -- at 110dpi: ~1300px tall for A4, fills most screens."""
        if state.pdf is None:
            return _error("Primero carga los archivos.")
        if not (0 <= pagina < state.pdf.page_count):
            return _error("Página fuera de rango.", 404)
        return send_file(io.BytesIO(state.pdf.thumbnail(pagina, dpi=110)), mimetype="image/png")

    @app.get("/api/encabezado/<int:pagina>")
    def encabezado(pagina: int):
        """The top of a page -- where students write their name -- for the
        'assign students' screen where legibility of handwriting actually
        matters. `?alto=` (page fraction, HEADER_FRACTION = 25% by default,
        up to MAX_HEADER_FRACTION): the frontend grows it to fit the name
        zone (a separate surnames box sat just below 25%, 2026-11-06), or on
        the user's "Mostrar más cabecera". Independent of the OCR crops
        (PdfSource.header_image() for detection, 20% or 30%): this endpoint
        renders its own region, so changing one never moves the other.

        DPI 180: the card frame zooms into the
        user-drawn name zone by up to 2x *client-side* (a CSS transform of
        this same image, so every card keeps the same height whether zoomed
        or not). 150dpi was already sharper than a 1x display needs for the
        unzoomed view; 180 keeps the 2x zoom acceptably crisp without the
        cost of true 2x resolution.

        Optional `?x0=&x1=` (page-width fractions) trims the blank side
        margins: the frontend passes the union of the current exam starts'
        ink extents (state.extensiones_tinta), so every card is framed
        identically and anything written in a margin on ANY exam widens
        all of them rather than being cut off. Only the sides are trimmed
        -- the top strip stays.

        Rendered on demand (not precomputed/cached like state.thumbnails):
        only ever needed for the current boundary pages, a small, bounded
        set that can also change as the user edits splits."""
        if state.pdf is None:
            return _error("Primero carga los archivos.")
        if not (0 <= pagina < state.pdf.page_count):
            return _error("Página fuera de rango.", 404)
        try:
            x0 = float(request.args.get("x0", 0.0))
            x1 = float(request.args.get("x1", 1.0))
        except ValueError:
            return _error("Recorte lateral no válido.")
        if not (0.0 <= x0 < x1 <= 1.0) or x1 - x0 < 0.1:
            return _error("Recorte lateral no válido.")
        # `alto`: how much of the page's top to show (page fraction). The
        # frontend grows it past HEADER_FRACTION to fit the name zone, or
        # on request -- a surnames field just below 25% was cut off.
        try:
            alto = float(request.args.get("alto", HEADER_FRACTION))
        except ValueError:
            return _error("Altura de cabecera no válida.")
        if not (HEADER_FRACTION <= alto <= MAX_HEADER_FRACTION):
            return _error("Altura de cabecera no válida.")
        png_bytes = state.pdf.region_image(pagina, (x0, 0.0, x1, alto), dpi=180)
        return send_file(io.BytesIO(png_bytes), mimetype="image/png")

    @app.get("/api/zonas-vacias")
    def zonas_vacias():
        """Which current exam start pages have nothing written inside the
        name zone (`?zona=x0,y0,x1,y1`, page fractions -- core/name_zone.py),
        so the assign screen can show those in
        its amber "name not found" state with the full header. One request
        for all cards; a cheap low-DPI ink check per page."""
        if state.pdf is None or state.plan is None:
            return _error("Todavía no se han detectado los cortes.", 404)
        try:
            zona = NameZone.parse(request.args.get("zona", ""))
        except ValueError as exc:
            return _error(str(exc))
        rect = zona.page_rect(with_margin=False)
        vacias = [p for p in state.plan.boundaries if state.pdf.ink_fraction(p, rect) < BLANK_INK_FRACTION]
        return jsonify({"ok": True, "vacias": vacias})

    def _revision_paginas_blanco():
        """The blank-pages review for the CURRENT splits: re-scored (and the
        user's choices dropped) if they changed since it was built."""
        if state.plan is None or not state.quitar_paginas or not state.oscuridades:
            return None
        with state.lock:
            if state.paginas_blanco is None or state.paginas_blanco.boundaries != state.plan.boundaries:
                state.paginas_blanco = paginas_en_blanco(state, state.plan.boundaries)
            return state.paginas_blanco

    def _recordar_enunciado(revision: BlankPages) -> None:
        """After a statement choice changed (or was undone): this PDF's
        choices replace what the session remembered for its kinds."""
        elegidas = revision.kind_choices()
        for tipo in revision.statement_kinds():
            if tipo in elegidas:
                state.enunciado_recordado[tipo] = elegidas[tipo]
            else:
                state.enunciado_recordado.pop(tipo, None)

    def _respuesta_paginas_blanco(deshacer: int | None = None):
        revision = _revision_paginas_blanco()
        if revision is None:
            return _error("No se han pedido quitar páginas en blanco.", 404)
        assert state.plan is not None  # _revision_paginas_blanco checked it
        por_examen = exam_models(state.plan.boundaries, state.coincidencias)
        return jsonify({"ok": True, **serialize_blank_pages(
            revision, state.plan, modelos=por_examen, model_files=modelos(state, state.plan.boundaries),
            con_originales=bool(state.impresos), nombres_modelo=nombres_de_originales(state, state.plan.boundaries),
        ), **({"deshacer": deshacer} if deshacer is not None else {})})

    @app.get("/api/paginas-blanco")
    def paginas_blanco():
        """The blank-pages review screen (only with an option enabled on
        upload): statement page kinds and, per exam, the answer-sheet faces
        offered for removal -- blank and doubtful only."""
        return _respuesta_paginas_blanco()

    @app.post("/api/paginas-blanco/pagina")
    def paginas_blanco_pagina():
        revision = _revision_paginas_blanco()
        if revision is None:
            return _error("No se han pedido quitar páginas en blanco.", 404)
        antes = _instantanea()
        cuerpo = request.get_json(silent=True) or {}
        try:
            revision.set_page(int(cuerpo.get("pagina")), bool(cuerpo.get("quitar")))
        except (TypeError, ValueError) as exc:
            return _error(str(exc))
        return _respuesta_paginas_blanco(_guardar(antes))

    @app.post("/api/paginas-blanco/paginas")
    def paginas_blanco_paginas():
        """Several pages at once (the cleaning screen's "Quitar todas" /
        "Mantener todas": a pack of doubtful statement pages, or every
        doubtful answer face): {paginas:
        [...], quitar: bool}. Not decided: they stay amber
        (BlankPages.set_pages)."""
        revision = _revision_paginas_blanco()
        if revision is None:
            return _error("No se han pedido quitar páginas en blanco.", 404)
        antes = _instantanea()
        cuerpo = request.get_json(silent=True) or {}
        try:
            paginas = [int(p) for p in cuerpo.get("paginas") or []]
            revision.set_pages(paginas, bool(cuerpo.get("quitar")))
        except (TypeError, ValueError) as exc:
            return _error(str(exc))
        return _respuesta_paginas_blanco(_guardar(antes))

    @app.post("/api/paginas-blanco/tipo")
    def paginas_blanco_tipo():
        revision = _revision_paginas_blanco()
        if revision is None:
            return _error("No se han pedido quitar páginas en blanco.", 404)
        antes = _instantanea()
        cuerpo = request.get_json(silent=True) or {}
        try:
            # Any kind the review offers: the built-in ones (PageKind) or one
            # per original page (blank_pages.original_kind); set_kind checks.
            revision.set_kind(str(cuerpo.get("tipo")), bool(cuerpo.get("quitar")))
        except (TypeError, ValueError) as exc:
            return _error(str(exc))
        _recordar_enunciado(revision)
        return _respuesta_paginas_blanco(_guardar(antes))

    @app.post("/api/paginas-blanco/ninguna")
    def paginas_blanco_ninguna():
        revision = _revision_paginas_blanco()
        if revision is None:
            return _error("No se han pedido quitar páginas en blanco.", 404)
        antes = _instantanea()
        revision.remove_none()
        _recordar_enunciado(revision)
        return _respuesta_paginas_blanco(_guardar(antes))

    @app.post("/api/paginas-blanco/propuesta")
    def paginas_blanco_propuesta():
        revision = _revision_paginas_blanco()
        if revision is None:
            return _error("No se han pedido quitar páginas en blanco.", 404)
        antes = _instantanea()
        revision.restore()
        _recordar_enunciado(revision)
        return _respuesta_paginas_blanco(_guardar(antes))

    @app.get("/api/pagina-contraste/<int:pagina>")
    def pagina_contraste(pagina: int):
        """A page in grey with its contrast stretched (the blank-pages
        screen: faint pencil looks blank otherwise). `?dpi=` 40-110: small
        for the cards, large for the magnifier."""
        if state.pdf is None:
            return _error("Primero carga los archivos.")
        if not (0 <= pagina < state.pdf.page_count):
            return _error("Página fuera de rango.", 404)
        try:
            dpi = int(request.args.get("dpi", 80))
        except ValueError:
            return _error("Resolución no válida.")
        if not (40 <= dpi <= 110):
            return _error("Resolución no válida.")
        return send_file(io.BytesIO(state.pdf.contrast_image(pagina, dpi=dpi)), mimetype="image/png")

    @app.post("/api/confirmar")
    def confirmar():
        if state.plan is None:
            return _error("Todavía no se han detectado los cortes.", 404)

        revision = _revision_paginas_blanco()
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
                return _error(f"No se pudo generar el archivo .zip: {exc}")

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

    @app.get("/api/descargar-zip")
    def descargar_zip():
        """The main ZIP number `n` (0 by default; one per model when there
        are several)."""
        try:
            n = int(request.args.get("n", 0))
        except ValueError:
            return _error("Petición no válida.")
        if not 0 <= n < len(state.zips) or not state.zips[n][1].exists():
            return _error("Todavía no se ha generado el archivo .zip.", 404)
        ruta = state.zips[n][1]
        return send_file(ruta, as_attachment=True, download_name=ruta.name)

    @app.get("/api/descargar-zip-casos-especiales")
    def descargar_zip_casos_especiales():
        if state.zip_casos_especiales_path is None or not state.zip_casos_especiales_path.exists():
            return _error("Todavía no se ha generado el archivo .zip de casos especiales.", 404)
        return send_file(
            state.zip_casos_especiales_path,
            as_attachment=True,
            download_name=state.zip_casos_especiales_path.name,
        )

    @app.post("/api/confirmar/limpiar")
    def limpiar_confirmacion():
        """Deletes the per-student output folders and both zips (main +
        special cases), if they exist. Called by the review/confirm
        screen's 'Volver' and 'Volver a la pantalla principal' buttons -- both leave that
        screen unconditionally (whether or not a zip was ever generated),
        so this is a best-effort, idempotent cleanup rather than something
        gated on state.plan or either zip path being set.
        """
        with state.lock:
            _borrar_salida(state)
        return jsonify({"ok": True})

    @app.post("/api/quitar-archivos")
    def quitar_archivos():
        """«Quitar los archivos cargados»: any analysis stopped, every
        uploaded file, the review and its output gone, and this session's
        memory of the exam (the «Enunciado» choices) with them."""
        state.stop_detection()
        with state.lock:
            _borrar_salida(state)
            state.reset_upload()
            state.forget_exam()
            shutil.rmtree(state.work_dir / "escaneos", ignore_errors=True)
            shutil.rmtree(state.work_dir / "originales", ignore_errors=True)
        return jsonify({"ok": True})

    @app.post("/api/heartbeat")
    def heartbeat():
        return jsonify({"ok": True})

    @app.post("/api/salir")
    def salir():
        server = app.config.get("SERVER")
        state.shutdown_requested = True

        def _shutdown_soon():
            time.sleep(0.3)
            if server is not None:
                server.shutdown()

        if server is not None:
            threading.Thread(target=_shutdown_soon, daemon=True).start()

        return jsonify({"ok": True, "mensaje": "Cerrando la aplicación..."})

    return app, state
