"""In-memory application state for the single local user/session.

This is a local desktop tool (binds to 127.0.0.1, one user per run), so a
single shared state object guarded by a lock is enough -- no database, no
per-session storage.
"""

import shutil
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

from ..core.blank_pages import BlankPages
from ..core.boundary_detector import build_ocr_engine
from ..core.originals import PageMatch
from ..core.pdf_source import PdfSource
from ..core.roster import Student
from ..core.split_plan import SplitPlan

WORK_DIR_PREFIX = "aurora_exam_splitter_"
ORPHAN_SWEEP_AGE_SECONDS = 2 * 60 * 60  # see limpiar_directorios_huerfanos()

# Progress stages surfaced to the UI while a detection job runs.
STAGE_IDLE = "inactivo"
STAGE_OCR = "ocr"
STAGE_NAMES = "nombres"  # scoring each handwriting line against every name
STAGE_PAGES = "paginas"  # leaving out blank pages: measuring every page (core/blank_pages.py)
STAGE_DONE = "listo"
STAGE_ERROR = "error"


def limpiar_directorios_huerfanos(excluir: Path, umbral_segundos: int = ORPHAN_SWEEP_AGE_SECONDS) -> None:
    """Removes leftover work_dir-style temp directories from previous runs
    that were never cleaned up -- e.g. the process was force-killed, crashed,
    or the machine lost power, so AppState.cleanup() never got to run. Only
    the OS's own eventual /tmp cleanup would otherwise remove them, which on
    Windows specifically often never happens automatically at all.

    This is a conservative age-based heuristic, not a true "is that process
    still alive" check (which would need cross-platform file locking this
    project doesn't have and can't fully validate from this sandbox): a
    directory is only removed if its mtime is older than `umbral_segundos`
    (default 2 hours -- past the 90-minute idle-timeout, so any
    legitimately still-running session should already have shut itself down
    and self-cleaned within that window). The narrow accepted risk: a
    second app instance launched while a first one has sat genuinely idle
    but alive (heartbeats only, no new file writes) for over 2 hours could
    sweep the first instance's directory. Given this is a single-session
    local tool normally launched once per task, that scenario is unlikely
    enough to accept rather than build real cross-platform process-liveness
    detection for it.
    """
    base = Path(tempfile.gettempdir())
    ahora = time.time()
    for ruta in base.glob(f"{WORK_DIR_PREFIX}*"):
        if ruta == excluir or not ruta.is_dir():
            continue
        try:
            antiguedad = ahora - ruta.stat().st_mtime
        except OSError:
            continue
        if antiguedad > umbral_segundos:
            shutil.rmtree(ruta, ignore_errors=True)


