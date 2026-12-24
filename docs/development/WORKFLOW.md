# How a run works

Each step as the user sees it, and what happens underneath: which pages it
looks at, what is read with OCR and what is only the pages' **look** or
**darkness**, and what is stored. For the formulas see
`docs/development/MATHEMATICAL_MODEL.md`; for the code, `docs/development/ARCHITECTURE.md`.

## The short version

- **Exams are found by how their covers look, not by OCR.** Every odd page
  is reduced to a small ink grid and compared with a cover's. OCR reads its
  top 30%, but only for the names and the model words.
- **Only odd pages** (1, 3, 5, …) are read and compared during the analysis:
  a double-sided scan puts every cover there. Even pages are only rendered
  when a statement may have been fed face-down, and, with a cleaning option
  or the originals, every page is measured for darkness (no OCR).
- **One OCR pass.** Each odd page's band is read once. Names are then scored
  on the handwriting lines found in that pass, by running only the
  recogniser again on those lines, never the whole OCR.
- **Nothing is written to disk** until "Generar y descargar ZIP". Everything
  lives in memory and in a temporary folder that is deleted on "Salir" or
  90 minutes after the page is closed (an open page keeps the app alive).

| Step | Pages it looks at | OCR? | What it uses |
|---|---|---|---|
| 1. Cargar archivos | none (each file opened and counted) | no | page counts, the tables' columns |
| 2. Buscar las portadas | every odd page; a few even pages | **yes**, the top 30% of odd pages | the look of the whole page; the band's text, kept |
| 2. Leer los nombres escritos | the odd pages' handwriting lines | the recogniser only, on those lines | the text found in the first stage |
| 2. Leer los problemas (splitting by problem) | each odd page's «Problema» box | the recogniser only, on the box's crop | the text found in the first stage, the label's place |
| 2. Comparar con los originales / Buscar las páginas en blanco | every page | no | darkness at 60 dpi |
| 3. Revisar los cortes | thumbnails of the odd pages | no | the looks, again on each edit |
| Revisar los modelos | the covers | no | the text already read; the originals' matches |
| Asignar estudiantes | the covers' tops, on demand | no | the scores already computed |
| Limpieza de los PDF | the pages offered | no | the darkness already measured |
| Revisar los problemas | the answer sheets' tops, on demand | no | the box readings and lines already read; the looks (statement pages) |
| Exportar | every page of every exam | no | the PDF itself, copied page by page |

## 1. Cargar archivos

**The user:** drops the scanned PDF(s), optionally Moodle's two tables and,
under "Más opciones", the exam's originals and other printed sheets, the
model words and the cleaning options; sets the review mode, and presses
"Analizar los exámenes" (greyed out, with the reason beside it, until the
PDF is in). A side list shows this run's steps from here on.

**Underneath:**
- Each file is checked the moment it's dropped: a PDF is opened and its
  pages counted; a table is read and its students (and groups) counted. The
  file is not kept: a wrong one shows up immediately, not after the
  analysis.
- On "Analizar", the files are stored in the run's temporary folder.
  Several scanned PDFs are joined into one, in the list's order; an exam may
  start in one file and end in the next.
- Both tables' columns are found by their headers, Spanish or English (the
  assignment's table falls back to Moodle's column order). The student ID is
  their third column, «Número de ID»: what's left of the `@` when it holds
  an email. The two tables become **one record per student**, joined by
  that ID: name, ID, the participant number in the assignment («ID en la
  tarea», from its table) and class group (from the course table), blank
  where no table says.
- The tables decide what the run will produce (and whether names are read):
  none → numbered PDFs; the course table only → one PDF per student, by
  group; the assignment's table → folders for Moodle's bulk upload.
- Back from the splits screen with the same files and options (compared by
  name, size and date), "Seguir con la revisión" returns to the review; the
  analysis isn't repeated. "Analizar" asks first when a review, or some
  decisions of it, would be lost.
