"""The upload screen: checking one dropped file, the upload, starting and
stopping the analysis and its progress, «Quitar los archivos cargados»."""

import hashlib
import shutil
import tempfile
import threading
from pathlib import Path

from ...core.boundary_detector import candidate_boundary_pages
from ...core.groups import read_course
from ...core.moodle_map import read_moodle_map
from ...core.pdf_source import PdfSource, join_pdfs
from ...core.problems import DIGITS, ProblemListError, free_box, label_found, problem_set
from ...core.roster import students_from_tables
from ..conservar import contar, recoger
from ..pipeline import detector_lectura_nombres, ejecutar_deteccion
from ..state import STAGE_NAMES, STAGE_OCR, STAGE_PAGES, STAGE_PROBLEMS, AppState
from .comun import Archivo, Rechazo, borrar_salida, con_pdf, guardar_archivo

EXTENSIONES_HOJA_CALCULO = {".ods", ".xlsx", ".xls", ".csv"}
TIPOS = ("pdf", "moodle", "grupos", "originales", "extras")  # the upload screen's boxes


def _extension_valida(filename: str, permitidas: set[str]) -> bool:
    return Path(filename).suffix.lower() in permitidas


def _nombre(archivo: Archivo) -> str:
    assert archivo.filename
    return archivo.filename


def _firma(rutas: list[Path], nombres: list[str] | None = None) -> str:
    """These files by content, in order (and by name, when it counts: the
    originals')."""
    resumen = hashlib.sha256()
    for i, ruta in enumerate(rutas):
        with ruta.open("rb") as f:
            resumen.update(hashlib.file_digest(f, "sha256").digest())
        resumen.update((nombres[i] if nombres else "").encode() + b"\0")
    return resumen.hexdigest()


def decisiones(state: AppState) -> dict[str, int]:
    """What the current review has decided, by step (conservar.contar)."""
    return contar(state)


