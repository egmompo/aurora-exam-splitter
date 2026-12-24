"""The analysis, as a background job (POST /api/detectar starts it): OCR
and the splits, the names read, every page measured for the originals and
the cleaning -- reporting progress, and stopping at its next page when its
upload goes stale (a new upload, «Cancelar»). Also how the detector and the
name reader are set up, which the tests use too."""

import dataclasses
from pathlib import Path

from ..core import cover_look
from ..core.blank_pages import BlankPages, position_kind, score_pages, upside_down_cover_backs, upside_down_sheets
from ..core.boundary_detector import RapidOcrBoundaryDetector, candidate_boundary_pages
from ..core.ctc_scorer import CtcLineScorer
from ..core.name_reader import NameReader
from ..core.name_zone import HEADER_FRACTION
from ..core.originals import Originals
from ..core.pdf_source import PdfSource
from ..core.problems import ProblemReader, statement_fronts
from ..core.split_plan import NoReading, SplitPlan
from . import conservar
from .modelos import modelos_por_examen
from .state import STAGE_DONE, STAGE_ERROR, STAGE_NAMES, STAGE_OCR, STAGE_PAGES, STAGE_PROBLEMS, AppState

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


def lector_de_banda(pdf: PdfSource) -> CtcLineScorer:
    """The recogniser on the very pixels detection read (names, problems)."""

    def banda(pagina: int):
        return pdf.header_pixels(pagina, height_fraction=LECTURA_FRACCION, dpi=LECTURA_DPI)

    return CtcLineScorer(banda, LECTURA_FRACCION, recall=pdf.recall)


def lector_de_nombres(pdf: PdfSource, page_lines: dict, roster: list,
                      grupos: dict[str, str] | None = None) -> NameReader:
    """The name reader the app uses: every Moodle student as a candidate,
    names scored directly against each handwriting line with the
    recogniser's character probabilities (ctc_scorer.py), on the same
    pixels the reading detector read; with Moodle's course table
    (`grupos`), the group written on the exams counts too. One place, for
    the tests too."""
    return NameReader(
        page_lines,
        [(s.id_alumno, s.nombre) for s in roster],
        scorer=lector_de_banda(pdf),
        groups=grupos,
    )


def comprimir(oscuridad) -> bytes:
    """A darkness array as PNG bytes: mostly white, so a few tens of KB per
    page instead of ~300 KB raw -- kept in memory for the whole run."""
    import cv2

    ok, png = cv2.imencode(".png", oscuridad)
    if not ok:
        raise RuntimeError("No se pudo guardar la medida de una página.")
    return png.tobytes()


def descomprimir(png: bytes):
    import cv2
    import numpy as np

    return cv2.imdecode(np.frombuffer(png, dtype=np.uint8), cv2.IMREAD_UNCHANGED)


def enunciado_por_aspecto(state: AppState, boundaries: list[int], *, huellas: tuple[dict, dict] | None = None,
                          con_modelos: bool = True) -> dict[int, str]:
    """Without the originals, the statement's fronts after the cover (front
    -> its kind, blank_pages.position_kind): each exam's first fronts while
    nearly every exam's front there looks alike (problems.statement_fronts),
    compared within each model (the models screen's, with two or more) --
    the cleaning's statement pages and the problems screen's. `huellas`:
    the fronts' (upright, turned) looks, the detection's before they're
    saved (state.huellas_portada/_giradas otherwise); `con_modelos=False`:
    every exam together (during detection: no model decided yet)."""
    total = state.pdf.page_count if state.pdf is not None else state.plan.total_pages if state.plan else 0
    derechas, giradas = huellas if huellas is not None else (state.huellas_portada, state.huellas_giradas)
    fines = [*boundaries[1:], total]
    modelos = modelos_por_examen(state, boundaries) if con_modelos else {}
    grupos: dict[str | None, list[tuple[int, int]]] = {}
    for inicio, fin in zip(boundaries, fines, strict=True):
        grupos.setdefault(modelos.get(inicio), []).append((inicio, fin))
    frentes: dict[int, str] = {}
    for modelo, examenes in grupos.items():
        aspecto = [[(derechas[p], giradas[p]) for p in range(inicio, fin, 2) if p in derechas and p in giradas]
                   for inicio, fin in examenes]
        for (inicio, _), n in zip(examenes, statement_fronts(aspecto), strict=True):
            for j in range(1, n):
                frentes[inicio + 2 * j] = position_kind(j, modelo if len(grupos) > 1 else None)
    return frentes


