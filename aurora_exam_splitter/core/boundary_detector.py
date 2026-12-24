"""Exam-start detection. Kept behind an abstract interface so the detection
criterion (today: the covers' look, cover_look.py -- keyword splits were
dropped: the look found every split on every test stack, and words now tell models apart, model_words.py) can be swapped
for a different one later without touching
split_plan.py, exporter.py, or the rest of the pipeline.

Also home to the OCR engine itself (build_ocr_engine: PP-OCRv5 through
RapidOCR 3.x, OCR_MODELS) and to the OCR lines each detection keeps per
page (OcrLine, RapidOcrBoundaryDetector.page_lines), which name reading
(name_reader.py) works on.
"""

import struct
from abc import ABC, abstractmethod
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import cover_look
from .pdf_source import PdfSource

ProgressCallback = Callable[[int, int], None]
"""Called as (pages_processed_so_far, total_pages_to_process)."""


@dataclass(frozen=True)
class OcrLine:
    """One line of text OCR read on a page, with its box as fractions of
    the page: x over the width, y over the WHOLE page height (not the
    header crop), so lines from crops of different heights compare."""

    text: str
    box: tuple[float, float, float, float]  # x0, y0, x1, y1


class ExamBoundaryDetector(ABC):
    @abstractmethod
    def detect(self, pdf: PdfSource, on_progress: ProgressCallback | None = None) -> list[int]:
        """Returns the 0-indexed page numbers where a new exam starts.
        `on_progress`, if given, is called after each candidate page is
        processed -- lets a caller (e.g. the web layer) report live
        progress for a long-running scan without this module knowing
        anything about threads, HTTP, or polling."""


def candidate_boundary_pages(total_pages: int) -> list[int]:
    """0-indexed pages eligible to be an exam start (0, 2, 4, ...) -- shared
    by the detector itself and by the UI's manual-split page list, so both
    agree on which pages a split is allowed to start on."""
    return list(range(0, total_pages, 2))


# PaddleOCR's PP-OCRv5 models through RapidOCR 3.x: the mobile detector and
# the Latin recogniser (Spanish names, accents). Chosen on the test
# stacks: with the same matching it read
# 109-110 of 112 names right against 106 with PP-OCRv4, on smaller (~13 MB)
# and faster models, finding exactly the same splits.
OCR_MODELS = ("ch_PP-OCRv5_det_mobile.onnx", "latin_PP-OCRv5_rec_mobile.onnx", "ch_ppocr_mobile_v2.0_cls_mobile.onnx")
"""The model files the engine below uses (rapidocr's package models/
folder); the build checks they're bundled (build.yml)."""


def _ocr_params() -> dict:
    from rapidocr import LangDet, LangRec, ModelType, OCRVersion

    return {  # rapidocr 3.x requires its enums here, not strings
        "Det.ocr_version": OCRVersion.PPOCRV5,
        "Det.model_type": ModelType.MOBILE,
        "Det.lang_type": LangDet.CH,
        "Rec.ocr_version": OCRVersion.PPOCRV5,
        "Rec.model_type": ModelType.MOBILE,
        "Rec.lang_type": LangRec.LATIN,
        "Global.log_level": "warning",
    }


SPINNING = "session.intra_op.allow_spinning"
"""onnxruntime's per-session switch for idle threads busy-waiting for work
(on by default). Every session the app makes turns it off (session_options):
on a hybrid Windows CPU (i7-12700: 8 P + 4 E cores) spinning made OCR 3.6x
slower -- 1390 vs 390 ms/page, slower than one thread (1137) -- and showed
as ~95% CPU; on a Mac M4 off is ~10% faster (326 vs 293). Measured with the
default thread count, which stays: a fixed 8 gained only ~5% on both."""


def session_options(spinning: bool = False, intra_op_threads: int = -1):
    """SessionOptions for an onnxruntime session (the name scorer's,
    ctc_scorer.py, and rapidocr's through build_ocr_engine)."""
    import onnxruntime as ort

    opciones = ort.SessionOptions()
    if not spinning:
        opciones.add_session_config_entry(SPINNING, "0")
    if intra_op_threads > 0:
        opciones.intra_op_num_threads = intra_op_threads
    return opciones


