# Aurora Exam Splitter — the mathematical model

Every measurement and decision Aurora makes, as formulas, with what each is
for. The code is the reference: each section names the module and the
constants (with their values) it uses; `docs/development/ARCHITECTURE.md` maps the
code. The measurements quoted were made on real exam stacks (the "test
stacks": from 6 to 349 exams), every page checked by eye.

## 0. The pipeline and where each model sits

| Stage | Question | Model | Module |
|---|---|---|---|
| Detection | Where does each exam start? | Covers by look: cosine similarity of ink fingerprints to reference covers (§2) | `cover_look.py`, `boundary_detector.py` |
| Detection | Is a cover upside down, or its sheet face-down? | The same fingerprints, of the page turned / of the page after each cover (§2.5, §2.6) | `boundary_detector.py` |
| Models | Which exam model (version) is each? | Words on the cover (§3.1), or the originals by image registration (§3.2) | `model_words.py`, `originals.py` |
| Names | Who wrote each exam? | CTC word spotting → log-likelihood ratios → Sinkhorn probabilities → Hungarian assignment (§4) | `ctc_scorer.py`, `name_reader.py` |
| Names | Which class group? | A bounded likelihood term from the written group letter (§4.6) | `name_reader.py` |
| Review | What happens when the user corrects one exam? | "Steal, don't cascade" with a thresholded refill (§5) | `split_plan.py` |
| Cleaning | Is a page blank? | Marks beyond a per-kind printed template, aligned tile by tile (§6) | `blank_pages.py` |
| Review | Is an exam's length unusual? | Ratio to the median (§7) | `split_plan.py` |
| Problems (asked for) | Which problem does each answer sheet hold? | Readings as evidence, a block model per exam, forward-backward (§8) | `problems.py` |

**Notation.** Pages are 0-indexed; exams start only on even indices (odd
physical pages, double-sided scans). $`\mathcal{P}`$ is the set of candidate
pages $`\{0, 2, 4, \dots\}`$. $`\lVert\cdot\rVert`$ is the Euclidean norm,
$`\bar{x}`$ the mean of a vector's entries, $`\mathrm{med}`$ the
coordinate-wise median. A page's **darkness** at a pixel is
$`d = 255 - \text{grey}`$ (0–255).

---

## 1. Page representations

### 1.1 Darkness (cleaning and originals)

For an RGB pixel with grey value $`g = (R+G+B)/3`$ and saturation
$`\sigma = \max(R,G,B) - \min(R,G,B)`$:

```math
d = \begin{cases} 0 & \text{if } \sigma \ge 40 \text{ and } g \ge 160 \quad\text{(light coloured print, e.g. a sheet's grid: not ink)}\\ 255 - g & \text{otherwise} \end{cases}
```

Rendered at 60 dpi, leaving out 1.5 % of the page on every side (scanner
edges; 4 % on answer-sheet fronts, whose top is the printed header). *Purpose:* faint pencil counts as ink; the answer sheets' light
coloured grid doesn't. (`blank_pages.darkness`)

### 1.2 The look of a page (fingerprint)

For the whole page (detection: $`h = 1`$, rendered grey at 50 dpi) or a band
covering a fraction $`h`$ of its height, with pixels averaged over the colour
channels into grey $`g`$:

1. Ink: $`t = 1 - g/255 \in [0,1]`$.
2. Area-resize $`t`$ to a grid of $`40`$ columns $`\times`$ $`\max(8, \mathrm{round}(56h))`$ rows (≈ A4 proportions over the whole page).
3. A $`3\times3`$ Gaussian blur, flattened into a vector $`v`$.
4. Centred and normalised:

```math
f = \frac{v - \bar{v}}{\lVert v - \bar{v} \rVert} \qquad (f = 0 \text{ if } \lVert v - \bar{v}\rVert \le 10^{-6})
```

The similarity of two looks is then the **cosine**, a dot product:
$`\mathrm{sim}(f_1, f_2) = f_1 \cdot f_2 \in [-1, 1]`$.

*Purpose:* the coarse grid keeps the printed layout (title, boxes, logo,
the statement's text) and absorbs scan shifts and handwriting detail. The
whole page, not just the header OCR reads: a statement of two sheets may
print the cover's header on its third page too, and by the header alone
that page looks like a cover (0.88–0.92); by the whole page, 0.59 at most.
(`cover_look.fingerprint`, `GRID_WIDTH = 40`, `GRID_HEIGHT_PER_PAGE = 56`;
`boundary_detector.LOOK_DPI = 50`)

### 1.3 Whole-page ink grid (originals, statement pages)

The darkness thresholded at print ($`d > 60`$), area-resized to
$`24 \times 34`$ cells (≈ 8.5 mm), centred and normalised as above.
*Purpose:* a cheap screen of whole-page layouts. (`originals._grid`,
`blank_pages._ink_grid`)

---

## 2. Where exams start: covers by look

### 2.1 Reference covers (anchors)

A set of anchor looks $`A = \{a_1, \dots, a_K\}`$:

- **Without originals:** $`A = \{f_0\}`$, page 1's look (the scan must start
  with a cover).
- **With originals:** for each original $`o`$, with $`\phi_o`$ its first page's
  fingerprint, and $`f_p^{\uparrow}`$, $`f_p^{\downarrow}`$ page $`p`$'s look as
  scanned and turned 180°:

```math
m_o = \arg\max_p \max\!\left(f_p^{\uparrow}\cdot\phi_o,\; f_p^{\downarrow}\cdot\phi_o\right)
```

  The original counts only if that maximum is $`\ge 0.55`$
  (`ORIGINAL_MATCH`); its anchor is the *scanned* page $`m_o`$ (as it reads
  upright), not the clean original: scans resemble scans (covers 0.91+
  against a scanned anchor, 0.78–0.94 against the original itself, every
  other page at most 0.55). The scan then needn't start with a cover.
- **Formula-sheet guard:** with $`L_o = \{p : \max(f_p^{\uparrow}\cdot a_o, f_p^{\downarrow}\cdot a_o) \ge 0.75\}`$
  an original's lookalikes and $`L^{\star}`$ those of the original with the most,
  an original is dropped when it is a **loose sheet**: at most 2 pages, at
  most one lookalike inside each exam of $`L^{\star}`$, and lookalikes in at least
  80 % of those exams (`boundary_detector._loose_sheet`,
  `LOOSE_SHEET_SHARE`) -- unless its first page's header band (§1.2, the top
  30 %) looks like the main original's, $`\ge 0.5`$: exam models share a
  template (0.76–1.00 between exam originals, formula sheets 0.08 at most),
  and a second exam's covers, interleaved with the first's, sit one inside
  each of its exams too (`SAME_TEMPLATE`).