def subir(
    state: AppState,
    pdfs: list[Archivo],
    moodle: Archivo | None = None,
    grupos: Archivo | None = None,
    palabras_modelo: list[str] | None = None,
    quitar_enunciado: bool = False,
    quitar_hojas: bool = False,
    originales: list[Archivo] | None = None,
    extras: list[Archivo] | None = None,
    problemas: dict | None = None,
    enunciado_aparte: bool = False,
    conservar: bool = False,
) -> dict:
    """The files of a new run: the scanned exams (one PDF, or several
    sub-stacks of one stack, joined in this order), Moodle's two tables,
    both optional (what each combination makes: AppState.salida) -- the
    assignment's (participant ids, for bulk upload) and the course's
    (names and class groups, core/groups.py) --, the words that tell the
    exam's models apart (model_words.py), the cleaning options, the exam's
    originals (the reference cover, each exam's model, cleaning the
    statement) and other printed sheets handed in with it (formulas...,
    matched for cleaning only), and splitting by problem (`problemas`: the
    editor's problems, {"nombres": [...], "archivos": [...]} as
    core.problems.problem_set takes them; {} for Aurora to find the
    numbers; None: not asked for) or the statement apart (`enunciado_aparte`: its printed
    pages in one PDF, the rest in another). Replaces the previous run, if
    any; `conservar`: of the same scans, its review is kept where it still
    holds (web/conservar.py)."""
    if enunciado_aparte:
        problemas = None
    palabras_modelo = [p.strip() for p in palabras_modelo or [] if p.strip()]
    originales = originales or []
    extras = extras or []

    lista_problemas, conjunto = None, None
    if problemas is not None:
        if problemas.get("nombres"):
            try:
                conjunto = problem_set(problemas.get("nombres"), problemas.get("archivos"))
            except ProblemListError as exc:
                raise Rechazo(str(exc), campo="problemas") from exc
            lista_problemas = conjunto.items
        else:
            lista_problemas = []

    if not pdfs:
        raise Rechazo("Falta el PDF con los exámenes escaneados.")
    if any(not _extension_valida(_nombre(f), {".pdf"}) for f in pdfs):
        raise Rechazo("Los exámenes escaneados deben ser PDF.", campo="pdf")
    if len({f.filename for f in pdfs}) < len(pdfs):
        raise Rechazo("Hay dos PDF escaneados con el mismo nombre: renombra uno.", campo="pdf")
    if moodle is not None and not _extension_valida(_nombre(moodle), EXTENSIONES_HOJA_CALCULO):
        raise Rechazo("Formato no soportado: usa .ods, .xlsx, .xls o .csv.", campo="moodle")
    if grupos is not None and not _extension_valida(_nombre(grupos), EXTENSIONES_HOJA_CALCULO):
        raise Rechazo("Formato no soportado: usa .ods, .xlsx, .xls o .csv.", campo="grupos")
    if any(not _extension_valida(_nombre(f), {".pdf"}) for f in originales):
        raise Rechazo("Los originales del examen deben ser PDF.", campo="originales")
    if any(not _extension_valida(_nombre(f), {".pdf"}) for f in extras):
        raise Rechazo("Las otras hojas impresas deben ser PDF.", campo="extras")
    nombres = [f.filename for f in (*originales, *extras)]
    if len(set(nombres)) < len(nombres):
        # Each is named after its file: two alike can't be told apart.
        campo = "originales" if len({f.filename for f in originales}) < len(originales) else "extras"
        raise Rechazo("Hay dos archivos con el mismo nombre: renombra uno.", campo=campo)

    # A detection still running (its analysis cancelled, or never
    # waited for): stopped and waited for before its files go.
    state.stop_detection()
    with state.lock:
        state.revision_anterior = recoger(state) if conservar else None
        state.reset_upload()

        carpeta_escaneos = state.work_dir / "escaneos"
        shutil.rmtree(carpeta_escaneos, ignore_errors=True)  # a previous upload's
        carpeta_escaneos.mkdir()
        rutas_escaneos = [guardar_archivo(f, carpeta_escaneos) for f in pdfs]
        state.firma_escaneos = _firma(rutas_escaneos)
        memoria = state.recordar_escaneos(state.firma_escaneos)
        anterior = state.revision_anterior
        moodle_map: dict[str, str] = {}
        moodle_names: dict[str, str] = {}
        if moodle is not None:
            moodle_path = guardar_archivo(moodle, state.work_dir)
            try:
                moodle_map, moodle_names = read_moodle_map(moodle_path)
            except Exception as exc:  # noqa: BLE001
                raise Rechazo(f"No se pudo leer la tabla de la tarea: {exc}", campo="moodle") from exc
            if not moodle_names:
                raise Rechazo("La tabla de la tarea no contiene estudiantes válidos.", campo="moodle")

        if grupos is not None:
            ruta_grupos = guardar_archivo(grupos, state.work_dir)
            try:
                curso = read_course(ruta_grupos)
            except Exception as exc:  # noqa: BLE001
                raise Rechazo(f"No se pudo leer la tabla de grupos: {exc}", campo="grupos") from exc
            if moodle_map and not (set(curso.names) | set(curso.groups)) & set(moodle_map):
                raise Rechazo("Ningún estudiante de la tabla de grupos está en la de la tarea.", campo="grupos")
            if not moodle_map and not curso.names:
                raise Rechazo("La tabla de grupos no trae los nombres de los estudiantes.", campo="grupos")
            state.curso = curso

        # One record per student, and the candidates: the assignment's
        # students, else the course's; the names written on the exams
        # decide. Neither table: no one -- the exams are only split.
        state.roster = students_from_tables(moodle_map, moodle_names, state.curso)

        for f, ruta in zip(pdfs, rutas_escaneos, strict=True):
            try:
                with PdfSource(ruta):
                    pass
            except Exception as exc:  # noqa: BLE001
                raise Rechazo(f"No se pudo abrir {f.filename}: {exc}", campo="pdf") from exc
        if len(rutas_escaneos) == 1:
            pdf_path, inicios = rutas_escaneos[0], [0]
        else:
            pdf_path = state.work_dir / "escaneos_unidos.pdf"
            try:
                inicios = join_pdfs(rutas_escaneos, pdf_path)
            except Exception as exc:  # noqa: BLE001
                raise Rechazo(f"No se pudieron unir los PDF escaneados: {exc}", campo="pdf") from exc
        try:
            state.pdf = PdfSource(pdf_path, memory=memoria)
        except Exception as exc:  # noqa: BLE001
            raise Rechazo(f"No se pudo abrir el PDF: {exc}", campo="pdf") from exc
        state.escaneos = [(_nombre(f), inicio) for f, inicio in zip(pdfs, inicios, strict=True)]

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
                    raise Rechazo(f"No se pudo abrir {f.filename}: {exc}", campo=campo) from exc
                destino.append((_nombre(f), ruta))

        state.firma_impresos = _firma([ruta for _, ruta in state.impresos], [n for n, _ in state.impresos])
        state.problemas_pedidos = problemas
        if anterior is not None and problemas is not None and problemas == anterior.problemas_pedidos:
            # asked for as before: the list stays as the problems screen left it
            lista_problemas, conjunto = anterior.problemas, anterior.conjunto_problemas

        state.palabras_modelo = palabras_modelo
        state.quitar_enunciado = quitar_enunciado
        state.quitar_hojas = quitar_hojas
        state.problemas = lista_problemas
        state.conjunto_problemas = conjunto
        state.enunciado_aparte = enunciado_aparte

        return {
            "paginas_totales": state.pdf.page_count,
            "num_estudiantes": len(state.roster),
            "salida": state.salida,
            "quitar_paginas": state.quitar_paginas,
            "generacion": state.upload_generation,
            # how each exam is split: the problems step comes with either
            "separacion": "enunciado" if state.enunciado_aparte else "problemas" if state.problemas is not None
            else "ninguna",
            # The detection job's stages, in order, for the processing
            # screen's rows (one bar each).
            "etapas": [STAGE_OCR] + ([STAGE_NAMES] if state.roster else [])
            + ([STAGE_PROBLEMS] if state.problemas is not None else [])
            + ([STAGE_PAGES] if state.quitar_paginas or state.impresos else []),
        }