def build_ocr_engine(*, spinning: bool = False, intra_op_threads: int = -1):
    """Builds the OCR engine and loads its models. Slow -- callers that
    will detect more than once per process should build this once and reuse
    it (see RapidOcrBoundaryDetector's ocr_engine param; AppState caches it
    and the launcher warms it up at startup).

    Returns a callable with RapidOCR 1.x's shape -- image in (PNG bytes or
    an image array), `([[box points, text, score], ...] or None, elapsed)`
    out -- so detection, name reading and the tests' fake engines don't
    depend on the 3.x result object.

    rapidocr 3.x loads each model lazily, on the first read that needs it,
    and downloads it then if missing (pinned by the rapidocr version in
    requirements.lock, checksummed, into its package folder). So this reads
    one rendered word right away: the models are loaded here, not during
    the user's first analysis, and a build running this has fetched them
    all before packaging -- a packaged app finds them and never downloads.

    Spinning (see SPINNING) and the thread count aren't in rapidocr's
    config: its onnxruntime session is wrapped while the models load, so
    each gets session_options(). `spinning`/`intra_op_threads` exist for
    the thread benchmark (medida_hilos.py); the app uses the defaults."""
    from rapidocr import RapidOCR
    from rapidocr.inference_engine.onnxruntime import main as ort_rapidocr

    original = ort_rapidocr.InferenceSession

    def sesion(*args, **kwargs):
        propias = kwargs.get("sess_options")
        if propias is not None:
            if not spinning:
                propias.add_session_config_entry(SPINNING, "0")
            if intra_op_threads > 0:
                propias.intra_op_num_threads = intra_op_threads
        return original(*args, **kwargs)

    def leer(imagen):
        if isinstance(imagen, bytes):
            import cv2
            import numpy as np

            imagen = cv2.imdecode(np.frombuffer(imagen, dtype=np.uint8), cv2.IMREAD_COLOR)  # BGR, as 1.x read PNGs
        r = motor(imagen)
        if r.boxes is None or r.txts is None:
            return None, r.elapse
        lineas = zip(r.boxes, r.txts, r.scores, strict=True)
        return [[caja.tolist(), texto, float(p)] for caja, texto, p in lineas], r.elapse

    ort_rapidocr.InferenceSession = sesion
    try:
        motor = RapidOCR(params=_ocr_params())
        leer(_palabra_de_prueba())  # loads all three models, with the wrapper on
    finally:
        ort_rapidocr.InferenceSession = original
    return leer


def _palabra_de_prueba() -> bytes:
    """A rendered word (PNG), enough for detection, the orientation
    classifier and recognition to each load their model."""
    import pymupdf

    doc = pymupdf.open()
    pagina = doc.new_page(width=300, height=80)
    pagina.insert_text((20, 55), "EXAMEN", fontsize=36)
    png = pagina.get_pixmap(dpi=150).tobytes("png")
    doc.close()
    return png


LOOK_DPI = 50
"""The whole page, rendered grey only for its look (cover_look's 40 x 56
grid): low resolution is enough. Decoding the scanned image is most of
the cost (6-28 ms a page on the test stacks, against ~800 ms of OCR);
below 50 dpi a statement's later page that prints the cover's header
came within 0.01 of the doubtful band."""