def paginas_en_blanco(state: AppState, boundaries: list[int], on_progress=None, *,
                      oscuridades: dict[int, bytes] | None = None,
                      coincidencias: dict | None = None, frentes_enunciado: dict[int, str] | None = None,
                      anterior: BlankPages | None = None) -> BlankPages:
    """The blank-pages review for these splits, from the darkness measured
    during detection (state.oscuridades; the job passes its own before
    they're saved). Without the originals, the statement's fronts found by
    look (`frentes_enunciado`: enunciado_por_aspecto's, by default for the
    current models). `anterior`: the review for these splits before the
    statement changed (a model changed): kinds with the same pages keep
    their scores. One place, for the tests too."""
    assert state.pdf is not None
    oscuridades = state.oscuridades if oscuridades is None else oscuridades
    coincidencias = state.coincidencias if coincidencias is None else coincidencias
    if frentes_enunciado is None:
        frentes_enunciado = {} if coincidencias else enunciado_por_aspecto(state, boundaries)
    tipos, puntos = score_pages(
        boundaries, state.pdf.page_count, lambda p: descomprimir(oscuridades[p]), on_progress,
        matches=coincidencias, files=[n for n, _ in state.impresos], statement_fronts=frentes_enunciado,
        previous=(anterior.kinds(), anterior.scores()) if anterior is not None else None,
    )
    return BlankPages(boundaries, state.pdf.page_count, puntos, kinds=tipos, statement_fronts=frentes_enunciado,
                      statement=state.quitar_enunciado, sheets=state.quitar_hojas)


def extension_tinta(pdf: PdfSource, pagina: int) -> tuple[float, float] | None:
    """A page's header's horizontal ink extent (the assign screen's side trim)."""
    return pdf.recall("ink extent", pagina,
                      lambda: pdf.horizontal_ink_extent(pagina, (0.0, 0.0, 1.0, HEADER_FRACTION)))


def orientar_para_cortes(pdf: PdfSource, boundaries: list[int], oscuridades: dict[int, bytes],
                         giradas: set[int], thumbnails: dict[int, bytes],
                         extensiones: dict[int, tuple[float, float]]) -> set[int]:
    """Pages scanned upside down that only the splits tell: printed cover
    backs that match the other exams' turned, and answer-sheet fronts with
    their printed header at the bottom (core/blank_pages.py) -- found for
    `boundaries` and turned in the PDF and in their darkness; `giradas`, the
    pages this turned for other splits before, turned back where these
    splits don't call for it. The new set. Covers (turned during detection)
    and pages an original matched turned don't depend on the splits."""
    def como_escaneada(p: int):
        d = descomprimir(oscuridades[p])
        return d[::-1, ::-1] if p in giradas else d

    total = pdf.page_count
    nuevas = (set(upside_down_cover_backs(boundaries, total, como_escaneada))
              | set(upside_down_sheets(boundaries, total, como_escaneada)))
    for p in sorted(nuevas ^ giradas):
        pdf.turn_upside_down(p)
        oscuridades[p] = comprimir(descomprimir(oscuridades[p])[::-1, ::-1])
        thumbnails.pop(p, None)  # rendered the other way up: drawn again on demand
        extensiones.pop(p, None)
        if p % 2 == 0 and (extension := extension_tinta(pdf, p)):
            extensiones[p] = extension
    return nuevas


def aspecto_tras_editar(state: AppState) -> None:
    """The splits changed: the second opinion against the median look
    of the splits as they are now (cover_look.consensus)."""
    if state.plan is not None and state.huellas_portada and state.anclas_portada:
        referencia = cover_look.consensus(state.huellas_portada, state.plan.boundaries, state.anclas_portada)
        state.aspecto_portada = cover_look.similarities(state.huellas_portada, referencia)


def orientar(state: AppState) -> None:
    """The pages the right way up for the CURRENT splits (orientar_para_cortes):
    redone when they changed since -- by an edit or an undo. Every screen
    after the splits' and the export come through here
    (aplicacion.comun.revision_paginas_blanco)."""
    if state.plan is None or state.pdf is None or not state.oscuridades:
        return
    cortes = state.plan.boundaries
    if state.orientada_para == cortes:
        return
    state.giradas_por_cortes = orientar_para_cortes(state.pdf, cortes, state.oscuridades, state.giradas_por_cortes,
                                                    state.thumbnails, state.extensiones_tinta)
    state.orientada_para = list(cortes)


def cargar_originales(archivos: list[tuple[str, Path]]) -> Originals:
    """The originals' pages as darkness arrays, ready to match against."""
    paginas = {}
    for nombre, ruta in archivos:
        with PdfSource(ruta) as pdf:
            for i in range(pdf.page_count):
                paginas[(nombre, i)] = pdf.darkness(i)
    return Originals(paginas)


class _Detenido(Exception):
    """A detection job whose upload went stale (a new upload, or
    «Cancelar»): raised at its next page so it stops there instead of
    running to the end for nothing."""