def inspeccionar(state: AppState, tipo: str | None, archivo: Archivo | None) -> dict:
    """Reads ONE dropped file right away and returns a one-line summary
    ("28 páginas", "6 estudiantes") for its box -- so a wrong file or a
    list that can't be read shows up immediately, not after a 1-2 minute
    OCR run. Uses the very same readers as subir() and stores nothing:
    the file goes to a throwaway temp file inside the per-run work dir,
    deleted before returning. The real upload still happens on
    "Analizar los exámenes"."""
    if tipo not in TIPOS or archivo is None or not archivo.filename:
        raise Rechazo("Petición no válida.")
    es_pdf = tipo in ("pdf", "originales", "extras")
    permitidas = {".pdf"} if es_pdf else EXTENSIONES_HOJA_CALCULO
    if not _extension_valida(archivo.filename, permitidas):
        if es_pdf:
            raise Rechazo("El archivo debe ser un PDF.", campo=tipo)
        raise Rechazo("Formato no soportado: usa .ods, .xlsx, .xls o .csv.", campo=tipo)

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
            except Exception as exc:  # noqa: BLE001 - surfaced to the user on that box
                raise Rechazo(f"No se pudo abrir el PDF: {exc}", campo=tipo) from exc
            return {"resumen": f"{n} página{'' if n == 1 else 's'}", "paginas": n}
        if tipo == "grupos":
            try:
                curso = read_course(ruta)
            except Exception as exc:  # noqa: BLE001
                raise Rechazo(f"No se pudo leer la tabla de grupos: {exc}", campo="grupos") from exc
            n = len(set(curso.names) | set(curso.groups))
            if n == 0:
                raise Rechazo("La tabla de grupos no contiene estudiantes.", campo="grupos")
            k = len(set(curso.groups.values()))
            texto_grupos = f" · {k} grupo{'' if k == 1 else 's'}" if k else " · sin grupos"
            return {"resumen": f"{n} estudiante{'' if n == 1 else 's'}{texto_grupos}", "grupos": k}
        try:
            mapa, _ = read_moodle_map(ruta)
        except Exception as exc:  # noqa: BLE001
            raise Rechazo(f"No se pudo leer la tabla de la tarea: {exc}", campo="moodle") from exc
        n = len(mapa)
        return {"resumen": f"{n} estudiante{'' if n == 1 else 's'}"}
    finally:
        ruta.unlink(missing_ok=True)


PAGINAS_VISTAZO = 8
"""Answer-sheet pages looked at for a «Problema» box before the analysis."""


VISTAZOS_GUARDADOS = 8
"""Quick looks' results kept (the browser asks for its own, by number)."""