class AppState:
    def __init__(self):
        self.lock = threading.Lock()
        self.last_activity = time.time()
        self.shutdown_requested = False

        self.work_dir = Path(tempfile.mkdtemp(prefix=WORK_DIR_PREFIX))

        self.pdf: PdfSource | None = None
        # The scanned exam PDFs as uploaded, joined into self.pdf in this
        # order: (file name, its first page in the joined PDF).
        self.escaneos: list[tuple[str, int]] = []
        # The candidates for each exam (core/name_reader.py): the
        # assignment's table students, else the course table's, else none
        # (the exams are only split: see `salida`).
        self.roster: list[Student] = []
        # The assignment's table ("Tabla de la tarea", optional): Moodle's
        # participant ids, for folders ready for bulk upload.
        self.moodle_map: dict[str, str] = {}
        self.moodle_names: dict[str, str] = {}
        # The course table ("Tabla de grupos", optional): id_alumno -> class
        # group (core/groups.py), a folder or ZIP per group.
        self.grupos: dict[str, str] = {}
        # The words that tell the exam's models apart (upload screen,
        # core/model_words.py), and every candidate page's OCR lines from
        # detection, where they're read -- again on every split edit.
        self.palabras_modelo: list[str] = []
        self.lineas_paginas: dict[int, list] = {}
        # The models screen's choices: start page -> model (None: "Sin
        # modelo"); kept across split edits, used only for current splits.
        self.modelos_elegidos: dict[int, str | None] = {}
        # Exams whose chosen model differs from the one read, confirmed by
        # pressing it again (no longer amber).
        self.modelos_confirmados: set[int] = set()
        # The covers' model words read for one set of splits and words
        # (web.app.lecturas_palabras): every plan response needs them, and
        # reading them again took most of a click with 349 exams.
        self.cache_palabras: tuple[tuple, dict] | None = None
        # Undo (POST /api/deshacer): before each change on a review screen,
        # a copy of everything it can change, numbered; the browser's undo
        # history keeps those numbers. And the splits the user clicked
        # (their look's doubt no longer amber).
        self.deshacer: list[tuple[int, dict]] = []
        self.numero_deshacer = 0
        self.cortes_revisados: set[int] = set()
        # The splits screen's cards the user confirmed as they are
        # («Confirmar»): none of their ambers shows any more.
        self.cortes_confirmados: set[int] = set()
        # Leaving blank pages out (upload screen's options, core/blank_pages.py):
        # the statement beyond the cover, and unused answer-sheet faces.
        self.quitar_enunciado = False
        self.quitar_hojas = False
        # The statement pages' keep/remove choices made on the cleaning
        # screen (blank-page kind -> remove), kept across uploads -- the
        # next group of the same exam starts from them
        # (BlankPages.carry_kind_choices); forgotten by forget_exam().
        self.enunciado_recordado: dict[str, bool] = {}
        # page -> its darkness array (blank_pages.DPI) as PNG bytes: measured
        # once during detection, re-scored whenever the splits change.
        self.oscuridades: dict[int, bytes] = {}
        # The review of blank pages for the current splits; rebuilt (and its
        # choices dropped) when the splits change.
        self.paginas_blanco: BlankPages | None = None
        self.plan: SplitPlan | None = None
        self.thumbnails: dict[int, bytes] = {}  # pre-rendered during the "processing" step
        # page -> (x0, x1) horizontal ink extent of its header crop, measured in
        # the same pass; the assign screen trims the blank side margins to the
        # union of these over the current exam start pages.
        self.extensiones_tinta: dict[int, tuple[float, float]] = {}
        # page -> its header's similarity to the reference covers' (core/cover_look.py):
        # the splits screen's second opinion.
        self.aspecto_portada: dict[int, float] = {}
        # Each candidate page's look and the reference look(s) detection
        # started from: split edits recompute aspecto_portada against the
        # median of the current splits (cover_look.consensus).
        self.huellas_portada: dict[int, Any] = {}
        self.anclas_portada: list = []
        # The exam's original PDFs (optional, with quitar_enunciado): (file
        # name, saved path), and each scanned page's match among their pages
        # (core/originals.py) -- each exam's model, one ZIP per model.
        self.originales: list[tuple[str, Path]] = []
        # Other printed sheets handed in with the exam (a formula sheet,
        # tables...): matched like the originals, never a model nor a cover.
        self.extras: list[tuple[str, Path]] = []
        self.coincidencias: dict[int, PageMatch] = {}

        # The main ZIPs: one, or one per class group and/or exam model --
        # ((group or None, model or None), path) -- ready for Moodle.
        self.zips: list[tuple[tuple[str | None, str | None], Path]] = []
        # Separate from the main ZIPs on purpose -- see exporter.write_special_cases()'s
        # docstring for why unassigned/no-Moodle-id exams never go in the
        # same zip as the real, Moodle-ready submissions. None until (and
        # unless) a confirm actually produces at least one special case.
        self.zip_casos_especiales_path: Path | None = None

        self._ocr_engine = None  # lazily built, cached for the life of the process
        self._ocr_engine_lock = threading.Lock()

        self._progress_lock = threading.Lock()
        self.progress: dict = {"etapa": STAGE_IDLE}
        self.detection_thread: threading.Thread | None = None
        # Bumped on every reset_upload(); a background detection job checks
        # this before committing its results, so a stale job from a
        # previous upload can't clobber a newer one if the user re-uploads
        # while the old job is still running.
        self.upload_generation = 0

    def stop_detection(self, timeout: float = 60.0) -> None:
        """Stops a running detection job and waits for it: its generation
        goes stale, so it stops at its next page (a page being read can't
        be interrupted: about a second), and the next job starts clean --
        the shared OCR engine idle, the old PDF no longer read (deleting
        the scans folder under a reader fails on Windows). Idempotent."""
        with self.lock:
            hilo = self.detection_thread
            corriendo = hilo is not None and hilo.is_alive() and hilo is not threading.current_thread()
            if corriendo:  # nothing running: the generation stays (one bump per upload)
                self.upload_generation += 1
        if corriendo:
            assert hilo is not None
            hilo.join(timeout)
        # After it stopped: the page it was reading may still have reported
        # its progress once.
        self.set_progress({"etapa": STAGE_IDLE})

    @property
    def impresos(self) -> list[tuple[str, Path]]:
        """Every printed original given: the exam's (models) and the other
        sheets, in that order."""
        return [*self.originales, *self.extras]

    @property
    def quitar_paginas(self) -> bool:
        return self.quitar_enunciado or self.quitar_hojas

    def touch(self) -> None:
        self.last_activity = time.time()

    def get_ocr_engine(self):
        """Builds the RapidOCR engine once per process and reuses it --
        building one loads 3 ONNX models and is noticeably slow, so this
        avoids paying that cost again on every re-detection. Thread-safe
        double-checked init: the launcher warms this up in a background
        thread at startup (see launcher.py), which can race with a request
        thread calling this during/after that warmup."""
        if self._ocr_engine is None:
            with self._ocr_engine_lock:
                if self._ocr_engine is None:
                    self._ocr_engine = build_ocr_engine()
        return self._ocr_engine

    def set_progress(self, progress: dict) -> None:
        with self._progress_lock:
            self.progress = progress

    def get_progress(self) -> dict:
        with self._progress_lock:
            return dict(self.progress)

    @property
    def salida(self) -> str:
        """What the upload's Moodle tables make:
        "numerados" (neither: the exams split and numbered, 0001.pdf...),
        "curso" (the course table only: names read, one PDF per student
        named after them, in a folder per group) or "moodle" (the
        assignment's table: folders ready for Moodle's bulk upload, per
        group too with the course table)."""
        if not self.roster:
            return "numerados"
        return "moodle" if self.moodle_map else "curso"

    def reset_upload(self) -> None:
        if self.pdf is not None:
            self.pdf.close()
        self.pdf = None
        self.escaneos = []
        self.roster = []
        self.moodle_map = {}
        self.moodle_names = {}
        self.grupos = {}
        self.quitar_enunciado = False
        self.quitar_hojas = False
        self.oscuridades = {}
        self.paginas_blanco = None
        self.plan = None
        self.thumbnails = {}
        self.extensiones_tinta = {}
        self.aspecto_portada = {}
        self.huellas_portada = {}
        self.anclas_portada = []
        self.lineas_paginas = {}
        self.modelos_elegidos = {}
        self.modelos_confirmados = set()
        self.cache_palabras = None
        self.deshacer = []
        self.cortes_revisados = set()
        self.cortes_confirmados = set()
        self.originales = []
        self.extras = []
        self.coincidencias = {}
        self.zips = []
        self.zip_casos_especiales_path = None
        self.set_progress({"etapa": STAGE_IDLE})
        self.upload_generation += 1

    def forget_exam(self) -> None:
        """«Quitar los archivos cargados»: what this session remembers of
        the exam across uploads goes too (reset_upload keeps it)."""
        self.enunciado_recordado = {}

    def cleanup(self) -> None:
        """Removes the per-run temp directory (uploaded files, any exported
        folders/zip -- all of it, including real student data) on shutdown,
        rather than relying solely on the OS to eventually clean /tmp."""
        if self.pdf is not None:
            self.pdf.close()
            self.pdf = None
        shutil.rmtree(self.work_dir, ignore_errors=True)