### 2.2 Similarity and the splits

Each candidate page's similarity to the covers:

```math
s(p) = \max_{a \in A} f_p \cdot a
```

The splits:

```math
\text{Covers} = \{p \in \mathcal{P} : s(p) \ge \tau_c\} \;\cup\; \{0 \text{ if the reference is page 1}\}, \qquad \tau_c = 0.75
```

*Measured:* on the test stacks covers score 0.91–1.00, a statement's later
page that prints the cover's header at most 0.59, every other odd page at
most 0.41; $`\tau_c`$ sits in the gap. (`cover_look.covers`, `COVER`)

### 2.3 Consensus: the median cover as reference

One cover with writing on it shouldn't set the bar for the rest. After a
first pass, every cover found is attached to its nearest anchor,
$`k(p) = \arg\max_k f_p\cdot a_k`$, and each anchor with at least 3 covers
is replaced by their median look:

```math
a_k \leftarrow \frac{\mathrm{med}\{f_p : k(p) = k\} - \overline{\mathrm{med}}}{\lVert \cdot \rVert}
```

$`s(p)`$ and the covers are recomputed; done twice. Every split edit in the
review recomputes it from the splits as they are then. *Measured (a
31-exam test stack):* with page 1 alone, 4 real covers were doubtful (lowest 0.80); with
the median, none (lowest 0.91). (`cover_look.consensus`,
`CONSENSUS_MIN_COVERS = 3`)

### 2.4 The second opinion on the splits screen

```math
\text{kind}(p) = \begin{cases} \text{"portada"} & s(p) \ge 0.85 \\ \text{"dudosa"} & 0.60 \le s(p) < 0.85 \\ \text{"no"} & s(p) < 0.60 \end{cases}
```

A split of kind "no", a non-split of kind "portada", or any "dudosa" page is
shown amber. (`cover_look.kind`, `SURELY_COVER`, `SURELY_NOT_COVER`)

### 2.5 Covers scanned upside down

$`b_p`$: the fingerprint of page $`p`$ turned 180° (the same render). The
page is turned before OCR when

```math
\max_{a\in A} b_p\cdot a \ge 0.75 \quad\text{and}\quad \max_{a\in A} b_p\cdot a > \max_{a\in A} f_p\cdot a .
```

*Measured:* pages as scanned at most 0.33, covers turned at least 0.99.

### 2.6 Statements fed face-down