def casilla_problema(state: AppState, archivo: Archivo | None) -> dict:
    """Whether the answer sheets of this scanned PDF print a box for the
    problem: the header of a few odd pages spread over it (not the first:
    a cover) read with OCR, a few seconds -- asked when «Enunciado y cada
    problema aparte» is chosen, so the screen can say there'll be more to
    look at without one, and the numbers read in them (the editor's «Usar
    estos»: 1 to the largest). It runs in the background (the server
    answers one request at a time: a table dropped meanwhile would wait):
    this returns its number at once, vistazo() its result. The file isn't
    kept."""
    if archivo is None or not _extension_valida(archivo.filename or "", {".pdf"}):
        raise Rechazo("El archivo debe ser un PDF.", campo="pdf")
    carpeta = Path(tempfile.mkdtemp(prefix="aurora_vistazo_", dir=state.work_dir))
    ruta = guardar_archivo(archivo, carpeta)
    with state.lock:
        state.numero_vistazo += 1
        numero = state.numero_vistazo
        state.vistazos[numero] = None
        for viejo in sorted(state.vistazos)[:-VISTAZOS_GUARDADOS]:
            del state.vistazos[viejo]
        anterior = state.vistazo_hilo

    def mirar() -> None:
        if anterior is not None:
            anterior.join()  # one look at a time: one OCR engine
        try:
            resultado = _mirar_casilla(state, ruta)
        except Exception as exc:  # noqa: BLE001
            resultado = {"error": f"No se pudo abrir el PDF: {exc}"}
        finally:
            shutil.rmtree(carpeta, ignore_errors=True)
        with state.lock:
            if numero in state.vistazos:
                state.vistazos[numero] = resultado

    hilo = threading.Thread(target=mirar, daemon=True)
    with state.lock:
        state.vistazo_hilo = hilo
    hilo.start()
    return {"vistazo": numero}


def _mirar_casilla(state: AppState, ruta: Path) -> dict:
    with PdfSource(ruta) as pdf:
        impares = candidate_boundary_pages(pdf.page_count)[1:]
        paso = max(1, len(impares) // PAGINAS_VISTAZO)
        paginas = impares[::paso][:PAGINAS_VISTAZO]
        detector = detector_lectura_nombres(state.get_ocr_engine())
        lineas = {p: detector.read_lines(pdf, p) for p in paginas}
    # the numbers read in those boxes: the editor's «Usar estos» (1 to the largest)
    leidos = [int(d) for d in (free_box(ls, DIGITS) for ls in lineas.values()) if d]
    return {"casilla": label_found(lineas), "paginas": len(paginas), "hasta": max(leidos, default=None)}


def vistazo(state: AppState, numero: object) -> dict:
    """A quick look's result: {"listo": False} while it runs."""
    if not isinstance(numero, int):
        raise Rechazo("Falta el número del vistazo.")
    with state.lock:
        if numero not in state.vistazos:
            raise Rechazo("Ese vistazo ya no está.", 404)
        resultado = state.vistazos[numero]
    if resultado is None:
        return {"listo": False}
    if "error" in resultado:
        raise Rechazo(resultado["error"], campo="pdf")
    return {"listo": True, **resultado}


def esperar_vistazo(state: AppState, timeout: float = 60.0) -> None:
    """A running quick look finished first (the analysis shares its OCR engine)."""
    hilo = state.vistazo_hilo
    if hilo is not None and hilo.is_alive() and hilo is not threading.current_thread():
        hilo.join(timeout)


def detectar(state: AppState) -> None:
    """«Analizar los exámenes»: the analysis starts in the background
    (web/pipeline.py); progreso() follows it."""
    esperar_vistazo(state)
    with state.lock:
        if state.pdf is None:
            raise Rechazo("Primero carga los archivos.")
        if state.detection_thread is not None and state.detection_thread.is_alive():
            raise Rechazo("Ya hay una detección en curso.", 409)

        generation = state.upload_generation
        state.set_progress({"etapa": STAGE_OCR, "actual": 0, "total": 0})

        thread = threading.Thread(target=ejecutar_deteccion, args=(state, generation), daemon=True)
        state.detection_thread = thread
        thread.start()


def detener(state: AppState) -> None:
    """«Cancelar» on the processing screen: the analysis stops (within a
    page) and this returns once it has, so the next one starts clean."""
    state.stop_detection()


def progreso(state: AppState) -> dict:
    return state.get_progress()


def paginas_candidatas(state: AppState) -> list[int]:
    return candidate_boundary_pages(con_pdf(state).page_count)


def quitar_archivos(state: AppState) -> None:
    """«Quitar los archivos cargados»: any analysis stopped, every
    uploaded file, the review and its output gone, and this session's
    memory of the exam (the «Enunciado» choices) with them."""
    state.stop_detection()
    with state.lock:
        borrar_salida(state)
        state.reset_upload()
        state.forget_exam()
        shutil.rmtree(state.work_dir / "escaneos", ignore_errors=True)
        shutil.rmtree(state.work_dir / "originales", ignore_errors=True)