@dataclasses.dataclass
class _Lectura:
    """The OCR pass's results: the splits, and what the review screens
    show of each candidate page."""

    detector: RapidOcrBoundaryDetector
    boundaries: list[int]
    thumbnails: dict[int, bytes]
    extensiones: dict[int, tuple[float, float]]
    detectados: list[int]  # the splits as found; `boundaries`, with the user's of the review before


@dataclasses.dataclass
class _Medidas:
    """Every page measured (blank pages, originals): darkness, matches, and
    the cleaning review for the detected splits (None without a cleaning
    option)."""

    oscuridades: dict[int, bytes]
    coincidencias: dict
    paginas_blanco: BlankPages | None
    giradas_por_cortes: set[int] = dataclasses.field(default_factory=set)


def ejecutar_deteccion(state: AppState, generation: int) -> None:
    """Runs in a background thread, kicked off by POST /api/detectar:
    reads the headers (the splits), the names, and measures every page,
    reporting progress via state.set_progress() so GET /api/progreso can be
    polled. Nothing is saved to `state` until the very end, and only if
    `generation` is still the current upload's: a stale job (a new upload,
    «Cancelar») stops at its next page and leaves the newer state alone.
    """

    def seguir() -> None:
        if state.upload_generation != generation:
            raise _Detenido

    try:
        assert state.pdf is not None, "solo se lanza tras /api/subir, que ya ha fijado state.pdf"
        pdf = state.pdf
        lectura = _leer_cabeceras(state, pdf, seguir)
        plan = SplitPlan(
            total_pages=pdf.page_count,
            boundaries=lectura.boundaries,
            roster=state.roster,
            proposer=_leer_nombres(state, pdf, lectura, seguir),
        )
        cajas = _leer_problemas(state, pdf, lectura, seguir) if state.problemas is not None else {}
        medidas = (_medir_paginas(state, pdf, lectura, seguir)
                   if state.quitar_paginas or state.impresos else _Medidas({}, {}, None))
        seguir()
        state.plan = plan
        state.oscuridades = medidas.oscuridades
        state.coincidencias = medidas.coincidencias
        state.paginas_blanco = medidas.paginas_blanco
        state.giradas_por_cortes = medidas.giradas_por_cortes
        state.orientada_para = list(plan.boundaries) if medidas.oscuridades else None
        state.thumbnails = lectura.thumbnails
        state.extensiones_tinta = lectura.extensiones
        state.aspecto_portada = lectura.detector.cover_scores
        state.huellas_portada = lectura.detector.fingerprints
        state.huellas_giradas = lectura.detector.turned_fingerprints
        state.anclas_portada = lectura.detector.anchors
        state.cajas_problema = cajas
        state.lineas_paginas = lectura.detector.page_lines
        if (anterior := state.revision_anterior) is not None:
            conservar.reponer(state, anterior, lectura.detectados)
            if lectura.boundaries != lectura.detectados:
                aspecto_tras_editar(state)
            state.revision_anterior = None
        state.set_progress({"etapa": STAGE_DONE})
    except _Detenido:
        return
    except Exception as exc:  # noqa: BLE001 - surfaced to the user via /api/progreso
        if state.upload_generation == generation:
            state.set_progress({"etapa": STAGE_ERROR, "mensaje": str(exc)})


def _leer_cabeceras(state: AppState, pdf: PdfSource, seguir) -> _Lectura:
    """The OCR pass: each candidate page's header read (the splits, and the
    lines the names and model words are read from)."""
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
        seguir()
        pagina = candidatas[actual - 1]
        thumbnails[pagina] = pdf.recall("thumbnail", pagina, lambda: pdf.thumbnail(pagina))
        extension = extension_tinta(pdf, pagina)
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
    seguir()
    # Covers turned and sheets swapped (face-down statements) happen
    # after the pass that cached their thumbnail and ink extent: drop
    # the thumbnails (drawn again on demand) and measure again.
    for p in {*detector.upside_down, *detector.face_down, *(q + 1 for q in detector.face_down)}:
        thumbnails.pop(p, None)
        extensiones.pop(p, None)
        if p % 2 == 0 and (extension := extension_tinta(pdf, p)):
            extensiones[p] = extension
    detectados = boundaries
    boundaries = conservar.cortes(state.revision_anterior, detectados)
    return _Lectura(detector, boundaries, thumbnails, extensiones, detectados)


def _leer_nombres(state: AppState, pdf: PdfSource, lectura: _Lectura, seguir) -> NameReader | NoReading:
    """A second, shorter pass scores each handwriting line against every
    name (lector_de_nombres), with its own progress stage -- when there are
    names: without a Moodle table the exams are only split."""
    if not state.roster:
        return NoReading()
    lector = lector_de_nombres(pdf, lectura.detector.page_lines, state.roster,
                               state.curso.groups if state.curso else None)

    def progreso(hechas: int, total: int) -> None:
        seguir()
        state.set_progress({"etapa": STAGE_NAMES, "actual": hechas, "total": total})

    lector.prepare(lectura.boundaries, pdf.page_count, on_progress=progreso)
    seguir()
    return lector


