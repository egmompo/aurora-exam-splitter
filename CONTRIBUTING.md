# Contributing to Aurora Exam Splitter

Aurora is a local web app (Flask + plain HTML/CSS/JS) packaged with
PyInstaller into a double-clickable app for Windows, macOS and Linux. Its
users are university staff in Spain: everything they read -- the app,
the [README](README.md), the [tutorial](docs/TUTORIAL.md), the release
notes -- is in **Spanish (Spain)**. Everything developers read -- code,
comments, commit messages, this file and
[`docs/development/`](docs/development/) -- is in **English**.

- [`docs/development/ARCHITECTURE.md`](docs/development/ARCHITECTURE.md):
  what each module does, takes and gives, and each user action end to end
  (screen → JS → API → core → state). Start here.
- [`docs/development/WORKFLOW.md`](docs/development/WORKFLOW.md): how a
  run works, stage by stage: which pages each stage looks at, what is OCR.
- [`docs/development/MATHEMATICAL_MODEL.md`](docs/development/MATHEMATICAL_MODEL.md):
  every measurement and decision as formulas, with its constants. Its
  formulas use GitHub's math syntax (```` ```math ```` blocks, `` $`…`$ ``
  inline: Markdown leaves them alone) and no `\operatorname`, which
  GitHub refuses (`\mathrm{…}` instead).

## Setup and everyday commands

Python 3.12, on purpose (the broadest onnxruntime/RapidOCR wheel
availability across the three systems).

```bash
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.lock   # exact, tested versions
.venv/bin/pip install --no-deps -e .

.venv/bin/python run.py                       # run locally (opens the browser)
.venv/bin/python -m pytest                    # every test
.venv/bin/python -m pytest -m "not slow"      # without real OCR inference (~5 s)
.venv/bin/ruff check aurora_exam_splitter tests run.py && .venv/bin/mypy aurora_exam_splitter
.venv/bin/python tests/architecture_map.py    # regenerate ARCHITECTURE.md's generated parts
```

CI (`.github/workflows/tests.yml`) runs ruff, mypy and pytest on every
push: run them before committing. `AURORA_PORT` and `AURORA_NO_BROWSER`
start the app on a fixed port without opening a browser (for driving it
headlessly).

## Dependencies

Every install path uses the exact versions in `requirements.lock`;
`pyproject.toml` holds the allowed ranges (e.g. `pymupdf<2`: PyMuPDF 2.0
broke every frozen build once). Upgrading is deliberate: regenerate the
lock, run the full test suite, commit it.

```bash
uv pip compile pyproject.toml --extra dev --universal --python-version 3.12 --no-header --no-annotate -o requirements.lock
# add --upgrade (everything) or --upgrade-package <name> (one) to upgrade
```

**License: AGPL-3.0-or-later**, a constraint rather than a preference:
PyMuPDF, a core dependency, is AGPL/commercial. Check the license of any
new dependency against it.

## Tests

Tests in `tests/` mirror `core/` and `web/` and use synthetic data only,
so they all run in any clone and in CI. Tests marked `slow` load
RapidOCR's models and run real inference. Some checks worth knowing:

- `test_frontend_modules.py` checks the JS modules statically (imports,
  exports, no import cycles, every `getElementById` id exists, every card
  warning has its help text) and parses each with Node when it's
  installed: CI has no browser. Run the fast tests right after any JS
  edit -- a name declared twice in one function stops its module from
  loading, which in the app is only a blank page.
- `test_architecture_doc.py` fails when ARCHITECTURE.md's generated parts
  are stale or a new module or route isn't described there.

