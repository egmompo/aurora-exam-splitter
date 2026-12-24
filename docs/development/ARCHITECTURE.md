# Architecture map

What each part of Aurora Exam Splitter does, what it takes and gives,
what it depends on, and how a run flows through it. Read this to find
**where** something happens and **what a change touches**;
`docs/development/MATHEMATICAL_MODEL.md` has the formulas, `docs/development/WORKFLOW.md` how a
run works as the user sees it, and `CONTRIBUTING.md` how to set up,
run, test and release it.

Parts marked *generated* are written by `tests/architecture_map.py`
from the code; `tests/test_architecture_doc.py` fails when they are out
of date, or when a module or route has no description here. After
adding or renaming one: `.venv/bin/python tests/architecture_map.py`,
then describe it below.

## 1. The run, as the user sees it

Up to seven screens (`#paso-*` in `static/index.html`), one after
another: upload, processing and splits always; the models step with two
exam models or more, the students with a Moodle table, the cleaning with
a cleaning option; confirm («Exportar» to the user) always. The side list
shows the ones a run has (`pasos.js`; numbered titles instead when there's
no room for it), the review mode may skip some (`main.js`), and the back
buttons return to the previous one this run has, without losing work.

```mermaid
flowchart TD
  subir["1. Cargar archivos<br/>scanned PDF(s)<br/>(+ Moodle's course and assignment tables, originals, other sheets, model words, cleaning options)"]
  procesando["2. Procesando<br/>one progress bar per stage"]
  revision["3. Revisión de cortes<br/>add / remove splits"]
  modelos["Revisar los modelos<br/>model per exam (two models or more)"]
  asignacion["Asignación<br/>student per exam"]
  blancas["Limpieza de los PDF<br/>statement roles · blank faces"]
  confirmar["Exportar<br/>generate + download ZIP"]
  subir --> procesando --> revision
  revision -->|two models or more| modelos
  revision -->|one model or none| asignacion
  modelos --> asignacion
  asignacion -.->|no Moodle table: no names, skipped| blancas
  asignacion -->|cleaning option on| blancas --> confirmar
  asignacion -->|no option, or review "mínima" / "nadie al volante"| confirmar
  confirmar -->|"Volver a la pantalla principal"| subir
```

The side list numbers the steps a run has (`pasos.js`), so steps 4 on vary.

### Where the app chooses a path

| Decision | Made from | Paths | Code |
|---|---|---|---|
| How exams are split | the covers' look | against page 1, or the scanned page most like each original's first page (a one-sheet original found inside every exam is left out: a formula sheet); a model word's pages that aren't covers yet add a reference look | `RapidOcrBoundaryDetector.detect`/`_anchors`/`_anchors_from_words`, `cover_look` |
| Each exam's model | originals (two models or more), else the model words, else "Modelo/Tipo/Versión/Variante + letter or number" on the covers; the models step's choices win; a model original is named after what its covers print, else its file; listed by name | a models step and «Modelo» among the levels to arrange the download by ("Sin modelo" too), or nothing with fewer than two | `web.modelos.lecturas_de_modelo`, `web.modelos.nombres_de_originales`, `model_words.orden_modelo`, `model_words.read_models`, `originals.exam_models` |
| Whether names are read | Moodle's tables given (`AppState.salida`) | the assignment's table's students, else the course table's, are the candidates; with neither, no names stage, no assign screen | `NameReader` or `split_plan.NoReading` |
| How students are assigned | the names written on the exams, and with the course table's groups the group written too | the likeliest assignment of every exam to a student; doubtful picks to confirm | `SplitPlan(proposer=NameReader)`, `name_reader.group_term` |
| Whether blank pages are offered | the two upload options | measure every page during detection, add the cleaning step; or skip both | `AppState.quitar_enunciado` / `quitar_hojas` |
| Front or back of an answer sheet | the printed header, if the sheets have one | by print; else by position | `blank_pages.page_kinds_by_print` |
| What the ZIP holds | Moodle's tables given (`AppState.salida`), and the user's arrangement on Exportar | none: every exam numbered (`0001.pdf`...); with a table: `<ID>-<initials>.pdf`, in the student's folder when «Estudiante» is used (Moodle's `<name>_<participant>_assignsubmission_file` with the assignment's table) | `web/exportacion.distribuir`, `exporter.write_exam_pdfs` |
| Which exams go in which ZIP | student matched (and, for Moodle, with an «ID en la tarea»: the assignment's participant number); the arrangement: the levels in use as folders from the top (group, model, student), and the «›» switched on -- one ZIP per combination of the levels on its left, each keeping the whole path | the main ZIPs (one by default); else the "casos especiales" ZIP | `web/exportacion.estructura` / `distribuir` / `casos_especiales` (the Exportar screen's preview from the same layout), `exporter.write_exam_pdfs`, `originals.exam_models` |
| Whether a page was scanned upside down | covers: the page's look, turned, against the reference cover; other printed pages (with originals or a cleaning option): their original matched turned, a printed cover back like the others' turned, an answer front's header at the bottom | turned (and read again, for covers) -- in the export too; pages with nothing printed stay as scanned; the cover backs' and answer fronts' turns follow the current splits: redone after a split edit or an undo, as the next screen opens (`pipeline.orientar`) | `RapidOcrBoundaryDetector.detect`, `blank_pages.upside_down_*`, `pipeline.orientar_para_cortes`, `PdfSource.turn_upside_down` |

## 2. Each step, end to end

One row per user action: the screen's JS module, the API call, the
domain code it runs, and the state it changes. `state` is the single
in-memory `AppState` (`web/state.py`).