- What's slow to work out from a page (OCR lines, look, thumbnail, the
  recogniser's output, darkness, the original it matches) is remembered
  for these scans, by their content (`PdfSource.recall`): analysed again,
  the same code runs whole and gives the same as from scratch, reading
  only what it hasn't yet. With another table, original or option the
  review's decisions that still hold are put back (`web/conservar.py`).
- "Quitar los archivos cargados" (after asking: it sits just under
  "Más opciones") empties every box and deletes the uploads
  on the server, with the review and what the session remembered of the
  exam (the statement choices, the name zone).
- **Settings** (review mode, cleaning options, the cleaning cards' order): every
  launch starts from the factory ones (`static/configuracion-de-fabrica.json`);
  changes last until the app closes (a reload keeps them), or until
  "Restablecer la configuración". How the download is arranged is not a
  setting: it lasts for the run, kept for the next group.

## 2. Procesando

One row and bar per stage. Which stages run depends on the files and options.
"Cancelar" asks first, then stops the analysis: it ends at the next page
(the page being read can't be interrupted), and the next analysis waits for
it, so nothing of it carries over.

### 2a. "Buscar las portadas" (always)

For **each odd page**, in order:

1. Its top 30% is rendered at 200 dpi.
2. **OCR** (RapidOCR, PP-OCRv5) finds the text lines in it and reads them.
   The lines and their positions are kept: names, groups and model words
   are read from them later, without a second OCR pass.
3. The whole page is rendered small (50 dpi, grey) for its **look**: a
   40-column ink grid (no OCR), as scanned and turned 180° (an upside-down
   cover looks like one turned). The whole page, not just the band: a
   statement's later page may print the cover's very header.
4. Its thumbnail for the splits screen is rendered (80 dpi).

Then, with no further OCR (except to re-read the few pages it turns):

- **The reference cover:** page 1, or, with the originals, the scanned page
  most like each original's first page.
- **Covers upside down:** pages that look like a cover more turned than as
  scanned: turned, and read again.
- **Statements fed face-down:** the page after each cover (its back) gives
  the look of a cover's back; an odd page that looks like one, followed by
  an even page that looks like a cover, is a sheet scanned back first: the
  two pages are swapped. Only those even pages are rendered.
- **The splits:** every odd page that looks enough like the covers (the
  median look of the covers found, recomputed twice). With model words, the
  pages carrying a word that don't look like covers yet can add a second
  reference (a model with a different cover design).

*Time:* this stage is most of the run: about 11 of 13.5 minutes for 3,700
pages on the test machine (one OCR per odd page).

### 2b. "Leer los nombres escritos" (with a Moodle table)

- From the lines kept in 2a, the **printed template** is learned (words and
  lines that repeat across exams, covers and answer sheets apart); what's
  left are the handwriting lines.
- Each page's band is rendered again and **only the recogniser** runs on its
  handwriting lines, giving per-character probabilities; every name part of
  every candidate is scored against every line (CTC word spotting). With the
  course table's groups, the letter in the "Grupo" field is taken from the
  OCR's own reading of it (no second pass).
- The scores become probabilities, and the likeliest assignment of students
  to exams is the proposal; picks under 90% are doubtful, and so are picks
  whose exam has another group written clearly on it.

*Time:* about 2 minutes for 3,700 pages.

### 2b'. "Leer los problemas" (splitting by problem asked for)

- Where the answer sheets print «Problema:» is learned from the lines kept
  in 2a (the label read alone, its median place).
- For **every odd page** -- which are answer sheets is only decided later,
  for the splits as they are then -- the box right of the label is cropped
  from the band, its handwriting found by colour or darkness (the printed
  lines removed), and **only the recogniser** runs on it, decoded over the
  digits and the letters a handwritten digit is read as. One digit and a
  confidence per page are kept: whatever the problem list is, the rest of
  a page's reading comes from the lines kept in 2a, again in moments.

*Time:* a few per cent of 2a.

### 2c. "Comparar con los originales" / "Buscar las páginas en blanco"

Only with the originals or a cleaning option. **Every page**, odd and even,
is rendered at 60 dpi as darkness (no OCR) and kept in memory (compressed):

- **With the originals:** each page is matched to the original page it was
  printed from (a coarse ink-grid screen, then image registration and
  coverage of the print). This gives each exam's model, the statement's
  page roles, and pages printed upside down.
- **With a cleaning option:** pages are grouped by kind (cover's back,
  answer-sheet front, answer-sheet back, statement pages: by the originals'
  print, else the fronts that look alike in nearly every exam of a model,
  each with its back), each kind's
  printed template is the median of its pages, and each page's marks beyond
  that template are measured: blank, doubtful or written.
- Statement pages and answer-sheet fronts found upside down are turned.
  A cover's back and an answer front are told by where the splits fall,
  so after the splits are edited (or an edit undone) those turns are
  found again for the splits as they are, when the next screen opens.

## 3. Revisar y editar los cortes

**The user:** checks the splits on the odd pages' thumbnails; a click adds or
removes a split; amber cards ask for a look, and «Confirmar» settles one as
it is. (The same rule on every review screen: a click changes, «Confirmar»
accepts.) In a moderate or minimal review only the amber and red cards
show, each with its neighbours -- an unusual exam whole, from its split to
the next -- and every hidden stretch as an empty card, «··· N páginas sin
avisos», that opens it.

**Underneath:**
- Amber is the **look's second opinion**: a split that doesn't look like a
  cover, a page without one that does, or a doubtful look. Recomputed
  against the median cover of the current splits after every edit (no OCR).
  A click on a page decides it: a doubtful look is settled; a split added
  on a page that plainly isn't a cover, or removed from one that plainly
  is, stays amber as a warning, with no «Confirmar» on that page
  («Confirmar» is for Aurora's own choices). A misclick that removes a
  real exam's split also shows as the joined exam's page count, below.
- An exam at least double or at most half the median length is amber too,
  saying which way and the usual length.
- Each edit proposes the students again from scratch (only newly needed line
  scores are computed: usually none) and, with cleaning, re-scores the pages
  when leaving the screen.

## Revisar los modelos (with two models or more)

**The user:** checks each exam's model on the line of its cover it was read
from (framed; the whole top when nothing was read); picks another, or "Sin
modelo".

**Underneath:**
- With two model originals or more, the originals decide (from 2c); the
  words on the cover only confirm.
- Otherwise the model is read from the **text OCR already read in 2a**:
  "Modelo/Tipo/Versión/Variante + letter or number" on its own, or the
  user's words. No new OCR.
- A model original is named after what its covers print ("Modelo B"),
  else after its file; models are listed by name.
- The choices are kept per exam start page. A model chosen other than the
  one read stays amber («No es el leído») until pressed again: a misclick
  shows.

## Asignar estudiantes (with a Moodle table)

**The user:** checks the student proposed for each exam against the name
written on its cover; confirms doubtful ones or picks another with
"Asignar a…".

**Underneath:**
- Each card's cover top is rendered on demand (180 dpi), trimmed to the
  ink's width; the name zone is a zoom of it.
- An empty name zone (almost no dark pixels at 60 dpi) shows the whole top
  instead, in amber.
- Choosing a student who was on another exam takes them from it ("steal");
  that exam gets its likeliest free student if that's at least 40% likely
  (amber), else none (red). Nothing else changes.

## Limpieza de los PDF (with a cleaning option)

**The user:** decides which statement pages to remove for every exam at once
and which blank answer faces go; doubtful pages stay unless removed. A click
flips a page's switch; «Confirmar» keeps a doubtful page as its switch says;
«Mantener todas» / «Quitar todas» decide every page with something written
at once (the exceptions are then fixed by their own switches).

**Underneath:** the darkness measured in 2c; if the splits changed, every
page is re-scored for the new exams (seconds). Thumbnails have their
contrast stretched so faint pencil shows. The statement choices are kept for
the session: the next upload's statement pages of the same kind (the same
original page, or the cover's back without originals) start from them, with
a note «Como en el PDF anterior»; the cover's removal is asked every time.

## Revisar los problemas (splitting by problem asked for)

The upload's splitting scale has three levels: everything in one PDF (no
step), «Enunciado aparte» and «Enunciado y cada problema aparte». With
the statement apart nothing more is read (no "Leer los problemas" stage):
the printed pages are found as below, every other answer sheet goes to
«Respuestas» (`-respuestas.pdf`), and this screen (titled «Revisar el
enunciado y las respuestas») has no list and no row pills -- only a
sheet moved to the statement, or back, if the look got it wrong.

**The user:** checks each answer sheet's problem (blue pills on the top of
the page), drags a problem's pill from the exam's row onto a sheet to add
it (a × takes one off), or uses the card's «Asignar a…» box (one problem,
two on one sheet, «Enunciado», «Otras hojas»), confirms the amber ones,
sends statement pages to a problem (a test printed in the statement) and
can change the list. In exams with a problem missing, the backs show too:
one can take its own problem (the bonus on a back).