class RapidOcrBoundaryDetector(ExamBoundaryDetector):
    """Only odd pages (0-indexed: 0, 2, 4, ...) are checked, since each exam
    is assumed to start on an odd page. The app always builds it through
    web.pipeline.detector_lectura_nombres (top 30% at 200 dpi, red and blue
    swapped: the names' band too); the defaults below (20% at 150 dpi)
    only serve tests that look at covers alone."""

    def __init__(
        self,
        *,
        header_height_fraction: float = 0.20,
        dpi: int = 150,
        swap_red_blue: bool = False,
        ocr_engine=None,
        originals: Sequence[Path] = (),
        model_words: Sequence[str] = (),
    ):
        """`ocr_engine`: an existing RapidOCR instance to reuse (building one
        loads 3 ONNX models and is noticeably slow). Pass one in when
        detecting more than once in the same process -- e.g. the web layer
        caches a single engine in AppState across requests. If omitted, one
        is lazily built and owned by this detector, which is fine for a
        single one-off detection (tests, standalone scripts)."""
        self._header_height_fraction = header_height_fraction
        self._dpi = dpi
        # Reading names (the app always does): hand OCR the pixels in RGB order where it expects
        # BGR, i.e. red and blue swapped. Blue handwriting then reaches the
        # model as red, which it reads markedly better (a free-style test
        # stack: 37/37 names vs 31/37; others unchanged; splits found
        # identically).
        self._swap_red_blue = swap_red_blue
        self._ocr = ocr_engine
        # The words that tell the exam's models apart (model_words.py): a
        # model whose covers don't look like the others' is found by them.
        self._model_words = [w for w in model_words if w.strip()]
        # The exam's original PDFs (core/originals.py): their first pages
        # pick the reference cover -- the scanned page most like one --
        # instead of page 1 of the scan, which then needn't be a cover.
        self._originals = list(originals)
        self._anchor_from_originals: Any = None  # the reference picked from them, by the last detect()
        # Every candidate page's lines from the last detect(): what the
        # name reader (core/name_reader.py) matches against, so reading
        # names needs no second OCR pass.
        self.page_lines: dict[int, list[OcrLine]] = {}
        # Every candidate page's similarity to the reference covers' look
        # (page 1's, or picked with the originals, or found by the model
        # words; cover_look.py): the splits and the splits screen's second
        # opinion.
        self.cover_scores: dict[int, float] = {}
        # Pages found scanned upside down by the last detect(), and turned
        # (PdfSource.turn_upside_down) before OCR read them.
        self.upside_down: list[int] = []
        # Each candidate page's look and the reference look(s) the last
        # detect() started from: the web layer recomputes the second
        # opinion from them when the splits change (cover_look.consensus).
        self.fingerprints: dict[int, Any] = {}
        self.anchors: list = []
        # ...and each one turned 180 degrees: a statement page scanned
        # upside down still looks like the others turned (problems.py).
        self.turned_fingerprints: dict[int, Any] = {}
        # Sheets found scanned back first by the last detect() (a statement
        # fed face-down: its cover on the even page), by the odd page of
        # each, and swapped (PdfSource.swap_with_next) -- see _face_down().
        self.face_down: list[int] = []

    def _get_ocr(self):
        if self._ocr is None:
            self._ocr = build_ocr_engine()
        return self._ocr

    def detect(self, pdf: PdfSource, on_progress: ProgressCallback | None = None) -> list[int]:
        ocr = self._get_ocr()
        candidates = candidate_boundary_pages(pdf.page_count)
        self.page_lines = {}
        arriba: dict[int, Any] = {}  # each page's look, as scanned
        abajo: dict[int, Any] = {}  # ...and turned 180 degrees: an upside-down cover's, upright
        for i, page_index in enumerate(candidates, start=1):
            self._read(pdf, ocr, page_index)
            arriba[page_index], abajo[page_index] = self._looks(pdf, page_index)
            if on_progress is not None:
                on_progress(i, len(candidates))

        # The reference look of a cover, then the covers scanned upside down:
        # turned, read again (only those), their look updated.
        anclas = self._anchors(arriba, abajo)
        self.upside_down = sorted(
            p for p in candidates
            if (girada := max(float(abajo[p] @ a) for a in anclas)) >= cover_look.COVER
            and girada > max(float(arriba[p] @ a) for a in anclas)
        )
        for p in self.upside_down:
            pdf.turn_upside_down(p)
            self._read(pdf, ocr, p)
            arriba[p], abajo[p] = abajo[p], arriba[p]
        if 0 in self.upside_down and not self._originals:
            anclas = [arriba[0]]  # page 1 itself was the upside-down one: now upright
        self.face_down = self._face_down(pdf, ocr, candidates, arriba, abajo, anclas)

        primera_portada = self._anchor_from_originals is None  # a scan needn't start with a cover then
        self.fingerprints = arriba
        self.turned_fingerprints = abajo
        self.anchors = anclas
        self.cover_scores = self._scores(arriba, anclas, primera_portada)
        # A model whose covers look different (no originals for it): the
        # pages with its word that aren't covers yet give one more reference.
        if extra := self._anchors_from_words(arriba, primera_portada):
            self.anchors = [*anclas, *extra]
            self.cover_scores = self._scores(arriba, self.anchors, primera_portada)
        return cover_look.covers(self.cover_scores, first_is_cover=primera_portada)

    @staticmethod
    def _scores(arriba: dict, anclas: list, primera_portada: bool) -> dict[int, float]:
        """Each page's similarity to the reference covers: the median look
        of the covers found, not one page (cover_look.consensus) -- twice,
        as the covers found may change."""
        scores = cover_look.similarities(arriba, anclas)
        for _ in range(2):
            encontradas = cover_look.covers(scores, first_is_cover=primera_portada)
            scores = cover_look.similarities(arriba, cover_look.consensus(arriba, encontradas, anclas))
        return scores

    def _anchors_from_words(self, arriba: dict, primera_portada: bool) -> list:
        """One more reference look per model word whose pages aren't covers
        by look yet: the median look of those pages, if they look alike.
        Covers are never on consecutive sheets, so a group that would put
        two there is answer sheets carrying the word ("Examen parcial --
        hoja de respuestas"), not covers: left out."""
        import numpy as np

        from .model_words import pages_with

        portadas = set(cover_look.covers(self.cover_scores, first_is_cover=primera_portada))
        nuevas = []
        for palabra in self._model_words:
            paginas = [p for p in pages_with(self.page_lines, palabra)
                       if p in arriba and p not in portadas]
            if not paginas:
                continue
            mediana = np.median(np.stack([arriba[p] for p in paginas]), axis=0)
            mediana = mediana - mediana.mean()
            norma = float(np.linalg.norm(mediana))
            if norma <= 1e-6:
                continue
            mediana = mediana / norma
            grupo = {p for p in paginas if float(arriba[p] @ mediana) >= cover_look.COVER}
            todas = sorted(portadas | grupo)
            pares = zip(todas, todas[1:], strict=False)
            if not grupo or any(b - a <= 2 and (a in grupo or b in grupo) for a, b in pares):
                continue
            nuevas.append(mediana)
            portadas |= grupo
        return nuevas

    def read_lines(self, pdf: PdfSource, page_index: int) -> list[OcrLine]:
        """One page's header read, outside a detection (a quick look)."""
        self._read(pdf, self._get_ocr(), page_index)
        return self.page_lines.pop(page_index)

    def _read(self, pdf: PdfSource, ocr, page_index: int) -> None:
        """OCR on a page's header band: its lines kept (names, model words)."""
        def leer() -> list[OcrLine]:
            imagen, ancho_px, alto_px = self._header(pdf, page_index)
            result, _ = ocr(imagen)
            return _lines_from_result(result, ancho_px, alto_px, self._header_height_fraction)

        banda = ("ocr", self._header_height_fraction, self._dpi, self._swap_red_blue)
        self.page_lines[page_index] = pdf.recall(banda, page_index, leer)

    def _face_down(self, pdf: PdfSource, ocr, candidates: list[int], arriba: dict, abajo: dict,
                   anclas: list) -> list[int]:
        """Sheets scanned back first -- a statement fed face-down puts its
        cover on an even page, where no exam can start -- swapped, and the
        cover now on the odd page read (OCR and look). A sheet counts when
        its even page looks like a cover (against the reference) and its
        odd page doesn't but looks like a **cover's back**: the page after
        each cover found, rendered small -- scanned pages, with the
        scanner's artifacts, like the reference cover. Then only the even pages after such odd pages are
        rendered. When the covers' backs don't look alike (blank, or
        varied), every even page after a non-cover is checked instead.
        A sheet flipped over its short edge comes out face-down AND upside
        down (both pages turned): the odd page turned (already measured
        for the upside-down covers) against the backs, and the even page
        turned against the cover -- then the pages
        are swapped and both turned. On a 349-exam test stack: exactly its
        7 face-down statements."""
        import numpy as np

        def portada(huella) -> bool:
            return max(float(huella @ a) for a in anclas) >= cover_look.COVER

        portadas = [p for p in candidates if portada(arriba[p]) and p + 1 < pdf.page_count]
        reversos = [self._looks(pdf, p + 1)[0] for p in portadas]
        referencia = None
        if len(reversos) >= 2:
            mediana = np.median(np.stack(reversos), axis=0)
            norma = float(np.linalg.norm(mediana))
            if norma > 1e-6:
                mediana = mediana / norma
                if float(np.median([r @ mediana for r in reversos])) >= cover_look.COVER:
                    referencia = mediana  # the covers' backs share a look: a printed statement page

        volteadas: list[tuple[int, bool]] = []  # (odd page, also upside down)
        for p in candidates:
            if p + 1 >= pdf.page_count or p in portadas or portada(arriba[p]):
                continue
            derecha = referencia is None or float(arriba[p] @ referencia) >= cover_look.COVER
            del_reves = referencia is None or float(abajo[p] @ referencia) >= cover_look.COVER
            if not (derecha or del_reves):
                continue
            recta, girada = self._looks(pdf, p + 1)
            if derecha and portada(recta):
                volteadas.append((p, False))
            elif del_reves and portada(girada):
                volteadas.append((p, True))
        for p, girar in volteadas:
            pdf.swap_with_next(p)
            if girar:
                pdf.turn_upside_down(p)
                pdf.turn_upside_down(p + 1)
            self._read(pdf, ocr, p)
            arriba[p], abajo[p] = self._looks(pdf, p)
        return [p for p, _ in volteadas]

    @staticmethod
    def _looks(pdf: PdfSource, page_index: int) -> tuple[Any, Any]:
        """A page's look as scanned and turned 180 degrees (a cover scanned
        upside down looks like one turned): the whole page, one small render.
        The whole page, not the header band OCR reads: a statement's later
        page may print the cover's very header (a two-sheet statement: 0.88-0.92
        like a cover by the band, 0.59 at most by the whole page; covers
        0.91 at least either way)."""
        import numpy as np

        def medir() -> tuple[Any, Any]:
            gris = pdf.page_gray(page_index, dpi=LOOK_DPI)
            return (cover_look.fingerprint(gris, 1.0),
                    cover_look.fingerprint(np.ascontiguousarray(gris[::-1, ::-1]), 1.0))

        return pdf.recall("look", page_index, medir)

    def _anchors(self, arriba: dict, abajo: dict) -> list:
        """The look(s) of a cover to compare every page with. With the
        originals: the scanned page most like an original's first page, as
        it reads upright (scans resemble scans much more than the clean
        original: covers 0.91+ against such a page, 0.64+ against the
        original itself). An original only counts when a page matches it
        (ORIGINAL_MATCH), and only those whose lookalikes are the main
        one's (exam models share a template): a formula sheet's first page
        matches pages inside exams, not their starts. Without originals, or
        none matching: page 1 -- or, when more pages look like covers
        upside down than the right way up against it, page 1 is the one
        upside down: turned."""
        self._anchor_from_originals = None
        if self._originals:
            candidatas = []
            for ruta in self._originals:
                with PdfSource(ruta) as original:
                    o = self._looks(original, 0)[0]
                    cabecera = cover_look.fingerprint(
                        original.header_pixels(0, height_fraction=self._header_height_fraction, dpi=LOOK_DPI),
                        self._header_height_fraction)
                mejor = max(arriba, key=lambda p: max(float(arriba[p] @ o), float(abajo[p] @ o)))
                derecha, girada = float(arriba[mejor] @ o), float(abajo[mejor] @ o)
                if max(derecha, girada) < cover_look.ORIGINAL_MATCH:
                    continue
                ancla = arriba[mejor] if derecha >= girada else abajo[mejor]
                parecidas = {p for p in arriba
                             if max(float(arriba[p] @ ancla), float(abajo[p] @ ancla)) >= cover_look.COVER}
                with PdfSource(ruta) as original:
                    paginas_original = original.page_count
                candidatas.append((ancla, parecidas, paginas_original, cabecera))
            if candidatas:
                # The most lookalikes, the earliest on a tie: covers come
                # before the sheets handed in with them.
                principal = max(candidatas, key=lambda c: (len(c[1]), -min(c[1])))
                self._anchor_from_originals = principal[0]
                # Every exam model counts, whatever its cover looks like
                # (FINAL and PARCIAL may differ) -- but a one-sheet original
                # found once inside nearly every exam is a formula sheet
                # dropped among the originals: left out, unless its first
                # page prints the main one's header (exam models share a
                # template; a second exam's covers interleaved with the
                # first's sit one inside each of its exams too).
                return [a for a, parecidas, n, cabecera in candidatas
                        if parecidas & principal[1] or float(cabecera @ principal[3]) >= SAME_TEMPLATE
                        or not _loose_sheet(n, parecidas, principal[1])]
        primera = min(arriba)
        ancla = arriba[primera]
        derechas = sum(1 for p in arriba if p != primera and float(arriba[p] @ ancla) >= cover_look.COVER)
        giradas = sum(1 for p in arriba if p != primera
                      and cover_look.COVER <= float(abajo[p] @ ancla) > float(arriba[p] @ ancla))
        if giradas >= 2 and giradas > derechas:
            return [abajo[primera]]
        return [ancla]

    def _header(self, pdf: PdfSource, page_index: int):
        """(image for OCR, width px, height px) of a page's header band."""
        if self._swap_red_blue:
            imagen = pdf.header_pixels(page_index, height_fraction=self._header_height_fraction, dpi=self._dpi)
            alto_px, ancho_px = imagen.shape[:2]
            return imagen, ancho_px, alto_px
        imagen = pdf.header_image(page_index, height_fraction=self._header_height_fraction, dpi=self._dpi)
        ancho_px, alto_px = struct.unpack(">II", imagen[16:24])  # PNG IHDR: width, height
        return imagen, ancho_px, alto_px


