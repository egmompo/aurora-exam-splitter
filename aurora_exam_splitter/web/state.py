"""In-memory application state for the single local user/session.

This is a local desktop tool (binds to 127.0.0.1, one user per run), so a
single shared state object guarded by a lock is enough -- no database, no
per-session storage. One upload's state is declared once, as the fields
of UploadState (reset whole on each upload); what the review screens can
change is its ReviewState part, which undo copies whole; AppState adds
what outlives an upload.
"""

import copy
import shutil
import tempfile
import threading
import time
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..core.blank_pages import BlankPages
from ..core.boundary_detector import build_ocr_engine
from ..core.groups import Course
from ..core.originals import PageMatch
from ..core.pdf_source import PdfSource
from ..core.roster import Student
from ..core.split_plan import SplitPlan
from .informe import Informe
from .registro import Registro

if TYPE_CHECKING:
    from .conservar import RevisionAnterior

WORK_DIR_PREFIX = "aurora_exam_splitter_"
ORPHAN_SWEEP_AGE_SECONDS = 2 * 60 * 60  # see limpiar_directorios_huerfanos()

# Progress stages surfaced to the UI while a detection job runs.
STAGE_IDLE = "inactivo"
STAGE_OCR = "ocr"
STAGE_NAMES = "nombres"  # scoring each handwriting line against every name
STAGE_PAGES = "paginas"  # leaving out blank pages: measuring every page (core/blank_pages.py)
STAGE_PROBLEMS = "problemas"  # splitting by problem: each answer sheet's «Problema» box (core/problems.py)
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


@dataclass(eq=False)
class ReviewState:
    """What the review screens can change -- undo (POST /api/deshacer) copies
    and restores these fields, every one of them (`review_snapshot`): a new
    field here is undoable with nothing else to add."""

    plan: SplitPlan | None = None
    # page -> its header's similarity to the reference covers'
    # (core/cover_look.py): the splits screen's second opinion; split edits
    # recompute it against the median of the current splits.
    aspecto_portada: dict[int, float] = field(default_factory=dict)
    # Every choice made on the review screens (web/registro.py), with what
    # Aurora had proposed: the splits clicked and confirmed, the models, the
    # problems -- kept across split edits, used only for current splits --,
    # and a trace of what's applied in `plan` (students) and
    # `paginas_blanco` (cleaning).
    decisiones: Registro = field(default_factory=Registro)
    # The review of blank pages for the current splits; rebuilt (and its
    # choices dropped) when the splits change.
    paginas_blanco: BlankPages | None = None

    def review_snapshot(self) -> dict:
        """Every review field, copied: the plan and the blank-pages review
        by their own snapshots, the rest shallow-copied."""
        copia: dict = {}
        for f in fields(ReviewState):
            valor = getattr(self, f.name)
            if isinstance(valor, SplitPlan):
                copia[f.name] = valor.snapshot()
            elif isinstance(valor, BlankPages):
                copia[f.name] = (valor, valor.choices_snapshot())
            else:
                copia[f.name] = copy.copy(valor)
        return copia

    def restore_review(self, copia: dict) -> None:
        """Puts back a review_snapshot. The plan is restored in place; a
        blank-pages review taken before there was one stays as it is (it
        follows the splits: re-scored when they differ)."""
        for f in fields(ReviewState):
            valor = copia[f.name]
            if f.name == "plan":
                if valor is not None and self.plan is not None:
                    self.plan.restore(valor)
            elif f.name == "paginas_blanco":
                if valor is not None:
                    revision, elecciones = valor
                    revision.restore_choices(elecciones)
                    self.paginas_blanco = revision
            else:
                setattr(self, f.name, copy.copy(valor))