For UI changes, also drive the app headlessly (Playwright, outside the
project's dependencies) in Chromium, WebKit and Firefox, and check
outcomes, not just that an action ran.

**Never put real student data in the repository** -- not in tests, not in
comments, not in documents: names, IDs, e-mails, scans. Use invented
names (the tests use physicists: de Broglie, Fermi, Curie...) and
obviously fake IDs. Real exams for local testing stay outside the
repository (`sample-data/` is git-ignored).

## Building

```bash
.venv/bin/pyinstaller aurora_exam_splitter.spec
```

Run it on each system: builds aren't portable across them. The app is
**onedir** (a folder on Linux/Windows, a `.app` bundle with `LSUIElement`
on macOS: no Dock icon; it quits from the web page or after 90 idle
minutes). Keep `strip=False`: stripping invalidated `python312.dll`'s
signature and a managed Windows machine refused to load it. The OCR
models are fetched before PyInstaller and must be inside the bundle: the
packaged app never downloads anything.

## The web page

`website/` is the project's page on GitHub Pages
(<https://egmompo.github.io/aurora-exam-splitter/>), in Spanish, for
users: what the app does, the download for their system and the first
launch's quirks, nothing more (the tutorial covers the rest). Plain
HTML/CSS/JS, no build step and nothing loaded from third parties (system
fonts, no analytics). `.github/workflows/website.yml` publishes it on
every push to `main` that touches it, adding the SmartScreen pictures
from `docs/imagenes/` (one copy for the page and the tutorial). It has
no download links of its own: `descargas.js` asks GitHub's API for the
latest release and links each system's ZIP by its `-<system>.zip`
ending, so a release needs no redeploy; if the API doesn't answer, the
buttons lead to the latest release's page. `tests/test_website.py`
checks its files and that each system's panel matches `build.yml`'s
ZIP names. To preview it, assemble it as the workflow does and serve
the folder (`python -m http.server -d _site`).

## Releases

Releases are git-tag-driven. `.github/workflows/build.yml` runs on a
pushed `v*` tag: it builds the three systems, smoke-tests each frozen app
(it must start and serve every JS module as JavaScript) and attaches the
zips to the GitHub Release. A tag with a hyphen (`v1.1.0-beta.1`) is a
pre-release and builds macOS only.

The release notes are the annotated tag's message, in Spanish, written
for users (`## Novedades`, `## Correcciones`), one line per paragraph:

```bash
git tag -a vX.Y.Z -F notas.md --cleanup=verbatim   # verbatim keeps the "#" headings
```

Bump `version` in `pyproject.toml` to match: it's what a run from source
shows. A build shows the tag instead: `build.yml` writes it into
`aurora_exam_splitter/_version.py` for the "Acerca de" dialog and the
macOS bundle's version (`version.bundle_version`, numbers only).

## Code conventions

- `core/` is domain logic with no Flask dependency; `split_plan.py` has
  no I/O at all (unit-test it directly); `exporter.py` is the only module
  that writes output, and only after the user confirms.
- Comments explain **why**, not who decided it or when.
- Each document is written for its own reader: README and the tutorial
  for users, `docs/development/` for developers understanding the app,
  this file for those changing it. Conventions -- including how the docs
  themselves are written -- live here; a document gives the reasons for
  the app's behaviour, not the history of how they were reached.
- Frontend: native ES modules in `aurora_exam_splitter/web/static/js/`,
  no framework, no build step; imports stay acyclic; export only what
  another module imports.
- Every colour, shadow, text size and corner radius is a custom property
  on `:root` in `style.css`; no loose values below it.
- Icons are inline SVGs from `iconos.js`, never Unicode symbols. A
  card's warning line starts with its reason's icon (`textoConIcono`),
  then the text, and ends with its ⓘ (`conExplicacion`), centred; the
  icon is glued to the first word and the ⓘ to the last, so neither
  wraps alone.
  Questions and notices use the app's own dialog (`dialogo.js`), never
  `confirm()`/`alert()`.
- Colour by meaning: blue = interactive or selected, amber = to review
  (may be fine), red = will cause a problem or deletes work, grey =
  information. An amber warning names only its reason ("Nombre poco
  seguro", "Tiene algo escrito"): no "dudoso", no "compruébalo" -- the
  colour and the HUD's «Para revisar» say that.
- Accessibility: everything reachable with Tab and usable with Intro or
  Space (clickable cards and drop boxes included); every icon-only button
  and field named (`aria-label`); results and errors announced
  (`role="status"`, `role="alert"`); text at least 4.5:1 against its
  background (WCAG AA) -- check a new colour token.
- One rule on every review screen: a click changes (a split, a switch),
  and an amber card's «Confirmar» accepts it as it is. Never a click that
  changes on one card and confirms on another. «Confirmar» is for the
  app's own choices: a click against clear evidence (a split on a page
  that plainly isn't a cover, a model other than the one read) is warned
  about in amber; on the splits screen a clicked page gets no «Confirmar»
  at all, and on the models screen pressing the chosen model again
  confirms it. A bulk choice («Mantener todas» / «Quitar todas») decides
  its pages like a click on each.
- Settings (review mode, cleaning options, sort orders; not the
  download's arrangement, which lasts for the run)
  start from `static/configuracion-de-fabrica.json` at every launch; the
  code reads them through `estado.fabrica` (that file, the only copy)
  when nothing is kept, never from a default of its own. Only
  `configuracion.js` touches `localStorage`: a new kept value gets its key
  in `CLAVES` and goes through `leer` / `leerObjeto` / `guardar`; a new
  setting also goes in the factory file and in what the reset clears and
  checks (`CLAVES_AJUSTES`, `configuracionCambiada`).
- A selector a screen's HUD and its help both use lives in
  `selectores.js`.
- The web layer: `web/app.py` only builds the app. What each screen does
  is in `web/aplicacion/`, without Flask: one function per user action,
  plain data in and out, `Rechazo` (with the user's message) for what
  can't be done, `con_plan` / `con_pdf` / `pagina_del_pdf` to check
  before acting (shared helpers in `aplicacion/comun.py`, with the undo
  copy); `tests/test_aplicacion.py` checks nothing there imports Flask.
  Each screen's routes are a Blueprint in `web/rutas/` that only turns a
  request into that call and its answer into JSON, an image or a download
  (`rutas/comun.py`: `estado()`, `ok`, `png`, `descarga`); the analysis job is
  `web/pipeline.py`, in stages, saving nothing until it's done; rules
  that aren't HTTP (which model an exam gets, how the export is laid out)
  live in their own module without Flask (`web/modelos.py`,
  `web/exportacion.py`, the export's report in `web/informe.py`), tested
  directly. A rule the screen needs too (the Exportar tree, its notices,
  which «›» it offers) is computed on the server and sent, never written
  again in JavaScript.
- Students: one record each (`core/roster.py`: ID, name, the
  assignment's participant number, group; blank where no table says),
  built once from Moodle's tables, joined by ID; anything new about a
  student goes there, not in a dict of its own. Tables are read by their
  column headers (`spreadsheet.find_column`), Spanish or English.
- Server state: a new piece of one upload's state is a field of
  `UploadState` (`web/state.py`), with its default -- the next upload
  resets it; if a review screen can change it, it goes in `ReviewState`,
  and undo covers it. A user's choice on a review screen is an entry of
  its record (`web/registro.py`, with Aurora's proposal), not a field of
  its own. Only what outlives an upload goes on `AppState`
  itself.
- Anything slow worked out from one scanned page goes through
  `PdfSource.recall`, named with everything else it depends on (a zone, a
  resolution, the originals): a new analysis of the same scans finds it.
- Background work (the analysis) checks, in its progress callback, that
  its upload is still current, and stops when it isn't
  (`AppState.stop_detection`).
- Every card warning has an explanation, and every screen its help, in
  `textos-ayuda.js`; keep them in step with `docs/TUTORIAL.md`. In a
  screen's help, each item names what it highlights on hover
  (`resaltar`: a single thing, which gets «Señálamelo» on its own only
  while it's scrolled out of view -- never what's always on screen, like
  the HUD), or, for cards that can be anywhere on a long screen, a
  permanent «Señálamelo» that steps through them (`selector`). Items
  follow the screen, top to bottom, with the floating boxes (the
  warnings box, then undo) last;
  an item whose thing isn't on screen in a run is left out (`resaltar`,
  or `mostrarSi` when there's nothing to highlight).
- The Moodle guides (`GUIAS`) show screenshots from
  `aurora_exam_splitter/web/static/ayuda/`: cropped, double resolution,
  numbered in the app's blue, WebP, and showing no real people.
  `test_frontend_modules.py` checks every guide's link and picture. The
  tutorial's own pictures (`docs/imagenes/`) follow the same rules.
