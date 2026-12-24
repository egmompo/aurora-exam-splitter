"""The report of an export: one spreadsheet for everything made, however
many ZIPs -- each exam (who, where its pages came from, which pages were
left out, its model, how its student was assigned, where its PDF went) and
the students without an exam. Built when the ZIPs are (POST /api/confirmar,
what was actually made), written as .xlsx only when asked for. No Flask:
tested directly."""

from bisect import bisect_right
from dataclasses import dataclass, field
from pathlib import Path

from ..core.roster import Student
from ..core.split_plan import SplitPlan
from .registro import Decision, Registro, Tipo

# How an exam's student came to be (SplitPlan.assignment_origin), as the
# report says it.
ASIGNACION = {
    "read": "Leído",
    "confirmed": "Leído con duda, confirmado",
    "doubtful": "Leído con duda, sin revisar",
    "manual": "Elegido a mano",
}

# The Moodle number is the participant's in that assignment ("Participante
# 9990001" in its table), not an ID across Moodle: «ID en la tarea», as the
# screens say it.
PARTICIPANTE = "ID en la tarea"
COLUMNAS_EXAMENES = ["Nº", "Estudiante", "ID", PARTICIPANTE, "Grupo", "Origen", "Páginas en el PDF",
                     "Páginas quitadas del PDF", "Modelo", "Asignación",
                     "Cambios en la revisión", "ZIP", "Archivo en el ZIP"]
COLUMNAS_SIN_EXAMEN = ["Estudiante", "ID", PARTICIPANTE, "Grupo"]


SIN_REVISAR = "Sin revisar"


@dataclass(frozen=True)
class Informe:
    examenes: list[list]  # a row per exam, in the stack's order (`columnas`)
    sin_examen: list[list] | None  # a row per student without an exam; None without names
    columnas: list[str] = field(default_factory=lambda: list(COLUMNAS_EXAMENES))


def lista_compacta(numeros: list[int]) -> str:
    """Page numbers as a short list: [3, 5, 6, 7, 12] -> "3, 5–7, 12"."""
    tramos: list[list[int]] = []
    for n in sorted(numeros):
        if tramos and n == tramos[-1][1] + 1:
            tramos[-1][1] = n
        else:
            tramos.append([n, n])
    return ", ".join(str(a) if a == b else f"{a}–{b}" for a, b in tramos)


def por_archivo(paginas: list[int], escaneos: list[tuple[str, int]]) -> dict[str, list[int]]:
    """Pages of the joined PDF (0-indexed) as each scanned file's own page
    numbers (1-indexed, as the app shows them), file by file in order."""
    inicios = [inicio for _, inicio in escaneos]
    resultado: dict[str, list[int]] = {}
    for p in sorted(paginas):
        k = max(bisect_right(inicios, p) - 1, 0)
        nombre, inicio = escaneos[k]
        resultado.setdefault(nombre, []).append(p - inicio + 1)
    return resultado


def nombre_de_pagina(pagina: int, escaneos: list[tuple[str, int]]) -> str:
    """A page of the joined PDF as a file name part, in its own scanned
    file's numbering: "pagina-41", or "examenes102-pagina-41" with several
    files (the special cases' names, as the screens name pages)."""
    nombre, paginas = next(iter(por_archivo([pagina], escaneos or [("", 0)]).items()))
    return f"{Path(nombre).stem}-pagina-{paginas[0]}" if len(escaneos) > 1 else f"pagina-{paginas[0]}"


def _origen(inicio: int, fin: int, escaneos: list[tuple[str, int]]) -> str:
    """ "examenes102.pdf, 41–52" (two files when the exam spans a cut)."""
    return "; ".join(f"{nombre}, {lista_compacta(ps)}"
                     for nombre, ps in por_archivo(list(range(inicio, fin)), escaneos).items())


def _quitadas(paginas: list[int], escaneos: list[tuple[str, int]]) -> str:
    """The removed pages, each file's own numbers ("3, 5–7"); with several
    scanned files, named ("a.pdf: 3; b.pdf: 1–2")."""
    partes = por_archivo(paginas, escaneos)
    if len(escaneos) <= 1:
        return lista_compacta([n for ps in partes.values() for n in ps])
    return "; ".join(f"{nombre}: {lista_compacta(ps)}" for nombre, ps in partes.items())