@dataclass(eq=False)
class UploadState(ReviewState):
    """Everything about one upload: declared once here, with its default --
    reset_upload() puts every field back (a new field is reset with nothing
    else to add). What outlives an upload lives on AppState itself."""

    pdf: PdfSource | None = None
    # Which files these are, by content: the scans, in order, and the printed
    # originals (what a new analysis can keep of this one: web/conservar.py).
    firma_escaneos: str = ""
    firma_impresos: str = ""
    # The scanned exam PDFs as uploaded, joined into pdf in this order:
    # (file name, its first page in the joined PDF).
    escaneos: list[tuple[str, int]] = field(default_factory=list)
    # The students (core/roster.py): one record each -- name, Moodle
    # number (the assignment's table), class group (the course table) --
    # and the candidates for each exam: the assignment's table's students,
    # else the course table's, else none (the exams are only split: see
    # `salida`).
    roster: list[Student] = field(default_factory=list)
    # The course table as read ("Tabla de grupos", optional; core/groups.py):
    # its every student's group -- the name reader reads the written group
    # against all of the course's, not only the candidates'.
    curso: Course | None = None
    # The words that tell the exam's models apart (upload screen,
    # core/model_words.py), and every candidate page's OCR lines from
    # detection, where they're read -- again on every split edit.
    palabras_modelo: list[str] = field(default_factory=list)
    lineas_paginas: dict[int, list] = field(default_factory=dict)
    # The covers' model words read for one set of splits and words
    # (web.modelos.lecturas_palabras): every plan response needs them, and
    # reading them again took most of a click with 349 exams.
    cache_palabras: tuple[tuple, dict] | None = None
    # Undo (POST /api/deshacer): before each change on a review screen, a
    # copy of the review fields (review_snapshot), numbered; the browser's
    # undo history keeps those numbers (AppState.numero_deshacer).
    deshacer: list[tuple[int, dict]] = field(default_factory=list)
    # Leaving blank pages out (upload screen's options, core/blank_pages.py):
    # the statement beyond the cover, and unused answer-sheet faces.
    quitar_enunciado: bool = False
    quitar_hojas: bool = False
    # page -> its darkness array (blank_pages.DPI) as PNG bytes: measured
    # once during detection, re-scored whenever the splits change.
    oscuridades: dict[int, bytes] = field(default_factory=dict)
    thumbnails: dict[int, bytes] = field(default_factory=dict)  # pre-rendered during the "processing" step
    # Pages turned because the splits say so (cover backs, answer-sheet
    # fronts upside down: web.pipeline.orientar_para_cortes), and the splits
    # they were found for: a split edit or an undo turns them again.
    giradas_por_cortes: set[int] = field(default_factory=set)
    orientada_para: list[int] | None = None
    # page -> (x0, x1) horizontal ink extent of its header crop, measured in
    # the same pass; the assign screen trims the blank side margins to the
    # union of these over the current exam start pages.
    extensiones_tinta: dict[int, tuple[float, float]] = field(default_factory=dict)
    # Each candidate page's look and the reference look(s) detection
    # started from: split edits recompute aspecto_portada against the
    # median of the current splits (cover_look.consensus).
    huellas_portada: dict[int, Any] = field(default_factory=dict)
    anclas_portada: list = field(default_factory=list)
    # ...and each one turned: a statement page scanned upside down (the
    # statement's pages without the originals, core/problems.py).
    huellas_giradas: dict[int, Any] = field(default_factory=dict)
    # Splitting by problem (upload option): the list as given -- None: not
    # asked for; []: Aurora finds the numbers --, and each candidate page's
    # «Problema» box read from its own crop (its symbols' probabilities), once:
    # whatever the list, the rest of a page's reading is its OCR lines.
    problemas: list[str] | None = None
    # ...and as the editor gave them (core.problems.ProblemSet: each
    # problem's names, the files they go to); None: one file each, one name.
    conjunto_problemas: Any = None
    # ...and as the upload screen sent them: the review may change them.
    problemas_pedidos: dict | None = None
    # «Enunciado aparte» (the upload's middle level): the printed pages in
    # one PDF, everything else in another -- no list, no box read.
    enunciado_aparte: bool = False
    cajas_problema: dict[int, Any] = field(default_factory=dict)  # page -> its box's symbols (None: no ink)
    # Every page's problem readings for one list (web/aplicacion/problemas.py):
    # every response of the problems screen needs them.
    cache_problemas: tuple[tuple, dict] | None = None
    # The exam's original PDFs (optional): (file name, saved path), and each
    # scanned page's match among their pages (core/originals.py) -- each
    # exam's model, one ZIP per model.
    originales: list[tuple[str, Path]] = field(default_factory=list)
    # Other printed sheets handed in with the exam (a formula sheet,
    # tables...): matched like the originals, never a model nor a cover.
    extras: list[tuple[str, Path]] = field(default_factory=list)
    coincidencias: dict[int, PageMatch] = field(default_factory=dict)
    # The main ZIPs: one, or one per class group and/or exam model --
    # ((group or None, model or None), path) -- ready for Moodle.
    zips: list[tuple[tuple[str | None, str | None], Path]] = field(default_factory=list)
    # Separate from the main ZIPs on purpose -- see web/exportacion.casos_especiales()'s
    # docstring for why unassigned/no-Moodle-id exams never go in the
    # same zip as the real, Moodle-ready submissions. None until (and
    # unless) a confirm actually produces at least one special case.
    zip_casos_especiales_path: Path | None = None
    # The last export's report (web/informe.py): what was made, exam by
    # exam; written as .xlsx when asked for, gone with the ZIPs.
    informe: Informe | None = None