| Screen | User action | JS | API | Domain code | State changed |
|---|---|---|---|---|---|
| upload | drop a file | `subir.js` | `POST /api/inspeccionar` | `PdfSource`, `read_moodle_map` or `read_course` (checks one file, stores nothing) | none |
| upload | drop scanned PDFs, reorder them | `subir.js` | `POST /api/inspeccionar` per file | `PdfSource` (checks only) | none (the order lives in the browser: by name, or as the arrows left it) |
| upload | «Enunciado y cada problema aparte» on the splitting scale, «Definir los problemas…» | `opciones.js` -> `editor-problemas.js` | none (sent with the upload, checked there by `problem_set`) | none | none (the problems live in the browser for the run) |
| upload | «Enunciado y cada problema aparte» with a scanned PDF | `opciones.js` | `POST /api/casilla-problema` (the first PDF, once: answers its number at once), then `GET /api/casilla-problema/<n>` every half second | in its own thread (the server stays free for the tables; the analysis waits for it: one OCR engine): `read_lines` on ~8 odd pages, `label_found`, the largest number in their boxes (the editor's «Usar estos»; a quick look, nothing kept) | `vistazos` (the latest few results) |
| upload | drop originals / other sheets | `subir.js` | `POST /api/inspeccionar` | `PdfSource` (checks only) | none (kept in the browser, also on "Volver a la pantalla principal") |
| upload | model words, cleaning options, review mode, «Más opciones» | `opciones.js` (settings kept through `configuracion.js`); a change calls back `subir.js` (`alCambiarOpciones`) | none (sent with «Analizar») | none | none (the browser only) |
| upload | "Analizar" (asks first when a review would be lost) | `subir.js` | `POST /api/subir` (stops a detection still running first, `stop_detection`) | `read_moodle_map`, `read_course` (each table optional), `students_from_tables` (one record per student), `join_pdfs` (several scans), `PdfSource` | `reset_upload()` (bumps `upload_generation`), `pdf`, `escaneos`, `roster` (the student records), `curso`, `palabras_modelo`, blank-page options, `originales` |
| upload | (right after) | `subir.js` | `GET /api/paginas-candidatas`, `POST /api/detectar` | starts `pipeline.ejecutar_deteccion` in a thread | `detection_thread`, `progress` |
| upload | «Seguir con la revisión» (back from the splits, the same files and options: `firmaEntrada`) | `main.js` | none | none (the plan is still there) | none |
| upload | «Quitar los archivos cargados» (always asks first; says so when a review would be lost too) | `subir.js`, `zona-nombre.js` (`olvidarZona`) | `POST /api/quitar-archivos` | `stop_detection`, the output deleted | `reset_upload()`, `forget_exam()` (the remembered statement choices), uploads deleted |
| upload | «Restablecer la configuración» | `configuracion.js`, `opciones.js` (`aplicarOpcionesGuardadas`), `blancas.js` (`aplicarOrdenGuardado`) | none | none | the browser only: the kept settings dropped |
| processing | (background job) | -- | -- | OCR: `RapidOcrBoundaryDetector.detect` through `detector_lectura_nombres` (the names' band too), thumbnails, ink extents; `NameReader.prepare` (with a Moodle table; else `NoReading`); then `SplitPlan(...)`; options on: `PdfSource.darkness` per page, with originals `Originals.match` on each, `score_pages`, `BlankPages` | at the end, if `upload_generation` is unchanged: `plan`, `thumbnails`, `extensiones_tinta`, `aspecto_portada`, `lineas_paginas`, `oscuridades`, `coincidencias`, `paginas_blanco`, `progress`; pages turned in `pdf` |
| processing | (polling, ~400 ms) | `procesando.js` | `GET /api/progreso`, then `GET /api/plan` | `serialize_plan` | none |
| upload | "Analizar" over a review, with the same scans and something else changed | `subir.js` | `GET /api/decisiones` | `conservar.contar`: how many decisions of each step, to ask only when the change could lose some; then the upload goes with `conservar` | none |
| processing | «Cancelar», then «Detener» | `main.js` | `POST /api/detener` | `stop_detection`: the job's progress callbacks raise `_Detenido` at its next page; answers once it stopped | `upload_generation`, `progress` |
| splits | click a page | `revision.js` | `POST /api/plan/anadir-split` / `/api/plan/eliminar-split` | `SplitPlan.add_split` / `remove_split` (students proposed again; the user's picks of exams whose pages don't change stay, those of the ones that do are lost: the JS asks first) | `plan`, `decisiones` |
| splits | «Confirmar» on an amber card (the button shared by every review screen, `botonConfirmar` in `estado.js`) | `revision.js` | `POST /api/plan/confirmar-corte` | none: the card is fine as it is (no amber of any kind) | `decisiones` (undoable) |
| splits | (cards appear) | `revision.js` | `GET /api/miniatura/<p>` | thumbnails cached during detection, else `PdfSource.thumbnail` | none |
| splits | magnifier | `revision.js` | `GET /api/pagina/<p>` | `PdfSource.thumbnail(dpi=110)` | none |
| models | Continuar on the splits | `main.js` -> `modelos.js` | `GET /api/modelos` | `lecturas_de_modelo` (originals, `read_models` on `lineas_paginas`, choices) | none |
| models | a model's button (pressing the marked one again confirms it) | `modelos.js` | `POST /api/modelos/elegir` | the same, with the choice | `decisiones` |
| problems (splitting by problem) | the analysis reads each candidate page's «Problema» box once | `procesando.js` | `POST /api/detectar` | `pipeline._leer_problemas` -> `ProblemReader.read_crops` | `cajas_problema`, `huellas_giradas` |
| problems | Continuar on the cleaning (or the screen before it) | `main.js` -> `problemas.js` | `GET /api/problemas` | `aplicacion/problemas.abrir` (the cleaning's review built first: its removed pages are left out; an answer sheet's back whose front is removed stands in for it) -> `decidir`: the statement's fronts (`coincidencias`, else `pipeline.enunciado_por_aspecto`: by look within each model, the cleaning's too), each answer sheet's readings (`read_front`, cached per list), `posteriors`, `doubt`, `two_problems`, the choices | none (`cache_problemas`) |
| problems | a sheet's «Asignar a…» box, a pill dragged onto it or its ×, a back's or a statement sheet's own (none: back to its front, or the panel's) / «Confirmar» | `problemas.js` | `POST /api/problemas/elegir` / `POST /api/problemas/confirmar` | the same | `decisiones` (any page: a front, a back, a statement sheet; undoable) |
| problems | where a statement page kind goes («Enunciado» or a list item: a test) | `problemas.js` | `POST /api/problemas/enunciado` | the same | `decisiones` (undoable) |
| problems | «Separar esta página» / «Juntar con su hoja» on a back or statement sheet (magnifier, its card) | `problemas.js` | `POST /api/problemas/separar` | the same | `decisiones` (undoable) |
| problems | the problems changed («Cambiar»: the editor) | `problemas.js` -> `editor-problemas.js` | `POST /api/problemas/lista` | `problem_set`; proposed again from the same readings | `problemas`, `conjunto_problemas` |
| students | draw the name zone | `zona-nombre.js` | `GET /api/encabezado/<p>`, `GET /api/zonas-vacias` | `PdfSource.region_image`, `NameZone`, `PdfSource.ink_fraction` | none (the zone lives in the browser) |
| students | pick a student in "Asignar a…" / "Confirmar" | `asignacion.js` | `POST /api/plan/reasignar` | `SplitPlan.set_assignment` (steals; refills the robbed exam with its best free reading) | `plan` |
| splits, models, students, cleaning | undo (round button, notice, ⌘Z / Ctrl+Z) | `deshacer.js` -> the screen's redraw | `POST /api/deshacer` | `ReviewState.restore_review` (the copy each change kept, `instantanea`: every review field; the plan by `SplitPlan.restore`, the cleaning by `BlankPages.restore_choices`) | `plan`, `aspecto_portada`, `decisiones`, `paginas_blanco`, `deshacer` |
| students | search a student | `buscar-alumno.js` | none | none (the plan already loaded) | none |
| cleaning | open ("Limpieza de los PDF") | `blancas.js` | `GET /api/paginas-blanco` | re-scores (`paginas_en_blanco`) if the splits changed since detection, keeping the choices that still hold (`BlankPages.keep_choices`) | `paginas_blanco` |
| cleaning | (cards, magnifier) | `blancas.js` | `GET /api/pagina-contraste/<p>` | `PdfSource.contrast_image` | none |
| cleaning | click a card or its switch / toolbar | `blancas.js` | `POST /api/paginas-blanco/pagina`, `/api/paginas-blanco/paginas` ("Quitar todas" / "Mantener todas"), `/api/paginas-blanco/tipo`, `/api/paginas-blanco/ninguna`, `/api/paginas-blanco/propuesta` | `BlankPages.set_page`, `set_pages` (decides them all), `set_kind`, `remove_none`, `restore` | `paginas_blanco`; statement choices also in `enunciado_recordado` (the next upload's `BlankPages.carry_kind_choices`) |
| confirm | open, then arrange the download: drag a chip (or move it with the arrows), drop it in «Sin usar», switch a «›», «Como al principio» | `descarga.js` | `POST /api/vista-descarga` (`estructura`: the levels used in order, the unused ones, how many make a ZIP each) | `web/exportacion`: `niveles`, `estructura` (made valid for this run), `distribuir` (each exam's ZIP and path), `vista_previa` (the tree, sizes, Moodle or not) | none (the arrangement lives in the browser for the run, kept for the next group) |
| confirm | "Generar y descargar ZIP" | `confirmar.js` | `POST /api/confirmar` (`estructura`), then `GET /api/descargar-zip?n=` per main ZIP (and `/api/descargar-zip-casos-especiales`) | `web/exportacion.distribuir` and `casos_especiales` (the same layout as the preview), `write_exam_pdfs`, `zip_output`, `PdfSource.extract_range` (skipping removed pages); the report of what was made (`web/informe.informe`) | `zips`, `zip_casos_especiales_path`, `informe`; files in `work_dir` |
| confirm | «Descargar el informe de lo exportado (.xlsx)» (shown after generating) | `confirmar.js` | `GET /api/descargar-informe` | `web/informe.escribir_xlsx` (written when asked) | none |
| confirm | back after generating | `confirmar.js` | `POST /api/confirmar/limpiar` | deletes the output folders and ZIPs | both ZIP paths cleared |
| confirm | «Volver a la pantalla principal» (asks first if a ZIP wasn't downloaded) | `confirmar.js` | `POST /api/confirmar/limpiar` | deletes the output | none else: the next upload resets the run; the course table, originals, model words and statement choices stay for the next group |
| any | (page load, for "Acerca de") | `main.js` | `GET /api/version` | `version.app_version` | none |
| any | (page load, before any setting is read) | `configuracion.js` | `GET /api/configuracion` | `static/configuracion-de-fabrica.json`, this launch's id | none (the browser drops another launch's settings) |
| any but processing | "Ayuda", hovering an item's name, "Señálamelo", a warning's ⓘ, "Cómo funciona esta pantalla" | `ayuda.js`, `explicaciones.js` (texts: `textos-ayuda.js`) | none | none | the browser only: which folds were seen (`localStorage`) |
| upload, confirm | "¿Cómo la descargo?", "¿Cómo subir los ZIP a Moodle?": a Moodle guide in the help panel; a click on a screenshot enlarges it | `ayuda.js` (`abrirGuia`), `visor.js` (`abrirImagen`); texts in `textos-ayuda.js` (`GUIAS`), screenshots in `static/ayuda/` | none (static files) | none | none |
| any | tab open | `confirmar.js` | `POST /api/heartbeat` | resets the idle watchdog | `last_activity` |
| any | "Salir" | `confirmar.js` | `POST /api/salir` | `launcher`: `cleanup()`, then `os._exit` | everything gone |

## 3. Modules

### `core/` -- domain logic, no Flask

Inputs and outputs are the main entry points; each module's docstrings
have the details.

| Module | What it does | Takes | Gives |
|---|---|---|---|
| `spreadsheet.py` | reads a table by extension | path (.ods/.xls/.xlsx/.csv) | `DataFrame` |
| `ids.py` | cleans student and Moodle ids, file names | raw cell values | clean strings |
| `roster.py` | the students: one record each (ID, name, Moodle number, group; blank where no table says), joined across Moodle's tables by ID; the candidates | the tables as read | `list[Student]` |
| `moodle_map.py` | Moodle's assignment table: student id -> Moodle participant id and name; columns by header (Spanish or English), else by position | file path | two dicts |
| `groups.py` | Moodle's course table (participants export): each student's name and class group (the largest of theirs), columns found by header | file path | `Course(names, groups)` |
| `pdf_source.py` | every access to the scanned PDF: renders, ink, darkness, page ranges; pages turned or a sheet's two sides swapped in memory (upside-down pages, face-down statements); `join_pdfs` joins several scans into one | PDF path(s) | PNG bytes, arrays, PDF bytes; each joined file's first page |
| `name_zone.py` | the user-drawn name rectangle, as page fractions | the zone's text form | rectangles, blank-ink threshold |
| `cover_look.py` | covers by look: whole-page ink grid vs. the reference covers (cosine: page 1's or the originals' lookalikes, then the covers' median) | page pixels | similarity per page, covers, `kind()` |
| `model_words.py` | each exam's model from the words printed on its cover (label + next word, names, «Otro», built-in "Modelo X"); pages with a word | OCR lines per page, covers, words | `ModelReading` per cover, or `{}` with fewer than two models |
| `boundary_detector.py` | where each exam starts: `cover_look` (with a reference look per original, and per model word whose pages look different); turns upside-down covers and swaps face-down statement sheets; keeps every page's OCR lines; builds the OCR engine (spinning off) | `PdfSource`, model words, originals (reference cover) | split pages, `page_lines`, `cover_scores`, `method`, `upside_down`, `face_down` |
| `ctc_scorer.py` | scores name parts against a handwriting line with the recogniser's own probabilities; a crop's per-character probabilities for `problems.py` | line crops, name parts | scores, probabilities |
| `problems.py` | splitting by problem: the problems as the editor gives them (`problem_set`: each problem's names, the files they go to), each answer sheet's readings (the «Problema:» box from its own crop and as OCR read it, the answer's first line), the block model per exam (forward-backward: a sheet continues its problem or starts one not seen yet), why a sheet needs a look (`doubt`), two problems on one sheet, the statement's pages by look | OCR lines per page, a `CtcLineScorer`, the problems; whole-page looks | `FrontReading` per sheet, probabilities per problem |
| `name_reader.py` | reads handwritten names: proposal (Hungarian), probabilities (Sinkhorn), doubtful picks, suggestions; with the course table's groups, the group written in the "Grupo" field as extra evidence | OCR lines, roster, a `CtcLineScorer`, optional groups | `Proposal`, probabilities |
| `split_plan.py` | the plan: splits + who each exam belongs to; manual edits; warnings; page-count outliers; `NoReading`, the proposer with no names (no Moodle table) | splits, roster, Moodle map, a proposer | assignments, unassigned splits, warnings, stats |
| `originals.py` | each scanned page matched to the page of the exam's originals it was printed from (cheap grid screen, then registration and coverage): each exam's model, unused originals | original pages' darkness, a page's darkness | `PageMatch`, models per exam |
| `blank_pages.py` | blank pages: page kinds (sides by print; with originals, one statement kind per original page, and one for the unprinted back of each), marks beyond each kind's printed template, the review's choices (the cover's included; statement choices carried from the previous PDF, `carry_kind_choices`), printed pages upside down | splits, per-page darkness, originals' matches | kinds, scores, `BlankPages`, pages to turn |
| `exporter.py` | the only module that writes output: each exam's PDF at the path the layout gave it (`write_exam_pdfs`: main ZIPs and special cases alike), and the ZIPs (`zip_output`) | (pages, path) per PDF -- an exam's, or one problem's: not necessarily together --, `PdfSource`, pages to skip | the PDFs, ZIP paths |

### `web/` -- the local app

What the app does lives in `web/aplicacion/`, one module per screen, with no Flask in it: plain data in and out, a `Rechazo` for what can't be done. `web/rutas/` only turns HTTP requests into those calls and their answers back into JSON, images and downloads, so another front end could call the same actions.

| Module | What it does |
|---|---|
| `app.py` | `create_app`: the Flask app, the session's `AppState` (in `app.extensions`), this launch's id, one Blueprint per screen registered, refusals as JSON errors; the `.js` MIME type |
| `pipeline.py` | the analysis job (`ejecutar_deteccion`: OCR and splits, the names, every page measured; stops at its next page when its upload goes stale) and the builders the tests use too (`detector_lectura_nombres`, `lector_de_nombres`, `paginas_en_blanco`, `enunciado_por_aspecto`: the statement's pages by look within each model, for the cleaning and the problems screen) |
| `informe.py` | the export's report: a row per exam (student, source file and pages, removed pages, model, how the student was assigned -- `SplitPlan.assignment_origin` --, ZIP and file; with splitting by problem, a column per problem holding its pages -- empty: not handed in -- and «Sin revisar») and the students without an exam (`informe`, at export), written as .xlsx when asked (`escribir_xlsx`); no Flask |
| `exportacion.py` | how the export is laid out: the levels a run can split by (`niveles`), the user's arrangement made valid (`estructura`), each exam's ZIP and path and the file names -- `<ID>-<initials>.pdf`, Moodle's student folder (`carpeta_moodle`, no `_` in the name) -- (`distribuir`), the special cases apart, `00-…` (`casos_especiales`), with each exam split (by problem, or the statement apart) each PDF cut into its parts, its name ending in the part -- `-p3`, `-p3-p4` (joined), `-cuestion`, `-enunciado`, `-respuestas`; a sheet with two in both -- (`Secciones`, used by `distribuir` with the part as a level, «Sección», unused at first; `por_problemas` for the special cases), and the Exportar screen's preview of it (`vista_previa`: tree with the special cases' ZIP last, sizes, Moodle or not, how many ZIPs is usual); the same layout for both; no Flask |
| `modelos.py` | which model each exam gets: the originals, else the cover's words; the models screen's choices win, a choice other than the one read is amber until confirmed (`lecturas_de_modelo`, `modelos_por_examen`) |
| `aplicacion/comun.py` | what every action shares, no Flask: `Rechazo` (a refused action: the user's message, its status, the upload box it's about), the checks before acting (`con_plan`, `con_pdf`, `pagina_del_pdf`: a page of the PDF, in range), the plan response (with the export preview), the undo copy (`instantanea`, `guardar_deshacer`), the covers' look, the cleaning review for the current splits, deleting the output |
| `aplicacion/subir.py` | the upload screen's actions: checking a dropped file, the upload (any object with a `filename` and `save`), starting and stopping the analysis, progress, removing the loaded files |
| `aplicacion/cortes.py` | the splits screen's: the plan and what the analysis found, adding and removing splits, «Confirmar» on a split, thumbnails, the enlarged page (PNG bytes) |
| `aplicacion/modelos.py` | the models screen's: each exam's model, the user's choice |
| `aplicacion/asignacion.py` | the students screen's: reassigning a student, the header crops, empty name zones |
| `aplicacion/problemas.py` | the problems screen's (splitting by problem, asked for on upload): the list (given, else the numbers read), the statement's fronts and their destinations, each answer sheet's problem(s) and doubt for the current splits (`decidir`: also what the export will split by), the choices |
| `aplicacion/limpieza.py` | the cleaning screen's: the review and its choices (each change undoable, statement choices remembered), contrast-stretched pages |
| `aplicacion/exportar.py` | Exportar's: the preview of the arrangement (`vista`), generating the ZIPs as laid out by `web/exportacion.py` and their report (`web/informe.py`), the files to download (paths), deleting them on «Volver» |
| `aplicacion/deshacer.py` | undo, for every review screen |
| `rutas/comun.py` | what the routes share: the state (`estado()`), an action's answer as JSON (`ok`), PNG and downloads, and every `Rechazo` as `{ok: false, error[, campo]}` with its status (`registrar_rechazos`) |
| `rutas/sistema.py` | the page, version, factory settings, heartbeat, quit (the only routes with their own logic: they're about the local server) |
| `rutas/subir.py`, `rutas/cortes.py`, `rutas/modelos.py`, `rutas/asignacion.py`, `rutas/limpieza.py`, `rutas/problemas.py`, `rutas/exportar.py`, `rutas/deshacer.py` | each screen's routes: the request's fields to the action of the same name in `web/aplicacion/` and its answer back |
| `conservar.py` | a new analysis of the same scans (another table, original or option): the review before it set aside on upload (`recoger`), its splits applied over the ones detected (`cortes`), and its decisions that still hold put back at the end (`reponer`); the others marked as overridden in the record. What was read of each page is remembered apart (`PdfSource.recall`, `AppState.memoria_escaneos`), so the analysis runs whole, by the same code, without reading anything twice |
| `registro.py` | the record of the user's decisions on the review screens (`Registro`, `AppState.decisiones`): one entry per split, model, student, page or problem decided, with what Aurora had proposed; the ones an earlier step's change overrides kept apart with the reason. The screens read their choices from it (students and cleaning are applied in `SplitPlan` and `BlankPages`, and traced here); the report says what was changed |
| `state.py` | `AppState`: the session, in memory. One upload's state is declared once, as the fields of `UploadState` (reset whole by `reset_upload`); what the review screens can change is its `ReviewState` part (undo copies every field: `review_snapshot` / `restore_review`); `AppState` itself holds what outlives an upload -- progress with its own lock, stopping a detection (`stop_detection`), the remembered statement choices (`enunciado_recordado`, until `forget_exam`), the per-run temp dir and its cleanup; orphan temp dirs from crashed runs |
| `serializers.py` | `SplitPlan` and `BlankPages` to the JSON the frontend reads |

### Entry points and support

| Module | What it does |
|---|---|
| `launcher.py` | picks a port, starts Flask, opens the browser, OCR warm-up, idle watchdog, Windows priority, cleanup and hard exit (`run.py` calls it) |
| `version.py` | the app version: build-stamped tag, else `pyproject.toml` "(desarrollo)" |
| `medida_hilos.py` | diagnostic OCR thread benchmark (`--medir-hilos`), run before the app starts |

### Frontend (`web/static/js/`)

| Module | Screen | What it does |
|---|---|---|
| `main.js` | all | entry: wires every button, the flow between screens by review mode and "Volver", version dialog, the first screen through `mostrarPaso` |
| `estado.js` | all | shared state (`estado`), `llamarApi`, small text helpers, `referenciaPagina` (a page in its own file), `reconciliar` / `fijarContenido` / `fijarClases` (cards updated in place), `hacerPulsable` (keyboard-clickable cards), `comportamientoDesplazamiento` (reduced motion) |
| `pasos.js` | all | shows one screen at a time, and the side list of the steps this run has (names; numbers only when narrow, the names then opening on hover; or numbered titles when there is no room); places the HUD and the floating «Ayuda» as its mirror on the right of the screen's box, when they fit |
| `iconos.js` | all | inline SVG icons, `textoConIcono` |
| `avisos.js` | splits, models, students, cleaning | information lists (one box, named by what it holds: «Estudiantes sin examen (72)»), the HUD, `desplazarHasta` |
| `ir-al-final.js` | splits, models, students, cleaning | the go-to-end arrow |
| `solo-dudoso.js` | splits, models, students, cleaning | the review modes' filter: "moderada" and "mínima" show only a screen's flagged cards (amber and red), with their context (`vecinos`: ±1 card; `contexto`: more cards a flagged one needs -- an unusual exam, from the split before to the split after), "Ver todo" to see the rest; with `huecos` (splits), each hidden stretch as an empty card («··· N páginas sin avisos») that opens it |
| `subir.js` | upload | the files: drop zones (a checked file as a removable chip; reachable with Tab and Intro, `hacerElegible`), file checks, the scans' list, why "Analizar" is greyed out, upload and start; «Seguir con la revisión» when the files and options are those analysed (`firmaEntrada`); «Quitar los archivos cargados» |
| `opciones.js` | upload | its options: model words, the cleaning checkboxes, "Más opciones" (folded; its title sums up what's set), the review mode; a change calls back `subir.js` (`alCambiarOpciones`, wired in `main.js`) |
| `configuracion.js` | all | everything kept in the browser, the only module touching `localStorage`: its keys (`CLAVES`), `leer` / `leerObjeto` / `guardar` (never throw); the settings from the factory file at every launch (another launch's dropped) and on «Restablecer la configuración» |
| `selectores.js` | splits, models, students, cleaning | the flagged cards' selectors shared by a screen's HUD and its help |
| `procesando.js` | processing | progress polling; one row and bar per stage; time left per stage (pace over the last 30 units, highest of the last 10 estimates) and in total (in the button row) |
| `revision.js` | splits | split cards (outlier counts by direction, «Confirmar» on amber ones), second opinion, splits HUD, enlarged page |
| `zona-nombre.js` | students | name zone drawing, header crops, empty-zone check |
| `modelos.js` | models | the models step: a grid of cards, each the line its model was read from (framed, cropped from the cover's top; the whole top when nothing was read), one joined control with the models and "Sin modelo", HUD |
| `editor-problemas.js` | upload, problems | the problems editor (a dialog): a row per file, its pills the problems in it; «Del 1 al N», «Un problema con nombre…», «Usar estos» (the numbers read on upload); a pill dropped on a row joins that file, on a pill becomes another name of it, on the last row a file of its own; a pill's × removes it (a name's ×, in a pill of several, splits it off); Alt+↑/↓ move a focused pill; `describirProblemas` for the upload screen's summary |
| `problemas.js` | problems (splitting by problem) | the list and each problem's count («Cambiar»), the statement's pages and where each goes, a row per exam with every problem as a pill (found blue, missing outlined in red) dragged onto a sheet to add it, a card per answer sheet (the top of its page, its problems as pills, bottom right, each with a ×), each card's «Asignar a…» box (one problem, two on one sheet, «Enunciado», «Otras hojas»), «Confirmar»; backs and statement sheets hidden until «Separar esta página» in the magnifier (`visor.js`'s header part), then cards beside their sheet taking their own problem (or a destination for that exam), «Juntar con su hoja»; the exam's header sticky while its sheets scroll; the HUD |
| `asignacion.js` | students | assignment cards (the student and group, the page in its file, ‹ › through the exam's pages, where the name was read, the "Asignar a…" box; the student's icon before the name), assign HUD with its count |
| `deshacer.js` | splits, models, students, cleaning | undo history (the server's change numbers), notice, round button, ⌘Z / Ctrl+Z |
| `visor.js` | splits, students, cleaning, help | the enlarged page with ‹ › and ← →: a page's neighbours (splits, cleaning, contrast-stretched there) or a whole exam (students); or one picture alone, a Moodle guide's screenshot (`abrirImagen`) |
| `dialogo.js` | all | the app's own question and notice dialog (`preguntar`, `avisar`), instead of `confirm()`/`alert()` |
| `ayuda.js` | all but processing | in-app help: the "Ayuda" button in the header (F1 on Windows and Linux; greyed out while processing; once the header has scrolled away, a copy floats above the HUD, hidden while the panel is open) and its side panel (what to do, what's on the screen -- hovering an item's name highlights it, "Señálamelo" for cards anywhere on a long screen, and for a single thing only while it's scrolled out of view, a Moodle guide's link under its item --, shortcuts, frequent problems), "Cómo funciona esta pantalla" on the review screens (open the first time, folded after) |
| `explicaciones.js` | splits, models, students, cleaning | the ⓘ on a card's warning line and the box it opens: what the warning means and what to do |
| `textos-ayuda.js` | all but processing | the help's texts: per screen (`AYUDA`), per card warning (`EXPLICACIONES`) and the Moodle guides (`GUIAS`, with their screenshots in `static/ayuda/`, numbers drawn on them); no logic |
| `buscar-alumno.js` | students | student search |
| `blancas.js` | cleaning | the cleaning step: statement roles and their folds of pages, answer-sheet faces (the bulk "Con algo escrito" switch, deciding every such face, hidden when there's none; sort by marks), each card with its Mantener/Quitar switch and, when amber, «Confirmar» |
| `confirmar.js` | confirm («Exportar») | what goes apart, generate and download (then the result alone), «Volver a la pantalla principal» (the next group: the course table and the download's arrangement kept), heartbeat, quit (a closing card) |
| `descarga.js` | confirm («Exportar») | how the download is arranged: the levels as chips joined by «›» switches (drag, arrows, «Sin usar»), the tree of what will be made and its two notices (Moodle; how many ZIPs and how big) -- drawn from the server's layout, never worked out here |

## 4. API routes (*generated*)

What each one takes and returns: the docstring of the action it calls in `web/aplicacion/` (one module per screen; the handler in `web/rutas/` only translates HTTP).

<!-- generated:api-routes -->
| Method | Route | Handler (`web/rutas/`) | Called from |
|---|---|---|---|
| GET | `/` | `sistema.index` | the browser |
| GET | `/api/configuracion` | `sistema.configuracion` | `configuracion.js` |
| GET | `/api/version` | `sistema.version` | `main.js` |
| POST | `/api/heartbeat` | `sistema.heartbeat` | `confirmar.js` |
| POST | `/api/salir` | `sistema.salir` | `confirmar.js` |
| POST | `/api/subir` | `subir.subir` | `subir.js` |
| GET | `/api/decisiones` | `subir.decisiones` | `subir.js` |
| POST | `/api/casilla-problema` | `subir.casilla_problema` | `opciones.js` |
| GET | `/api/casilla-problema/<int:numero>` | `subir.vistazo` | `opciones.js` |
| POST | `/api/inspeccionar` | `subir.inspeccionar` | `subir.js` |
| POST | `/api/detectar` | `subir.detectar` | `subir.js` |
| POST | `/api/detener` | `subir.detener` | `main.js` |
| GET | `/api/progreso` | `subir.progreso` | `procesando.js` |
| GET | `/api/paginas-candidatas` | `subir.paginas_candidatas` | `subir.js` |
| POST | `/api/quitar-archivos` | `subir.quitar_archivos` | `subir.js` |
| GET | `/api/plan` | `cortes.obtener_plan` | `procesando.js` |
| POST | `/api/plan/anadir-split` | `cortes.anadir_split` | `revision.js` |
| POST | `/api/plan/eliminar-split` | `cortes.eliminar_split` | `revision.js` |
| POST | `/api/plan/confirmar-corte` | `cortes.confirmar_corte` | `revision.js` |
| GET | `/api/miniatura/<int:pagina>` | `cortes.miniatura` | `revision.js` |
| GET | `/api/pagina/<int:pagina>` | `cortes.pagina_ampliada` | `visor.js` |
| GET | `/api/modelos` | `modelos.obtener_modelos` | `modelos.js` |
| POST | `/api/modelos/elegir` | `modelos.elegir_modelo` | `modelos.js` |
| POST | `/api/plan/reasignar` | `asignacion.reasignar` | `asignacion.js` |
| GET | `/api/encabezado/<int:pagina>` | `asignacion.encabezado` | `modelos.js`, `problemas.js`, `zona-nombre.js` |
| GET | `/api/zonas-vacias` | `asignacion.zonas_vacias` | `zona-nombre.js` |
| GET | `/api/paginas-blanco` | `limpieza.paginas_blanco` | `blancas.js` |
| POST | `/api/paginas-blanco/pagina` | `limpieza.paginas_blanco_pagina` | `blancas.js` |
| POST | `/api/paginas-blanco/paginas` | `limpieza.paginas_blanco_paginas` | `blancas.js` |
| POST | `/api/paginas-blanco/tipo` | `limpieza.paginas_blanco_tipo` | `blancas.js` |
| POST | `/api/paginas-blanco/ninguna` | `limpieza.paginas_blanco_ninguna` | `blancas.js` |
| POST | `/api/paginas-blanco/propuesta` | `limpieza.paginas_blanco_propuesta` | `blancas.js` |
| GET | `/api/pagina-contraste/<int:pagina>` | `limpieza.pagina_contraste` | `blancas.js`, `problemas.js`, `visor.js` |
| POST | `/api/vista-descarga` | `exportar.vista_descarga` | `descarga.js` |
| POST | `/api/confirmar` | `exportar.confirmar` | `confirmar.js` |
| GET | `/api/descargar-zip` | `exportar.descargar_zip` | `confirmar.js` |
| GET | `/api/descargar-informe` | `exportar.descargar_informe` | `confirmar.js` |
| GET | `/api/descargar-zip-casos-especiales` | `exportar.descargar_zip_casos_especiales` | `confirmar.js` |
| POST | `/api/confirmar/limpiar` | `exportar.limpiar_confirmacion` | `confirmar.js` |
| POST | `/api/deshacer` | `deshacer.deshacer` | `deshacer.js` |
| GET | `/api/problemas` | `problemas.obtener_problemas` | `problemas.js` |
| POST | `/api/problemas/elegir` | `problemas.elegir_problemas` | `problemas.js` |
| POST | `/api/problemas/confirmar` | `problemas.confirmar_problemas` | `problemas.js` |
| POST | `/api/problemas/enunciado` | `problemas.destino_enunciado` | `problemas.js` |
| POST | `/api/problemas/separar` | `problemas.separar_pagina` | `problemas.js` |
| POST | `/api/problemas/lista` | `problemas.cambiar_lista` | `problemas.js` |
<!-- /generated:api-routes -->

## 5. Dependencies (*generated*)

Python, inside the package (arrows: "imports"):

<!-- generated:python-deps -->
```mermaid
flowchart LR
  subgraph entrada["entry points"]
    launcher["launcher"]
    medida_hilos["medida_hilos"]
    version["version"]
  end
  subgraph web["web/"]
    web_aplicacion_asignacion["asignacion"]
    web_aplicacion_comun["comun"]
    web_aplicacion_cortes["cortes"]
    web_aplicacion_deshacer["deshacer"]
    web_aplicacion_exportar["exportar"]
    web_aplicacion_limpieza["limpieza"]
    web_aplicacion_modelos["modelos"]
    web_aplicacion_problemas["problemas"]
    web_aplicacion_subir["subir"]
    web_app["app"]
    web_conservar["conservar"]
    web_exportacion["exportacion"]
    web_informe["informe"]
    web_modelos["modelos"]
    web_pipeline["pipeline"]
    web_registro["registro"]
    web_rutas_asignacion["asignacion"]
    web_rutas_comun["comun"]
    web_rutas_cortes["cortes"]
    web_rutas_deshacer["deshacer"]
    web_rutas_exportar["exportar"]
    web_rutas_limpieza["limpieza"]
    web_rutas_modelos["modelos"]
    web_rutas_problemas["problemas"]
    web_rutas_sistema["sistema"]
    web_rutas_subir["subir"]
    web_serializers["serializers"]
    web_state["state"]
  end
  subgraph core["core/"]
    core_blank_pages["blank_pages"]
    core_boundary_detector["boundary_detector"]
    core_cover_look["cover_look"]
    core_ctc_scorer["ctc_scorer"]
    core_exporter["exporter"]
    core_groups["groups"]
    core_ids["ids"]
    core_model_words["model_words"]
    core_moodle_map["moodle_map"]
    core_name_reader["name_reader"]
    core_name_zone["name_zone"]
    core_originals["originals"]
    core_pdf_source["pdf_source"]
    core_problems["problems"]
    core_roster["roster"]
    core_split_plan["split_plan"]
    core_spreadsheet["spreadsheet"]
  end
  core_boundary_detector --> core_cover_look
  core_boundary_detector --> core_model_words
  core_boundary_detector --> core_pdf_source
  core_ctc_scorer --> core_boundary_detector
  core_exporter --> core_pdf_source
  core_groups --> core_ids
  core_groups --> core_spreadsheet
  core_model_words --> core_boundary_detector
  core_moodle_map --> core_ids
  core_moodle_map --> core_spreadsheet
  core_name_reader --> core_boundary_detector
  core_name_reader --> core_split_plan
  core_originals --> core_blank_pages
  core_pdf_source --> core_blank_pages
  core_problems --> core_boundary_detector
  core_problems --> core_ctc_scorer
  core_roster --> core_groups
  core_split_plan --> core_roster
  launcher --> medida_hilos
  launcher --> web_app
  launcher --> web_state
  medida_hilos --> core_boundary_detector
  medida_hilos --> core_pdf_source
  medida_hilos --> launcher
  medida_hilos --> version
  web_aplicacion_asignacion --> core_name_zone
  web_aplicacion_asignacion --> web_aplicacion_comun
  web_aplicacion_asignacion --> web_registro
  web_aplicacion_asignacion --> web_state
  web_aplicacion_comun --> core_blank_pages
  web_aplicacion_comun --> core_cover_look
  web_aplicacion_comun --> core_originals
  web_aplicacion_comun --> core_pdf_source
  web_aplicacion_comun --> core_split_plan
  web_aplicacion_comun --> web_modelos
  web_aplicacion_comun --> web_pipeline
  web_aplicacion_comun --> web_registro
  web_aplicacion_comun --> web_serializers
  web_aplicacion_comun --> web_state
  web_aplicacion_cortes --> core_originals
  web_aplicacion_cortes --> core_split_plan
  web_aplicacion_cortes --> web_aplicacion_comun
  web_aplicacion_cortes --> web_pipeline
  web_aplicacion_cortes --> web_registro
  web_aplicacion_cortes --> web_state
  web_aplicacion_deshacer --> web_aplicacion_comun
  web_aplicacion_deshacer --> web_state
  web_aplicacion_exportar --> core_exporter
  web_aplicacion_exportar --> core_problems
  web_aplicacion_exportar --> web_aplicacion_comun
  web_aplicacion_exportar --> web_aplicacion_problemas
  web_aplicacion_exportar --> web_exportacion
  web_aplicacion_exportar --> web_informe
  web_aplicacion_exportar --> web_modelos
  web_aplicacion_exportar --> web_state
  web_aplicacion_limpieza --> core_blank_pages
  web_aplicacion_limpieza --> web_aplicacion_comun
  web_aplicacion_limpieza --> web_registro
  web_aplicacion_limpieza --> web_state
  web_aplicacion_modelos --> web_aplicacion_comun
  web_aplicacion_modelos --> web_modelos
  web_aplicacion_modelos --> web_registro
  web_aplicacion_modelos --> web_state
  web_aplicacion_problemas --> core_blank_pages
  web_aplicacion_problemas --> core_originals
  web_aplicacion_problemas --> core_problems
  web_aplicacion_problemas --> web_aplicacion_comun
  web_aplicacion_problemas --> web_exportacion
  web_aplicacion_problemas --> web_pipeline
  web_aplicacion_problemas --> web_registro
  web_aplicacion_problemas --> web_serializers
  web_aplicacion_problemas --> web_state
  web_aplicacion_subir --> core_boundary_detector
  web_aplicacion_subir --> core_groups
  web_aplicacion_subir --> core_moodle_map
  web_aplicacion_subir --> core_pdf_source
  web_aplicacion_subir --> core_problems
  web_aplicacion_subir --> core_roster
  web_aplicacion_subir --> web_aplicacion_comun
  web_aplicacion_subir --> web_conservar
  web_aplicacion_subir --> web_pipeline
  web_aplicacion_subir --> web_state
  web_app --> web_rutas_asignacion
  web_app --> web_rutas_comun
  web_app --> web_rutas_cortes
  web_app --> web_rutas_deshacer
  web_app --> web_rutas_exportar
  web_app --> web_rutas_limpieza
  web_app --> web_rutas_modelos
  web_app --> web_rutas_problemas
  web_app --> web_rutas_sistema
  web_app --> web_rutas_subir
  web_app --> web_state
  web_conservar --> core_blank_pages
  web_conservar --> core_split_plan
  web_conservar --> web_exportacion
  web_conservar --> web_modelos
  web_conservar --> web_registro
  web_conservar --> web_state
  web_exportacion --> core_ids
  web_exportacion --> core_model_words
  web_exportacion --> core_problems
  web_exportacion --> core_split_plan
  web_informe --> core_roster
  web_informe --> core_split_plan
  web_informe --> web_registro
  web_modelos --> core_model_words
  web_modelos --> core_originals
  web_modelos --> web_registro
  web_modelos --> web_state
  web_pipeline --> core_blank_pages
  web_pipeline --> core_boundary_detector
  web_pipeline --> core_cover_look
  web_pipeline --> core_ctc_scorer
  web_pipeline --> core_name_reader
  web_pipeline --> core_name_zone
  web_pipeline --> core_originals
  web_pipeline --> core_pdf_source
  web_pipeline --> core_problems
  web_pipeline --> core_split_plan
  web_pipeline --> web_conservar
  web_pipeline --> web_modelos
  web_pipeline --> web_state
  web_rutas_asignacion --> core_name_zone
  web_rutas_asignacion --> web_aplicacion_asignacion
  web_rutas_asignacion --> web_rutas_comun
  web_rutas_comun --> web_aplicacion_comun
  web_rutas_comun --> web_state
  web_rutas_cortes --> web_aplicacion_cortes
  web_rutas_cortes --> web_rutas_comun
  web_rutas_deshacer --> web_aplicacion_deshacer
  web_rutas_deshacer --> web_rutas_comun
  web_rutas_exportar --> web_aplicacion_exportar
  web_rutas_exportar --> web_rutas_comun
  web_rutas_limpieza --> web_aplicacion_limpieza
  web_rutas_limpieza --> web_rutas_comun
  web_rutas_modelos --> web_aplicacion_modelos
  web_rutas_modelos --> web_rutas_comun
  web_rutas_problemas --> web_aplicacion_problemas
  web_rutas_problemas --> web_rutas_comun
  web_rutas_sistema --> version
  web_rutas_sistema --> web_rutas_comun
  web_rutas_subir --> web_aplicacion_subir
  web_rutas_subir --> web_rutas_comun
  web_serializers --> core_blank_pages
  web_serializers --> core_model_words
  web_serializers --> core_split_plan
  web_state --> core_blank_pages
  web_state --> core_boundary_detector
  web_state --> core_groups
  web_state --> core_originals
  web_state --> core_pdf_source
  web_state --> core_roster
  web_state --> core_split_plan
  web_state --> web_conservar
  web_state --> web_informe
  web_state --> web_registro
```
<!-- /generated:python-deps -->

JavaScript modules:

<!-- generated:js-deps -->
```mermaid
flowchart LR
  asignacion["asignacion.js"]
  avisos["avisos.js"]
  ayuda["ayuda.js"]
  blancas["blancas.js"]
  buscar_alumno["buscar-alumno.js"]
  configuracion["configuracion.js"]
  confirmar["confirmar.js"]
  descarga["descarga.js"]
  deshacer["deshacer.js"]
  dialogo["dialogo.js"]
  editor_problemas["editor-problemas.js"]
  explicaciones["explicaciones.js"]
  ir_al_final["ir-al-final.js"]
  main["main.js"]
  modelos["modelos.js"]
  opciones["opciones.js"]
  pasos["pasos.js"]
  problemas["problemas.js"]
  procesando["procesando.js"]
  revision["revision.js"]
  selectores["selectores.js"]
  solo_dudoso["solo-dudoso.js"]
  subir["subir.js"]
  textos_ayuda["textos-ayuda.js"]
  visor["visor.js"]
  zona_nombre["zona-nombre.js"]
  asignacion --> avisos
  asignacion --> deshacer
  asignacion --> dialogo
  asignacion --> explicaciones
  asignacion --> selectores
  asignacion --> solo_dudoso
  asignacion --> visor
  asignacion --> zona_nombre
  ayuda --> avisos
  ayuda --> configuracion
  ayuda --> textos_ayuda
  ayuda --> visor
  blancas --> avisos
  blancas --> configuracion
  blancas --> deshacer
  blancas --> explicaciones
  blancas --> pasos
  blancas --> selectores
  blancas --> solo_dudoso
  blancas --> visor
  buscar_alumno --> asignacion
  buscar_alumno --> avisos
  buscar_alumno --> solo_dudoso
  confirmar --> asignacion
  confirmar --> avisos
  confirmar --> descarga
  confirmar --> dialogo
  confirmar --> explicaciones
  confirmar --> pasos
  confirmar --> subir
  descarga --> explicaciones
  deshacer --> dialogo
  explicaciones --> ayuda
  explicaciones --> textos_ayuda
  main --> asignacion
  main --> ayuda
  main --> blancas
  main --> buscar_alumno
  main --> configuracion
  main --> confirmar
  main --> deshacer
  main --> dialogo
  main --> editor_problemas
  main --> explicaciones
  main --> ir_al_final
  main --> modelos
  main --> opciones
  main --> pasos
  main --> problemas
  main --> procesando
  main --> revision
  main --> solo_dudoso
  main --> subir
  main --> visor
  main --> zona_nombre
  modelos --> avisos
  modelos --> deshacer
  modelos --> dialogo
  modelos --> explicaciones
  modelos --> pasos
  modelos --> selectores
  modelos --> solo_dudoso
  opciones --> configuracion
  opciones --> editor_problemas
  pasos --> avisos
  pasos --> ayuda
  pasos --> deshacer
  pasos --> ir_al_final
  problemas --> avisos
  problemas --> deshacer
  problemas --> dialogo
  problemas --> editor_problemas
  problemas --> explicaciones
  problemas --> selectores
  problemas --> solo_dudoso
  problemas --> visor
  procesando --> deshacer
  procesando --> pasos
  procesando --> revision
  revision --> asignacion
  revision --> avisos
  revision --> deshacer
  revision --> dialogo
  revision --> explicaciones
  revision --> pasos
  revision --> selectores
  revision --> solo_dudoso
  revision --> visor
  revision --> zona_nombre
  subir --> dialogo
  subir --> opciones
  subir --> pasos
  subir --> procesando
  textos_ayuda --> selectores
  zona_nombre --> configuracion
```

Not drawn: `estado.js`, imported by `asignacion`, `avisos`, `ayuda`, `blancas`, `buscar-alumno`, `configuracion`, `confirmar`, `descarga`, `deshacer`, `ir-al-final`, `main`, `modelos`, `opciones`, `pasos`, `problemas`, `procesando`, `revision`, `solo-dudoso`, `subir`, `visor`, `zona-nombre`.
Not drawn: `iconos.js`, imported by `asignacion`, `avisos`, `ayuda`, `blancas`, `buscar-alumno`, `confirmar`, `descarga`, `deshacer`, `editor-problemas`, `explicaciones`, `ir-al-final`, `main`, `modelos`, `opciones`, `problemas`, `procesando`, `revision`, `solo-dudoso`, `subir`, `visor`, `zona-nombre`.
<!-- /generated:js-deps -->

External libraries, by who uses them: PyMuPDF (`pdf_source`, AGPL --
hence this project's AGPL license), RapidOCR + onnxruntime (`boundary_detector`,
`ctc_scorer`), OpenCV and numpy (`cover_look`, `blank_pages`,
`name_reader`, `ctc_scorer`, `pdf_source`), rapidfuzz (`name_reader`), pandas + odfpy/openpyxl/xlrd (`spreadsheet`), Flask/werkzeug (`web`,
`launcher`). Exact versions: `requirements.lock`.

## 6. Where the data lives

| Data | Where | Until |
|---|---|---|
| Uploaded files, output folders, ZIPs | `AppState.work_dir` (a temp dir per run) | "Salir", idle timeout, or the next start's orphan sweep (older than 2 h) |
| The plan, the student records, OCR lines, thumbnails, darkness, blank-page choices | `AppState` (memory) | the next upload (`reset_upload`) or quitting |
| The export's report | `AppState.informe` (memory); its `.xlsx` in `work_dir` only once downloaded | the ZIPs going («Volver», the arrangement changed), the next upload, or quitting |
| What was read of each scanned page (OCR lines, looks, thumbnails, the recogniser's output, darkness, matches) | `AppState.memoria_escaneos` (memory), for one set of scans by content | other scans analysed, «Quitar los archivos cargados» or quitting |
| The OCR engine | `AppState` (memory), one per process | quitting |
| Settings: review mode, cleaning options, the cleaning screen's order | the browser (`localStorage`, `aurora-…` keys), starting from `static/configuracion-de-fabrica.json` | the app's next launch (`configuracion.js`), or «Restablecer la configuración» |
| The download's arrangement (levels, «Sin usar», the ZIP switch) | the browser (`estado.estructura`, memory) | the app's next launch or a reload; kept for the next group |
| Name zone, header height, which "Cómo funciona" folds were seen, «Más opciones» open | the browser (`localStorage`) | the app's next launch; the name zone also with «Quitar los archivos cargados» |
| Every decision of the review screens, with Aurora's proposal | `AppState.decisiones` (memory) | the next upload |
| The statement choices, for the next group of the same exam | `AppState.enunciado_recordado` (memory) | «Quitar los archivos cargados» or quitting |
| The course table, originals, model words | the browser (the files chosen), sent again with each upload | «Quitar los archivos cargados» or a reload |

## 7. Where to change things

| To change... | Look at |
|---|---|
| how splits are found | `boundary_detector.py`, `cover_look.py`; a new criterion = a new `ExamBoundaryDetector` |
| how names are read or scored | `name_reader.py`, `ctc_scorer.py`; the likelihood tables there were learned on real stacks |
| how each exam's model is told | `model_words.py` (the words), `originals.py` (the originals), `web/modelos.py` (which wins, the choices) |
| how each answer sheet's problem is read and decided | `problems.py`: the readings, `WEIGHTS`, the transitions, `SURE` (fitted on real stacks) |
| what the Moodle tables make | `AppState.salida` (`web/state.py`), `/api/confirmar`, `exporter.py` |
| what an edit to splits or students does | `split_plan.py` (no I/O: unit-test it directly) |
| blank-page detection | `blank_pages.py` (its thresholds were measured on real stacks) |
| what's exported and how it's named | `exporter.py`, `ids.py` |
| a screen | its JS module (section 3) + `index.html` + `style.css` tokens; HUD rows in `avisos.js`; its help in `textos-ayuda.js` |
| a new API call | the action in the screen's `web/aplicacion/` module (plain data in and out, `Rechazo` for what the user can't do; `con_plan` / `con_pdf` / `pagina_del_pdf` if it needs them), a route in its `web/rutas/` module calling it, the screen's JS, then regenerate this file; a new screen's modules go in `create_app` and `ORDEN_RUTAS` (`tests/architecture_map.py`) |
| a setting and its factory value | `static/configuracion-de-fabrica.json`, `estado.fabrica` (`estado.js`), the module that reads it, `configuracion.js` (`CLAVES_AJUSTES`, `configuracionCambiada`) |
| packaging, CI | `aurora_exam_splitter.spec`, `.github/workflows/` (builds on each version tag, a smoke test of the frozen app first) |