def _estudiante(s: Student | None) -> list:
    if s is None:
        return ["", "", "", ""]
    return [s.nombre, s.id_alumno, s.id_moodle or "", s.grupo or ""]


def columna_problema(item: str) -> str:
    return f"Problema {item}" if item.isdigit() else item


def _problemas(valor: tuple[str, ...] | list[str] | None) -> str:
    return " y ".join(columna_problema(x) for x in valor or []) or "sin problema"


def cambios(inicio: int, fin: int, plan: SplitPlan, decisiones: Registro, escaneos: list[tuple[str, int]],
            paginas: dict[int, list[str]] | None = None) -> str:
    """What the user changed of Aurora's proposal in the exam [inicio, fin),
    as one text: its splits, model, student, the cleaning's pages, its
    sheets' problems (`paginas`: each page's as exported); and the changes
    overridden by an earlier step's (web/registro.py). Confirming what was
    proposed isn't a change («Asignación» says it for the student)."""
    nombres = {s.id_alumno: s.nombre for s in plan.roster}

    def suyas(ds: list[Decision]) -> list[Decision]:
        return sorted((d for d in ds if isinstance(d.clave, int) and inicio <= d.clave < fin and d.cambia),
                      key=lambda d: d.clave)

    def lista(ds: list[Decision]) -> str:
        return _quitadas([d.clave for d in ds if isinstance(d.clave, int)], escaneos)

    def estudiante(id_alumno: str | None) -> str:
        return nombres.get(id_alumno, id_alumno) if id_alumno else "sin estudiante"

    textos = []
    cortes = suyas(decisiones.decisiones(Tipo.CORTE))
    if any(d.valor for d in cortes if d.clave == inicio):
        textos.append("Corte añadido a mano")
    if quitados := [d for d in cortes if not d.valor]:
        textos.append(f"Corte quitado a mano: página {lista(quitados)}")
    modelo = decisiones.ver(Tipo.MODELO, inicio)
    if modelo is not None and modelo.cambia:
        textos.append(f"Modelo: Aurora leyó {modelo.propuesto or 'ninguno'}, cambiado a "
                      f"{modelo.valor or 'sin modelo'}")
    alumno = decisiones.ver(Tipo.ESTUDIANTE, inicio)
    if alumno is not None and alumno.cambia:
        textos.append(f"Estudiante: Aurora propuso {estudiante(alumno.propuesto)}, cambiado a "
                      f"{estudiante(alumno.valor)}")
    limpieza = suyas(decisiones.decisiones(Tipo.PAGINA))
    for quitar, que in ((True, "Páginas quitadas a mano"), (False, "Páginas mantenidas a mano")):
        if ds := [d for d in limpieza if d.valor == quitar]:
            textos.append(f"{que}: {lista(ds)}")
    for d in suyas(decisiones.decisiones(Tipo.PROBLEMA)):
        exportada = (paginas or {}).get(int(d.clave))  # None: removed by the cleaning
        if exportada is not None and tuple(exportada) == d.valor:
            textos.append(f"Página {lista([d])}: Aurora propuso {_problemas(d.propuesto)}, "
                          f"cambiado a {_problemas(d.valor)}")
    anuladas = suyas(decisiones.anuladas)
    ahora = {a.start_page: a.student.id_alumno for a in plan.assignments()}.get(inicio)
    for d in anuladas:
        if d.tipo == Tipo.ESTUDIANTE and d.valor != ahora:
            textos.append(f"Elección anulada {d.motivo}: {estudiante(d.valor)}")
    de_pagina = [d for d in anuladas if d.tipo == Tipo.PAGINA and decisiones.ver(Tipo.PAGINA, d.clave) is None]
    for motivo in dict.fromkeys(d.motivo for d in de_pagina):
        textos.append(f"Limpieza elegida a mano, anulada {motivo}: "
                      f"{lista(list({d.clave: d for d in de_pagina if d.motivo == motivo}.values()))}")
    return "; ".join(dict.fromkeys(textos))