A face-down statement puts its cover on an even page, where no exam can
start. With $`K`$ the covers found and $`r_k`$ the look of the page after each
(the cover's back, as scanned), the backs' reference is

```math
R = \frac{\mathrm{med}_k\, r_k}{\lVert\cdot\rVert} \quad\text{if}\quad \mathrm{med}_k (r_k \cdot R) \ge 0.75 \quad(\text{else none: the backs don't share a look}).
```

A non-cover odd page $`p`$ is swapped with $`p+1`$ when it looks like a back
($`R`$ undefined, or $`f_p\cdot R \ge 0.75`$) **and** page $`p+1`$ looks like a
cover ($`\max_a f_{p+1}\cdot a \ge 0.75`$). Face-down *and* upside down: the
same with the pages turned; both pages are then also turned.
*Measured (a 349-exam test stack):* exactly its 7 face-down statements.

### 2.7 A model whose covers look different (model words)

When the user gives words that tell the models apart (§3.1), each word $`w`$
may add an anchor. With $`P_w`$ the odd pages whose text contains $`w`$ and
that aren't covers yet:

```math
m_w = \frac{\mathrm{med}_{p \in P_w}\, f_p - \overline{\mathrm{med}}}{\lVert\cdot\rVert}, \qquad G_w = \{p \in P_w : f_p\cdot m_w \ge 0.75\}
```

$`m_w`$ is added to $`A`$ unless some page of $`G_w`$ would sit on a sheet next
to another cover (sorted covers $`\cup\, G_w`$ with a gap $`\le 2`$ pages
involving $`G_w`$): covers are never on consecutive sheets, so such a group
is answer sheets carrying the word. Then §2.2–2.3 again.
(`RapidOcrBoundaryDetector._anchors_from_words`)

---

## 3. Exam models

### 3.1 From the words on the cover

Text is normalised to tokens: accents removed, upper case, maximal runs of
`[A-Z0-9]`. A word or phrase $`w`$ (its token sequence) **occurs** on a cover
when the sequence appears contiguously in one of its OCR lines (whole
words). With $`C`$ the covers and $`\sigma_w = |\{c \in C : w \text{ occurs on } c\}| / |C|`$:

- **Label** if $`\sigma_w \ge 0.8`$: a cover's model is $`w`$ followed by the
  token after it ("EXAMEN" → "EXAMEN FINAL").
- **Name** if $`\sigma_w < 0.8`$: a cover's model is $`w`$ itself.
- **Without words:** the built-in labels MODELO, TIPO, VERSION, VARIANTE,
  with the next token required to be a single letter or a number of one
  or two digits.
- A label-derived model counts only if it occurs on **at least 2 covers**
  (a "B" misread once as "8" is not a model).
- Per cover, the distinct candidate models $`M_c`$: the model is the single
  element if $`|M_c| = 1`$, else **unread** (none, or two).
- **A single name and no label:** a cover whose text was read but has no
  candidate is **«Otro»**.
- If fewer than 2 distinct models result, there are **no models**.

*Measured:* a 6-exam test stack (covers print "… Modelo B/A"), with no originals:
4 B and 2 A, as its originals say. (`model_words.read_models`,
`LABEL_SHARE = 0.8`)

### 3.2 From the originals: page matching

Each scanned page (darkness, 60 dpi) is matched to the original page it was
printed from, in two stages:

**Screen.** For every original page (as is and turned 180°), the cosine of
their ink grids (§1.3); only those $`\ge 0.4`$ go on (`SCREEN`). *Measured:*
real matches 0.49+, others 0.48 at most.

**Comparison** (at half resolution, 30 dpi). The original is registered onto
the page by an affine map $`T`$, maximising the enhanced correlation
coefficient (ECC) between Gaussian-blurred images, coarse to fine (¼ size,
$`\sigma = 1.5`$; then full, $`\sigma = 2`$), starting from the identity — and,
if that falls short, from the map sending the original's ink bounding box
onto the page's with one scale $`s = \sqrt{\text{area ratio}} \in [0.8, 1.2]`$.
With $`I`$ the page's ink ($`d > 60`$), $`O`$ the registered print, $`\oplus`$
dilation by a $`3\times3`$ square:

```math
\text{coverage} = \frac{|(I \oplus 3) \cap O|}{|O|}, \qquad \text{unexplained} = 1 - \frac{|I \cap (O \oplus 3)|}{|I|}
```

A match needs coverage $`\ge 0.6`$ (`COVERAGE`; real matches 0.94+, others
under 0.45). Among matches the best has the highest

```math
\text{score} = \text{coverage} - \text{unexplained}
```

(the handwriting is the same for every candidate, so the difference is the
print: this tells two models of one exam apart). Originals within 0.01 of
the best are copies of the same print (`SAME_PRINT`).

**An exam's model** is the original its cover matched (page 1 of it); an
original is a **model** if some cover matched its first page.

### 3.3 Which source decides

- **Two model originals or more:** the originals decide; the cover's words
  confirm. For each model $`m`$, its usual word reading $`h_m`$ is the mode over
  its covers; a cover whose word reading differs from $`h_m`$ is **doubtful**.
  The same mode names the model: original $`m`$ is shown as $`h_m`$ ("Modelo
  B") when it exists, isn't «Otro» and no other original takes it, else as
  its file name (`web.modelos.nombres_de_originales`).
- **Else:** the words (§3.1).
- Models are listed by name, numbers by value, «Otro» last
  (`model_words.orden_modelo`).
- The models step's choices override both. An unread model is doubtful until
  chosen; a chosen model $`\ne`$ the one read is doubtful too, until chosen
  again (a misclick shows). (`web.modelos.lecturas_de_modelo`)

---

## 4. Who wrote each exam: reading names

### 4.1 Separating handwriting from the printed template

Per page kind (covers; answer sheets), with $`N`$ exams and counting **per
exam** (a student's name repeats on their own sheets; the template repeats
across exams), a word is printed if it appears in at least
$`\max(2, 0.25N)`$ exams, and a whole line (spaces removed) is printed if
lines at least 80 % similar (rapidfuzz ratio) appear in that many exams.
A line is **handwriting** if it has at least 3 letters, letters are at least
60 % of its non-space characters, it isn't a printed line, and at least 3
letters remain once printed words (also those glued to its start or end,
"nombreyapellidoslouis" → "louis") are removed.
(`template_words`, `template_lines`, `handwriting`; `TEMPLATE_SHARE = 0.25`,
`TEMPLATE_LINE_SIMILARITY = 80`)

The template is learned on the detected splits and kept through split
edits until more than 10 % of the splits differ from those
(`TEMPLATE_RELEARN_SHARE = 0.1`): what's printed doesn't change when one
split moves, and the line comparison is quadratic in the number of
printed lines. Pages that change kind (cover ↔ sheet) are separated again
with the other template.

**Name parts:** a candidate's name, accents removed, lower case, split into
words of at least 3 letters (all of them if none is that long).

### 4.2 CTC word spotting: a name part against a handwriting line

The recogniser (PP-OCRv5 Latin, run on the line's crop, 48 px high) gives
per frame $`t = 1..T`$ a probability $`\pi_t(k)`$ over its classes, class 0
being the CTC blank. Letters are case- and accent-insensitive:

```math
\ell_t(x) = \sum_{k \,:\, \mathrm{base}(k) = x} \pi_t(k) \quad (x \in \texttt{a..z}), \qquad \beta_t = \pi_t(0), \qquad \mu_t = \max_k \pi_t(k)
```

**Free reading:** $`F = \sum_t \log \mu_t`$ (the best unconstrained path).

**Constrained reading** of a part $`x_1 \dots x_n`$: the best path that reads
*anything*, then the part, then *anything*. "Anything" frames contribute
$`\log\mu_t`$; the part follows the standard CTC topology over the states
$`\text{blank}, x_1, \text{blank}, x_2, \dots, x_n, \text{blank}`$ (a state may
repeat, advance by one, or skip a blank between two **different** letters),
emitting $`\log \ell_t(x_i)`$ or $`\log\beta_t`$. By Viterbi:

```math
V = \max_{\text{paths}} \sum_t \log(\text{emission}_t)
```

**The score** is the per-letter likelihood ratio, as 0–100:

```math
\mathrm{score}(\text{line}, \text{part}) = 100\, \exp\!\left(\frac{V - F}{n}\right) \in (0, 100]
```

100 means the free reading already contains the part. *Purpose:* it uses
the recogniser's uncertainty instead of its single best string, so a name
the OCR "half-reads" still scores. (`ctc_scorer._spot`)

### 4.3 From scores to log-likelihood ratios

For exam $`e`$ (pages $`p \in e`$, its cover $`p_0`$) and part $`k`$: each page's
best line, $`s_{p,k} = \max_{\text{lines of } p}\, \mathrm{score}`$. Each
becomes a log-likelihood ratio (right student vs. anyone) from a table over
5-point bins:

```math
\lambda(s) = \text{TABLE}\big[\min(\lfloor s/5 \rfloor, 19)\big], \qquad \text{TABLE} = \begin{cases} \text{LLR\_COVER} & p = p_0 \\ \text{LLR\_SHEET} & \text{otherwise}\end{cases}
```

On a page, summed over the candidate's parts:
$`\ell_{p,c} = \sum_{k \in \text{parts}(c)} \lambda_p(s_{p,k})`$. The cover
counts as it is; an **answer sheet either shows the student's name readably
or not** (not written there, or too small or faint to read), with
$`\rho = 0.5`$ (`SHEET_SHOWS_NAME`), so its evidence is a mixture:

```math
L_{e,c} = \ell_{p_0,c} + \sum_{p \in e,\, p \ne p_0} \log\big(\rho\, e^{\ell_{p,c}} + 1 - \rho\big)
```

A sheet where nothing is readable then weighs about $`\log(1-\rho)`$ for
every candidate. Summing each missing part's ratio instead charged a name
once per part on every such sheet: in a long exam with tiny writing, a
four-part name read on the cover lost to a two-part one read nowhere. Any
$`\rho`$ from 0.3 to 0.7 gives the same picks on the test stacks; 0.9 adds
amber.

The tables were learned **without labels** (EM) on four test stacks'
readings; they depend on the recogniser, not on the exam template.
For instance $`\text{LLR\_COVER}`$ goes from $`-1.13`$ (score 0–4) to $`+3.17`$
(95–100). (`name_reader._loglik`, `LLR_COVER`, `LLR_SHEET`)

*For ranking only* (before probabilities exist), an exam's raw score for
$`c`$ weights parts by length, $`w_{c,k} = |k| / \sum_{k' \in c}|k'|`$:
$`\mathrm{raw}_{e,c} = \sum_k w_{c,k} \max_{p\in e} s_{p,k}`$.

### 4.4 Probabilities: Sinkhorn with an "absent" row

With $`n`$ exams and $`m \ge n`$ candidates, each exam is exactly one
candidate and each candidate at most one exam; the $`m-n`$ who didn't sit it
go to an **absent** row holding neutral evidence. With $`\beta = 2.5`$
(`PROBABILITY_SCALE`: pages and parts aren't independent evidence):

```math
K = \begin{pmatrix} e^{\beta L} \\ \mathbf{1}^\top \end{pmatrix} \in \mathbb{R}^{(n+1)\times m}, \qquad \text{row masses } r = (1, \dots, 1, \; m-n), \qquad \text{column masses } 1
```

Sinkhorn scaling finds $`u, v`$ (200 iterations, alternately
$`u = r \oslash (K v)`$ and $`v = \mathbf{1} \oslash (K^\top u)`$; each row of
$`\beta L`$ is first shifted by its maximum, which $`u`$ absorbs, so $`K \le 1`$
and nothing overflows) such that
$`P = \mathrm{diag}(u)\, K\, \mathrm{diag}(v)`$ has those row and
column sums. $`P_{e,c}`$ for the first $`n`$ rows is **the probability that
exam $`e`$ is candidate $`c`$**. (`name_reader.sinkhorn`)

### 4.5 The assignment and the doubt

The proposal is the likeliest assignment overall, each student once, by the
Hungarian algorithm (shortest augmenting paths, $`O(n^2 m)`$):

```math
\pi^{\star} = \arg\max_{\pi \text{ injective}} \sum_e \log P_{e,\pi(e)}
```

A pick is **doubtful** (amber, "Confirmar") when

```math
P_{e,\pi^{\star}(e)} < 0.9 \quad (\texttt{DOUBTFUL\_PROBABILITY}) \qquad \text{or} \qquad \pi^{\star}(e) \ne \arg\max_c L_{e,c}
```

or the exam got no one, or (with the course table) the group written on it
clearly isn't the pick's (§4.6). The second condition catches a pick made **by
elimination**: the exam's own evidence prefers a student taken by another
exam, and the pick is the best one left -- likely once everyone else is
taken, but not what its pages say ($`L`$ here includes the group term of
§4.6). Suggestions are the three highest $`P_{e,\cdot}`$.
*Measured:* 110/112 right on four test stacks; every wrong pick
doubtful; every pick $`\ge 0.9`$ right. On nine stacks (420 exams, a
254-exam course among them): every wrong pick doubtful; the sheet mixture
and the elimination rule together add 8 doubtful picks that were right
(and 2 on a stack with no truth),
and turn a wrong sure pick (a tiny, faint name, given to a student who
hadn't handed an exam in) into the right one. (`hungarian_max`)

### 4.6 The written class group (with Moodle's course table)

Let $`\mathcal{G}`$ be the groups' letters (at least 2; "GRADO-1-C - Anual" →
C). On each page with a printed "Grupo" label, the OCR's own reading of
the field -- the label's line after the label, and any piece just to its
right on the same row -- gives the page's letter $`w_p`$: its first piece
that is one of $`\mathcal{G}`$ on its own, after a year digit ("2ºC",
"1E", "2C GFIS"; any case or accent; a lone "6" or "8" read for G or B),
else nothing. Each page's reading is right but for
$`\eta = 0.25`$; the pages read multiply, letters alike a priori:

```math
q_e(w) \propto \prod_{p \in e,\ w_p\ \text{read}} \begin{cases} 1-\eta & w_p = w \\ \eta / (|\mathcal{G}|-1) & w_p \ne w \end{cases}
```

$`\eta`$ is well above the measured per-page error (4 % of 1135 pages on a
254-exam test stack) because the errors aren't independent: one hand's G
read as C on two of its three pages. Students write the wrong letter
with probability $`\varepsilon = 0.05`$:

```math
P(w \mid g) = \begin{cases} 1-\varepsilon & w = g \\ \varepsilon / (|\mathcal{G}|-1) & w \ne g \end{cases}, \qquad P(q_e \mid g) = \sum_w q_e(w)\, P(w \mid g)
```

The term for candidate $`c`$ in group $`g_c`$ (groups equally likely a priori):

```math
\gamma_{e,c} = \log \frac{P(q_e \mid g_c)}{\frac{1}{|\mathcal{G}|}\sum_g P(q_e \mid g)}
```

It is **bounded** (it can't exceed $`\log\frac{1-\varepsilon}{\varepsilon/(|\mathcal G|-1)}`$),
it is **never a filter**, and it is zero where there's nothing to compare
(no letter read, or a candidate without a group). It is added to the names'
evidence as $`L_{e,c} + \gamma_{e,c}/\beta`$, so after the scale $`\beta`$ it
enters in nats, as read. (`written_group`, `group_term`,
`GROUP_PAGE_ERROR`, `GROUP_WRITING_ERROR`)

A pick is also **doubtful** when the group is written clearly and isn't
its student's:

```math
\max_w q_e(w) \ge 0.9 \quad (\texttt{GROUP\_CONTRADICTION}) \qquad \text{and} \qquad \arg\max_w q_e(w) \ne g_{\pi^{\star}(e)}
```

-- a second check besides the names: a student may have got their group
wrong, but so may the names. *Measured (the 254-exam stack, 7 groups):*
the letter read right on 234 exams, wrong on 7 (none at 0.9 or more),
nothing on 13; the check turns one right pick doubtful. The exam whose
tiny name an older model gave, sure, to a student who hadn't handed in
reads F at 0.999, and every such student was in another group. Scoring
each letter in a crop after the label instead (as the names are, §4.2)
read 32 exams wrong, most of them at 0.9 or more: the crop, cut in
proportion to the label's characters, clipped the handwritten letter (G
scored as C, F as E), and a G read "6" counted for nothing -- the same
check then turned 23 right picks doubtful.

### 4.7 The name zone (display only)

From the confident picks ($`P \ge 0.9`$), each name part's best-matching cover
line (rapidfuzz partial ratio $`\ge 65`$) gives a box; with at least 3 boxes,
the zone is their 10 % quantile (left, top) to 90 % quantile (right,
bottom), widened by margins (3 %, 1.5 %, 8 %, 1.5 % of the page). With the
course table, the same quantiles of the "Grupo" fields' boxes widen it so
the group is in the zoom too. It only pre-draws the assign screen's zoom;
matching reads the whole band.

**What the card frames** (display only): on the page shown, for the
assigned student, each name part's best handwriting line when its score is
at least 50 (`NAME_BOX_SCORE`: real matches scored 45 and up on three test
stacks, junk 25 and below), and the "Grupo" label with the short piece (at most
6 characters) written right after it (`group_display_box`).

A zone is **empty** on an exam when the share of pixels darker than 160
(grey, 60 dpi) inside it is below $`0.001`$ (`BLANK_INK_FRACTION`): the
faintest real name was 0.0026, so this only catches practically empty
zones.

---

## 5. Corrections: steal, don't cascade

Assigning student $`c`$ to exam $`e`$ by hand:

1. If $`c`$ held another exam $`e'`$, $`e'`$ loses $`c`$ — **only $`e'`$ changes**
   (never a cascade).
2. $`e'`$ is refilled with its likeliest free candidate
   $`c' = \arg\max_{c'' \text{ free}} P_{e',c''}`$, but only if
   $`P_{e',c'} \ge 0.4`$ (`REFILL_MIN_PROBABILITY`); else it stays empty (red).
3. $`e'`$ is doubtful unless $`c'`$ is the student the proposal gave it with
   confidence (undoing a swap leaves nothing amber).
4. $`e`$ stops being doubtful.

*Why a review of only the flagged exams is enough in practice:* a hidden
error (wrong but confident) is usually the end of a **displacement chain**
— exam A took B's student, B took C's, … Fixing a flagged exam takes its
student back from the exam holding it, which then turns amber in turn, so
the chain surfaces link by link. Simulated on the 349-exam test stack (fix every amber or
red exam until none is left): no exam wrong at the end. (`SplitPlan.set_assignment`)

Editing the splits recomputes the whole proposal (§4.3–4.5); the user's picks of exams whose pages don't change stay fixed, and an exam they take a student from is refilled as above, for
the new exams.

---

## 6. Blank pages

### 6.1 Page kinds

By position within each exam: cover, cover's back, then answer sheets
alternating front/back. Answer sheets are then re-typed **by print** when
the fronts carry a printed header: the fronts' top 15 % bands are
median-averaged into a header template $`H`$ (aligned twice, §6.2), its print
$`I_H = \{H > 60\}`$; a page's header coverage is

```math
\kappa = \frac{|(\text{its aligned band's ink} \oplus 3) \cap I_H|}{|I_H|}
```

A sheet page is a **front** if $`\kappa \ge 0.8`$ (fronts 0.95–1.00, backs
at most 0.67). It is a front **upside down** if its bottom band, turned,
has $`\kappa \ge 0.8`$ and more than its top. With the originals, every page
matched to an original page (§3.2) gets that page's own kind instead;
without them, the statement's fronts found by look (§8.4) get a kind per
position. The unmatched back of a statement front (the blank back of the
statement's last sheet, a page the original doesn't have) gets a
statement kind of its own, «reverse of» that page.

### 6.2 Template and alignment

For one kind with at least 3 pages, the template is the pixel-wise median
of their darkness, re-computed twice after aligning every page to it
(normalised cross-correlation, shifts up to 12 px = 5 mm at 60 dpi):

```math
\Theta = \mathrm{med}_p\, \mathrm{align}(D_p, \Theta)
```

(With fewer pages the template is empty: print then counts as marks, so the
page is never proposed.)

### 6.3 Marks and the score

Each page is aligned to $`\Theta`$ **tile by tile** (4 rows × 3 columns,
each its own shift: small rotations and scale become local shifts), giving
the residual $`\Delta = D - \Theta`$. The **free area** is everything away
from print:

```math
\Phi = \neg\big(\{\Theta > 60\} \oplus 9\big)
```

(a 9 px dilation: next to print, what alignment leaves over is noise). The
page's score is its marked share of the free area:

```math
\text{score}(p) = \frac{|\{\Delta > 40\} \cap \Phi|}{|\Phi|}
```

The page is never blurred: at 60 dpi a pen stroke is a pixel or two wide.

### 6.4 Classes and what is proposed

```math
\text{class}(p) = \begin{cases} \text{blank} & \text{score} < 0.00015 \\ \text{doubtful} & 0.00015 \le \text{score} < 0.003 \\ \text{written} & \text{score} \ge 0.003 \end{cases}
```

Blank pages are **proposed for removal**; doubtful ones are **kept unless
the user removes them**; written ones aren't shown. The asymmetry is
deliberate: removing a page with an answer loses it, keeping a blank one
costs nothing. A statement page kind (e.g. the cover's back) is suggested
for removal unless more than half its pages have marks (doubtful or
written): then it looks like an answer page.
(`BLANK_SCORE`, `WRITTEN_SCORE`, `STATEMENT_MARKED_SHARE`)

### 6.5 Printed cover backs upside down

When the cover backs are printed (their median share of $`d>60`$ pixels is
at least 1 %) and there are at least 3: their ink grids' median is the
template $`\Theta_g`$; a back is upside down if its turned grid's cosine with
$`\Theta_g`$ is $`\ge 0.6`$ and higher than as scanned. *Measured:* 0.86+ as
scanned, 0.08 at most turned.

---

## 7. Exams of unusual length

With $`\tilde n`$ the median page count of the exams, an exam of $`n`$ pages is
flagged when

```math
n \ge 2\tilde n \quad\text{or}\quad n \le \tilde n / 2
```

— the signature of a missed split (two exams merged) or a spurious one.
(`split_plan._OUTLIER_RATIO = 2`)

---

## 8. Which problem each answer sheet holds

Only when splitting by problem is asked for. The candidates are the list's
items $`\mathcal{I} = (i_1, \dots, i_n)`$ in their expected order (the
problems the user gave, 1 to 5 and a bonus, say, or $`1..N`$ with $`N`$ the largest number read in the
box in at least two exams). Each answer-sheet front (an odd page after the
statement) is read; its back follows it.

### 8.1 The readings and their evidence

Four readings per front, each a list item or nothing:

- $`c`$, **the box from its own crop**: the handwriting right of the
  printed «Problema:» (dark or coloured ink, marks at least 12 % of the
  crop's height; the box's long printed lines removed), cropped tight and
  recognised. Each frame's probabilities are regrouped into the symbols'
  own space -- blank, each digit with the characters a handwritten one is
  read as ($`4 \leftarrow \{4, u, h, y, q, +\}`$...), each letter with its
  cases and accents, anything else -- and normalised. Then **each list
  item is scored against the whole crop**, like a name against a line but
  anchored: its best CTC path (blanks around and between its symbols,
  nothing else) against the free best path, per symbol,
  $`c_i = 100\, e^{(\log P_{\text{item } i} - \log P_{\text{free}})/|i|} \in [0, 100]`$.
  Anchored, because spotting an item anywhere let one vertical stroke make
  a «1». The crop counts as *read* when its best item scores at least 80
  and 10 above the next.
- $`f`$, **the box as the free OCR read it**: a list word (a token alike
  at least 0.7 by sequence matching, whole or as its start or end) or a
  digit in the label's line or right of it.
- $`s`$, **the answer's first line as a marker**, from the left margin:
  «Problema 3», «Ejercicio 2», «3)», «③», a list word; never «Tema N».
  *Explicit* when a word or «Problema/Ejercicio N».
- $`l`$, **the first three lines read loosely** (a leading digit or word).

A problem with several names («bonus» or «extra») is read under each:
its crop score is the best of its names', $`c_i = \max_{w \in W_i} c_w`$,
and any of its names read by $`f`$, $`s`$ or $`l`$ reads it. Problems
joined in one file are still read one by one; only the export joins them.

The log-evidence for item $`i`$ on front $`t`$:

```math
e_t(i) = 4\,\frac{c_i - \max_j c_j}{100} + 4\,[f = i] + 3.5\,[s = i] + 1.5\,[l = i]
```

(`problems.evidence`, `WEIGHTS`; fitted on the test stacks, each held out
in turn.)

### 8.2 The block model

Students answer each problem on its own sheets, in any order. The hidden
state at front $`t`$ is $`(a_t, S_t)`$: its problem and the problems seen
so far in the exam. From one front to the next:

```math
P\big((a,S) \to (b,S')\big) = \begin{cases} 0.35 & b = a \text{ (it continues)} \\ 0.57 & b \notin S,\ b \text{ the next unseen item after } a \\ 0.06/(k-1) & b \notin S \text{ otherwise } (k \text{ unseen items}) \\ 0.02 & b \in S,\ b \ne a \text{ (one comes back)} \end{cases}
```

with $`S' = S \cup \{b\}`$; the first front starts on $`i_1`$ with 0.57,
on any other with 0.06. Forward-backward over these states, with
$`e_t`$ as the emission, gives each front's probability per item
$`P(a_t = i \mid e_{1..T})`$ (states 12 nats under a front's best are
dropped). A "continue" of 0.25 fitted better on two stacks but made the
third's continuation sheets confidently wrong. (`problems.posteriors`,
`CONTINUE`, `NEXT_NEW`, `OTHER_NEW`, `BACK`)

### 8.3 Sure or a look

A front's problem is $`\arg\max_i P(a_t = i)`$ (`problems.doubt`):
- **no problem at all** («Sin problema»: its pages go to the `-otros` file)
  when nothing was read on it (no ink in the box, nothing in the text) or
  $`\max_i P(a_t = i) < 0.6`$ (`GUESS_MIN`): there, the guesses were right
  36 % of the time (from 0.6, 72 %; with nothing read, 1 in 8);
- a look when the box ($`c`$ read, else $`f`$) and $`s`$ read different
  items (unless that's two problems, below), or under 0.9 (`SURE`);
- sure otherwise. *Measured* (three stacks, 397 fronts labelled by eye):
  297 sure, none wrong; 25 % to look at, depending mostly on whether the
  students fill the box.

**Two problems on one sheet** (`problems.two_problems`): the box reads
$`b`$ and an explicit $`s \ne b`$ -- the short one answered at the top of
the other's sheet. The sheet goes to both; the next sheet continues the
last.

### 8.4 The statement's pages without the originals

With $`(u_k^{(j)}, d_k^{(j)})`$ the whole-page looks (§1.2) of exam
$`k`$'s $`j`$-th front, upright and turned: position $`j`$ is the
statement's while at least 80 % of the exams still in line have

```math
\max\big(u_k^{(j)}\cdot m_j,\ d_k^{(j)}\cdot m_j\big) \ge 0.85, \qquad m_j = \frac{\mathrm{med}_k\, (\text{each front the way up nearer the first exam's}) - \overline{\mathrm{med}}}{\lVert\cdot\rVert}
```

An exam out of line at $`j`$ stops there. On the test stacks: exactly the
pages the originals' print gives, wherever the statement is at the exam's
start. Exams are compared within each model (§5, as the models screen
leaves them: two models' statements differ), so the cleaning and the
problems screen use the same statement pages. (`problems.statement_fronts`,
`pipeline.enunciado_por_aspecto`)

## 9. Constants at a glance

| Constant | Value | Where | Role |
|---|---|---|---|
| Detection band | top 30 %, 200 dpi | `web/pipeline.py` | covers' look, and the text for names and models |
| `COVER` | 0.75 | `cover_look` | a page from here up is a cover |
| `SURELY_COVER` / `SURELY_NOT_COVER` | 0.85 / 0.60 | `cover_look` | doubtful band on the splits screen |
| `ORIGINAL_MATCH` | 0.55 | `cover_look` | an original's first page found in the scan |
| `CONSENSUS_MIN_COVERS` | 3 | `cover_look` | covers needed for the median reference |
| `LOOK_DPI` | 50 | `boundary_detector` | the whole page rendered for its look |
| `SAME_TEMPLATE` | 0.5 | `boundary_detector` | two originals' headers alike: both exam models |
| `LOOSE_SHEET_SHARE` | 0.8 | `boundary_detector` | formula sheet among the originals |
| `WEIGHTS` | 4, 4, 3.5, 1.5 | `problems` | evidence from the box crop (each item's score against the best), the free box, the strict and the loose answer start |
| `CROP_READ` / `CROP_MARGIN` | 80 / 10 | `problems` | the box crop counts as read |
| `INK_MIN_HEIGHT` | 0.12 | `problems` | a mark in the box crop counts as handwriting |
| `GUESS_MIN` | 0.6 | `problems` | under it, no problem proposed («Sin problema») |
| `CONTINUE` / `NEXT_NEW` / `OTHER_NEW` / `BACK` | 0.35 / 0.57 / 0.06 / 0.02 | `problems` | how problems follow each other |
| `SURE` | 0.9 | `problems` | a sheet's problem without a look |
| `STATEMENT_SIMILARITY` / `STATEMENT_SHARE` | 0.85 / 0.8 | `problems` | the statement's pages by look |
| `LABEL_SHARE` | 0.8 | `model_words` | a word on this share of covers is a label |
| `SCREEN` / `COVERAGE` / `SAME_PRINT` | 0.4 / 0.6 / 0.01 | `originals` | page matching |
| `TEMPLATE_SHARE` | 0.25 | `name_reader` | printed if in this share of exams |
| `PROBABILITY_SCALE` $`\beta`$ | 2.5 | `name_reader` | sharpens summed evidence |
| `DOUBTFUL_PROBABILITY` | 0.9 | `name_reader` | a pick below is doubtful |
| `SHEET_SHOWS_NAME` $`\rho`$ | 0.5 | `name_reader` | an answer sheet shows a readable name |
| `GROUP_PAGE_ERROR` / `GROUP_WRITING_ERROR` | 0.25 / 0.05 | `name_reader` | a page's group read wrong / written wrong |
| `GROUP_CONTRADICTION` | 0.9 | `name_reader` | a group written this clearly, not the pick's: doubtful |
| `REFILL_MIN_PROBABILITY` | 0.4 | `split_plan` | refill a robbed exam only from here |
| `BLANK_INK_FRACTION` | 0.001 | `name_zone` | empty name zone |
| `DPI` (cleaning) / `EDGE` / `FRONT_EDGE` | 60 / 1.5 % / 4 % | `blank_pages` | darkness rendering, edges left out |
| `MARK_DARKNESS` / `PRINT_DARKNESS` | 40 / 60 | `blank_pages` | a mark / print |
| `PRINT_WIDENING` / `SHIFT` / `TILES` | 9 px / 12 px / 4×3 | `blank_pages` | free area, alignment |
| `BLANK_SCORE` / `WRITTEN_SCORE` | 0.00015 / 0.003 | `blank_pages` | page classes |
| `FRONT_HEADER_SHARE` | 0.8 | `blank_pages` | an answer sheet's front |
| `STATEMENT_MARKED_SHARE` | 0.5 | `blank_pages` | suggest removing a statement kind |
| `_OUTLIER_RATIO` | 2 | `split_plan` | unusual exam length |