**Underneath:** for the current splits, each exam's fronts (odd pages from
its cover) are the statement's -- printed: matched to an original in 2c,
or without the originals alike across nearly every exam's start by the
whole-page look of 2a -- or answer sheets. Each answer sheet's readings
(the box crop of 2b', the box and the answer's first lines in 2a's text)
are evidence for each problem of the list, and a model of how problems
follow each other per exam (a sheet continues its problem or starts one
not seen yet) gives each sheet's probability per problem. Nothing read or
under 60%: no problem («Sin problema», to `-otros`); box and answer
disagreeing, or under 90%: amber. Choices are kept per page (fronts, backs,
statement sheets), across split edits. Nothing is read again, even when
the list changes.

## Exportar (the confirm step)

**The user:** arranges the download -- the levels (group, model, student;
with each exam split, section: the statement, each problem's file or the
answers, unused at first) as chips in folder order, some left in «Sin usar», a «›» switched on for
one ZIP per combination of the levels on its left -- and presses "Generar y
descargar ZIP". Afterwards, "Descargar el informe de lo exportado (.xlsx)"
gives the report, as a separate download; its «Cambios en la revisión»
says, exam by exam, what the user changed of Aurora's proposal (from the
record of decisions, `web/registro.py`).

**Underneath:**
- The tree and the notices before generating come from the server, from
  the very function that lays the export out (each exam's ZIP and path):
  it can't differ from what is made. Each ZIP keeps the whole path from the
  top. Files are `<ID>-<initials>.pdf` (numbered without names), in the
  student's Moodle folder when «Estudiante» is used. Splitting by problem,
  each one is then cut into a PDF per problem as the problems step left
  it, the problem at the end of the name (`-p3`, `-cuestion`,
  `-enunciado`, `-otros` for sheets without one or drafts), in the same
  folder; a sheet's back goes with it unless given its own, a sheet with
  two problems into both.
- Only now is anything written: each exam's pages are copied from the
  (joined) PDF, without the removed pages and with the turned ones upright,
  to its path; then each ZIP is zipped.
- Exams without a student (or, for Moodle, without an «ID en la tarea»)
  go to a separate "casos especiales" ZIP, named `00-…` so they sort first:
  the student's name, or the exam's first page in its own scanned file.
  It shows last in the tree, laid out by the same code as the export.
  Exams without a model go to "Sin modelo".
- Changing the arrangement after generating deletes the ZIPs made (they no
  longer match it).
- **The report** is recorded at the same time, from what was written: one
  row per exam (its number in the pile, the student, its pages in each
  scanned file, the pages removed, the model, how the student was assigned
  -- read, confirmed, still doubtful or chosen by hand --, and its ZIP and
  file; splitting by problem, a column per problem with its pages and
  «Sin revisar») and the students without an exam. The spreadsheet itself is only
  written when its link is pressed, and goes with the ZIPs.
- "Volver" or "Volver a la pantalla principal" delete what was generated.
  "Volver a la pantalla principal" is for the next group of the same exam:
  the scans and the assignment's table go (one per Moodle assignment); the
  course table, originals, model words, statement choices, name zone and
  the download's arrangement stay.

## When it ends

"Salir", or 90 minutes with no request from the page (an open page pings
the app every minute), deletes the temporary folder
with every uploaded file and output. If the app was killed instead, the next
start removes leftover folders older than two hours.