def informe(plan: SplitPlan, escaneos: list[tuple[str, int]], quitadas: set[int],
            modelos: dict[int, str | None], destinos: dict[int, tuple[str, str]], *, con_nombres: bool,
            problemas: tuple[list[str], dict[int, dict[str, list[int]]], dict[int, list[str]]] | None = None,
            titulos: dict[str, str] | None = None, decisiones: Registro | None = None,
            paginas_problema: dict[int, list[str]] | None = None) -> Informe:
    """The report: `escaneos` the scanned files and where each starts
    (AppState.escaneos), `quitadas` the pages left out, `modelos` each
    exam's model by start page, `destinos` each exam's (ZIP, file in it) by
    start page; `con_nombres`: the Moodle tables gave students. With
    splitting by problem, `problemas` = (the columns in order: the
    statement, then the list; each exam's pages per problem by start page;
    each exam's problems exported still amber): still a row per exam -- a
    mark sheet's shape --, a column per problem holding its pages (empty:
    not handed in) and «Sin revisar»; problems joined in one file, one
    column for the file, titled by `titulos` (by its first problem). `decisiones`: the review's
    record, for what the user changed (`cambios`; with `paginas_problema`,
    each page's problems as exported)."""
    escaneos = escaneos or [("", 0)]
    alumno_de = {a.start_page: a.student for a in plan.assignments()}
    fines = [*plan.boundaries[1:], plan.total_pages]
    filas = []
    for numero, (inicio, fin) in enumerate(zip(plan.boundaries, fines, strict=True), start=1):
        suyas = sorted(p for p in quitadas if inicio <= p < fin)
        origen = plan.assignment_origin(inicio)
        zip_, archivo = destinos.get(inicio, ("", ""))
        columnas_problemas = []
        if problemas is not None:
            orden, paginas, sin_revisar = problemas
            suyas_por = paginas.get(inicio, {})
            columnas_problemas = [_quitadas(suyas_por.get(item, []), escaneos) for item in orden]
            columnas_problemas.append(", ".join(dict.fromkeys(
                columna_problema(x) for x in sin_revisar.get(inicio, []))))
        filas.append([numero, *_estudiante(alumno_de.get(inicio)), _origen(inicio, fin, escaneos),
                      fin - inicio - len(suyas), _quitadas(suyas, escaneos), modelos.get(inicio) or "",
                      ASIGNACION.get(origen, "") if origen else "",
                      cambios(inicio, fin, plan, decisiones or Registro(), escaneos, paginas_problema),
                      *columnas_problemas, zip_, archivo])
    asignados = {s.id_alumno for s in alumno_de.values()}
    sin_examen = [_estudiante(s) for s in plan.roster if s.id_alumno not in asignados] if con_nombres else None
    columnas = list(COLUMNAS_EXAMENES)
    if problemas is not None:
        i = columnas.index("ZIP")
        columnas[i:i] = [*((titulos or {}).get(x) or columna_problema(x) for x in problemas[0]), SIN_REVISAR]
    return Informe(filas, sin_examen, columnas)


def escribir_xlsx(datos: Informe, ruta: Path) -> Path:
    """The report as a spreadsheet: sheet «Exámenes», and «Sin examen» when
    there were students. Columns blank in every row are left out (no groups,
    no models...) -- not a problem's, nor «Sin revisar»: an empty one says
    nobody handed it in, or nothing was left to review --; everything is
    text but the counts, so an ID keeps its leading zeros."""
    from openpyxl import Workbook
    from openpyxl.styles import Font

    libro = Workbook()
    de_problemas = set(datos.columnas) - set(COLUMNAS_EXAMENES)
    hojas = [("Exámenes", datos.columnas, datos.examenes, {"Nº", "Páginas en el PDF", *de_problemas})]
    if datos.sin_examen is not None:
        hojas.append(("Sin examen", COLUMNAS_SIN_EXAMEN, datos.sin_examen, set()))
    for k, (titulo, columnas, filas, siempre) in enumerate(hojas):
        hoja = libro.active if k == 0 else libro.create_sheet()
        assert hoja is not None
        hoja.title = titulo
        usadas = [j for j, c in enumerate(columnas) if c in siempre or not filas or any(f[j] != "" for f in filas)]
        hoja.append([columnas[j] for j in usadas])
        for fila in filas:
            hoja.append([fila[j] for j in usadas])
        for celda in hoja[1]:
            celda.font = Font(bold=True)
        hoja.freeze_panes = "A2"
        for n, j in enumerate(usadas, start=1):
            ancho = max([len(columnas[j])] + [len(str(f[j])) for f in filas])
            hoja.column_dimensions[hoja.cell(1, n).column_letter].width = min(ancho + 2, 60)
    libro.save(ruta)
    return ruta