SAME_TEMPLATE = 0.5
"""Similarity of two originals' first-page header bands from which they are
exam models of one template, never a loose sheet: on the test stacks exam
originals 0.76-1.00 to each other, formula sheets 0.08 at most."""

LOOSE_SHEET_SHARE = 0.8
"""An original whose lookalikes are inside at least this share of the main
exams (one each) is a loose sheet, not a model (_loose_sheet)."""


def _loose_sheet(paginas_original: int, parecidas: set[int], principales: set[int]) -> bool:
    """Whether an original looks like a sheet handed in with the exams
    (formulas...) rather than an exam model: one sheet at most, its
    lookalikes at most one inside each main exam, in nearly all of them."""
    if paginas_original > 2 or not parecidas or not principales:
        return False
    inicios = sorted(principales)
    por_examen: dict[int, int] = {}
    for p in parecidas:
        anteriores = [i for i in inicios if i < p]
        if not anteriores:
            return False
        por_examen[anteriores[-1]] = por_examen.get(anteriores[-1], 0) + 1
    return max(por_examen.values()) == 1 and len(por_examen) >= LOOSE_SHEET_SHARE * len(inicios)


def _lines_from_result(result, ancho: int, alto: int, height_fraction: float) -> list[OcrLine]:
    """RapidOCR's [(box points in pixels, text, score)] -> OcrLines in page
    fractions, given the size (pixels) of the image OCR saw."""
    if not result:
        return []
    lineas = []
    for item in result:  # [points, text, score]; read by position, skip a line without a box
        puntos, texto = item[0], item[1]
        if not puntos:
            continue
        xs = [pt[0] / ancho for pt in puntos]
        ys = [pt[1] / alto * height_fraction for pt in puntos]
        lineas.append(OcrLine(text=texto, box=(min(xs), min(ys), max(xs), max(ys))))
    return lineas