def _leer_problemas(state: AppState, pdf: PdfSource, lectura: _Lectura, seguir) -> dict:
    """Splitting by problem: every candidate page's «Problema» box read from
    its own crop (core/problems.py), whatever the splits -- they may still
    change; which pages are answer sheets is decided on the problems
    screen. Its own progress stage."""

    def progreso(hechas: int, total: int) -> None:
        seguir()
        state.set_progress({"etapa": STAGE_PROBLEMS, "actual": hechas, "total": total})

    lector = ProblemReader(lector_de_banda(pdf), lectura.detector.page_lines)
    cajas = lector.read_crops(candidate_boundary_pages(pdf.page_count), on_progress=progreso)
    seguir()
    return cajas


def _medir_paginas(state: AppState, pdf: PdfSource, lectura: _Lectura, seguir) -> _Medidas:
    """Leaving blank pages out, or the exam's originals given: every page
    measured once (cheap: tens of ms per page) -- matched to the originals
    (each exam's model, one ZIP per model), and with a cleaning option
    scored for the detected splits; split edits re-score from these
    (core/blank_pages.py). Pages found upside down are turned here, in the
    PDF and in their measure."""
    boundaries = lectura.boundaries
    total = pdf.page_count
    pasos = 2 * total if state.quitar_paginas else total
    # With the exam's originals: each page matched to the page it
    # was printed from, on the same darkness (core/originals.py).
    originales = cargar_originales(state.impresos) if state.impresos else None
    oscuridades: dict[int, bytes] = {}
    coincidencias = {}
    for p in range(total):
        seguir()
        medida: dict = {}  # just measured: compared without decompressing it

        def medir(p: int = p, medida: dict = medida) -> bytes:
            medida[p] = pdf.darkness(p)
            return comprimir(medida[p])

        oscuridades[p] = pdf.recall("darkness", p, medir)
        if originales is not None:

            def comparar(p: int = p, medida: dict = medida, originales: Originals = originales):
                return originales.match(medida[p] if p in medida else descomprimir(oscuridades[p]))

            coincidencia = pdf.recall(("originals", state.firma_impresos), p, comparar)
            if coincidencia is not None:
                coincidencias[p] = coincidencia
        state.set_progress({"etapa": STAGE_PAGES, "actual": p + 1, "total": pasos})

    # Pages scanned upside down besides the covers (turned during
    # detection): statement and formula pages an original matched
    # turned, printed cover backs that match the others' turned, and
    # answer-sheet fronts with their printed header at the bottom.
    # Turned now -- in the PDF (so the student's PDF reads upright)
    # and in their measured darkness, before scoring.
    # The originals' evidence holds whatever the splits; the cover backs'
    # and sheet fronts' depends on them (orientar_para_cortes).
    for p in sorted(p for p, m in coincidencias.items() if m.turned and p not in boundaries):
        pdf.turn_upside_down(p)
        oscuridades[p] = comprimir(descomprimir(oscuridades[p])[::-1, ::-1])
        coincidencias[p] = dataclasses.replace(coincidencias[p], turned=False)
        lectura.thumbnails.pop(p, None)  # rendered before the turn: drawn again on demand
    giradas_por_cortes = orientar_para_cortes(pdf, boundaries, oscuridades, set(), lectura.thumbnails,
                                              lectura.extensiones)

    paginas_blanco = None
    if state.quitar_paginas:

        def progreso(hechas: int, de: int) -> None:
            seguir()
            state.set_progress({"etapa": STAGE_PAGES, "actual": total + hechas * total // max(de, 1),
                                "total": 2 * total})

        # the statement by look: every exam together (no model chosen yet;
        # the cleaning's review is redone if the models screen changes it)
        frentes = {} if coincidencias else enunciado_por_aspecto(
            state, boundaries, huellas=(lectura.detector.fingerprints, lectura.detector.turned_fingerprints),
            con_modelos=False)
        # The review before, of these same scans: its scores still hold for
        # the kinds with the same pages, if they are the same way up.
        antes = state.revision_anterior
        previa = antes.paginas_blanco if antes and antes.orientacion == conservar.orientacion(pdf) else None
        paginas_blanco = paginas_en_blanco(state, boundaries, progreso, oscuridades=oscuridades,
                                           coincidencias=coincidencias, frentes_enunciado=frentes, anterior=previa)
        # The statement choices made on the previous PDF of the
        # session (the next group of the same exam).
        paginas_blanco.carry_kind_choices(state.enunciado_recordado)
    return _Medidas(oscuridades, coincidencias, paginas_blanco, giradas_por_cortes)