class AppState(UploadState):
    """The one session: the current upload's state (UploadState) plus what
    outlives uploads -- the process (lock, work folder, OCR engine,
    progress, the detection thread) and what the session remembers of
    the exam (enunciado_recordado)."""

    def __init__(self):
        UploadState.__init__(self)
        self.lock = threading.Lock()
        self.last_activity = time.time()
        self.shutdown_requested = False

        self.work_dir = Path(tempfile.mkdtemp(prefix=WORK_DIR_PREFIX))

        # The statement pages' keep/remove choices made on the cleaning
        # screen (blank-page kind -> remove), kept across uploads -- the
        # next group of the same exam starts from them
        # (BlankPages.carry_kind_choices); forgotten by forget_exam().
        self.enunciado_recordado: dict[str, bool] = {}
        # What's been read of the scanned pages (PdfSource.recall), for the
        # scans with that signature: analysed again with another table,
        # original or option, or after «Cancelar», nothing is read twice.
        self.memoria_escaneos: tuple[str, dict] = ("", {})
        # The review before the analysis under way, when it's of the same
        # scans (web/conservar.py): what still holds is put back at the end.
        self.revision_anterior: RevisionAnterior | None = None
        # Undo numbers never repeat, across uploads too.
        self.numero_deshacer = 0

        self._ocr_engine = None  # lazily built, cached for the life of the process
        self._ocr_engine_lock = threading.Lock()

        self._progress_lock = threading.Lock()
        self.progress: dict = {"etapa": STAGE_IDLE}
        self.detection_thread: threading.Thread | None = None
        # The upload screen's quick look at a PDF for the problem box
        # (aplicacion/subir.casilla_problema): in its own thread so the
        # server (one request at a time) stays free; its results by number,
        # the latest few. The analysis waits for a running one (one OCR
        # engine, used by one thread at a time).
        self.vistazo_hilo: threading.Thread | None = None
        self.vistazos: dict[int, dict | None] = {}
        self.numero_vistazo = 0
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
        return "moodle" if any(s.id_moodle for s in self.roster) else "curso"

    @property
    def con_grupos(self) -> bool:
        """The course table gave class groups: a folder or ZIP per group."""
        return self.curso is not None and bool(self.curso.groups)

    def reset_upload(self) -> None:
        """A new upload: every UploadState field back to its default."""
        if self.pdf is not None:
            self.pdf.close()
        UploadState.__init__(self)
        self.set_progress({"etapa": STAGE_IDLE})
        self.upload_generation += 1

    def recordar_escaneos(self, firma: str) -> dict:
        """The memory of the scans with this signature; another's goes, and
        the review set aside with it."""
        if self.memoria_escaneos[0] != firma:
            self.memoria_escaneos = (firma, {})
        if self.revision_anterior is not None and self.revision_anterior.escaneos != firma:
            self.revision_anterior = None
        return self.memoria_escaneos[1]

    def forget_exam(self) -> None:
        """«Quitar los archivos cargados»: what this session remembers of
        the exam across uploads goes too (reset_upload keeps it)."""
        self.memoria_escaneos = ("", {})
        self.revision_anterior = None
        self.enunciado_recordado = {}

    def cleanup(self) -> None:
        """Removes the per-run temp directory (uploaded files, any exported
        folders/zip -- all of it, including real student data) on shutdown,
        rather than relying solely on the OS to eventually clean /tmp."""
        if self.pdf is not None:
            self.pdf.close()
            self.pdf = None
        shutil.rmtree(self.work_dir, ignore_errors=True)
