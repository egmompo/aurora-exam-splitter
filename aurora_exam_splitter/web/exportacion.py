"""How the export is laid out: where each exam's PDF goes, inside which ZIP --
one place for both the export itself (POST /api/confirmar) and the
Exportar screen's preview (POST /api/vista-descarga), so they can't differ.
No Flask: tested directly.

The user arranges the levels this run can split by (group, model, student)
in an order -- the folders, from the top -- leaves some unused, and picks
where the ZIPs stop: one ZIP per combination of the levels before that
point (none: a single ZIP). Each ZIP keeps the whole path from the top, so
ZIPs unzipped side by side rebuild one tree. Moodle's import walks a
file's path from the top and takes the first folder named
`<name>_<participant id>_assignsubmission_file` as the student, ignoring
the folders above it: any order works for Moodle as long as the student's
folder is in the path. What's below that folder is kept, folders
included, in the student's feedback, and files with different names add
up rather than replacing each other (checked on a real Moodle)."""

import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import PurePosixPath

from ..core.ids import sanitize_filename
from ..core.model_words import orden_modelo
from ..core.problems import file_suffix
from ..core.split_plan import SplitPlan

SIN_GRUPO = "Sin grupo"  # exams whose student has no class group (course table given)
SIN_MODELO = "Sin modelo"  # exams without a model
ENUNCIADO = "Enunciado"  # the statement's own file, with splitting by problem
OTROS = "Otros"  # sheets that are no problem's (drafts...), or still without one: «-otros.pdf», never lost
RESPUESTAS = "Respuestas"  # with the statement apart: every answer sheet, «-respuestas.pdf»

GRUPO, MODELO, ESTUDIANTE, SECCION = "grupo", "modelo", "estudiante", "seccion"
TITULOS = {GRUPO: "Grupo", MODELO: "Modelo", ESTUDIANTE: "Estudiante", SECCION: "Sección"}
# Levels that start unused when they appear: a section level (splitting an
# exam) is there to make one ZIP per grader only if asked.
SIN_USAR_AL_PRINCIPIO = (SECCION,)

# The single ZIP's name, by what the Moodle tables make (AppState.salida).
NOMBRE_ZIP = {
    "numerados": "aurora_examenes.zip",
    "curso": "aurora_por_estudiante.zip",
    "moodle": "aurora_salida.zip",
}

# Words of a name that give a lower-case initial («Federico del Valle» -> FdV).
PARTICULAS = {"de", "del", "la", "las", "los", "da", "das", "do", "dos", "di", "du", "van", "von", "der", "den",
              "le", "y", "i", "e"}


def iniciales(nombre: str) -> str:
    """A name's initials, as written (first name, then surnames): each
    word's first letter, each part of a hyphenated one too, particles in
    lower case, accents dropped -- «Laura Filipa Gomez-Sullivan de Castro»
    -> LFGSdC."""
    letras = []
    for palabra in nombre.split():
        for parte in palabra.split("-"):
            base = unicodedata.normalize("NFKD", parte).encode("ascii", "ignore").decode()
            letra = next((c for c in base if c.isalpha()), "")
            if letra:
                letras.append(letra.lower() if parte.casefold() in PARTICULAS else letra.upper())
    return "".join(letras)


def carpeta_moodle(nombre: str, id_moodle: str) -> str:
    """A student's folder as Moodle's import reads it. Moodle splits the
    name at '_' and takes the second piece as the participant id, so an
    underscore inside the name would move the id and the student's file
    would be skipped without a word: underscores become spaces."""
    limpio = " ".join(nombre.replace("_", " ").split())
    return sanitize_filename(f"{limpio}_{id_moodle}_assignsubmission_file")


def niveles(salida: str, hay_modelos: bool, con_grupos: bool, con_secciones: bool = False) -> tuple[str, ...]:
    """The levels this run can split by, in their default order: group
    (with the course table's groups), model (two or more), student (with
    names to name the folder), section (each exam split: the statement,
    each problem's file, the answers)."""
    return tuple(n for n, hay in ((GRUPO, con_grupos), (MODELO, hay_modelos), (ESTUDIANTE, salida != "numerados"),
                                  (SECCION, con_secciones)) if hay)


@dataclass(frozen=True)
class Estructura:
    """The user's arrangement: `orden` the levels used, from the top
    folder down; `sin_usar` the others; `corte` how many of `orden` make a
    ZIP each (0: one ZIP)."""

    orden: tuple[str, ...]
    sin_usar: tuple[str, ...]
    corte: int

    def como_dict(self) -> dict:
        return {"orden": list(self.orden), "sin_usar": list(self.sin_usar), "corte": self.corte}


def estructura(pedida: dict | None, disponibles: tuple[str, ...]) -> Estructura:
    """The arrangement asked for, made valid for this run: levels it can't
    split by are dropped, a level it doesn't mention goes in use (a new
    level, the next group with models; a section level starts unused), the
    ZIP point stays within the levels used (corte_maximo). None: the
    default -- every level but the section's, one ZIP."""
    pedida = pedida or {}
    orden = [n for n in dict.fromkeys(pedida.get("orden") or []) if n in disponibles]
    sin_usar = [n for n in dict.fromkeys(pedida.get("sin_usar") or []) if n in disponibles and n not in orden]
    sin_usar += [n for n in disponibles if n in SIN_USAR_AL_PRINCIPIO and n not in orden and n not in sin_usar]
    orden += [n for n in disponibles if n not in orden and n not in sin_usar]
    try:
        corte = int(pedida.get("corte", 0))
    except (TypeError, ValueError):
        corte = 0
    return Estructura(tuple(orden), tuple(sin_usar), max(0, min(corte, corte_maximo(orden))))


def corte_maximo(orden) -> int:
    """How far the ZIP point can go: a «›» before each level used (the
    leftmost: one ZIP) and one after the last, whatever it is -- after it
    comes only the PDF's name. (A ZIP per student is allowed; the screen
    warns when there are more ZIPs than usual, vista_previa.)"""
    return len(orden)


@dataclass(frozen=True)
class Archivo:
    """One PDF: its exam's pages [inicio, fin) -- all of them, or with
    splitting by problem one problem's (`solo`) --, its path in its ZIP,
    and its folder for every level this run has, used or not (`valores`)."""

    inicio: int
    fin: int
    ruta: PurePosixPath
    valores: tuple[tuple[str, str], ...] = field(default=(), compare=False)
    solo: tuple[int, ...] | None = None
    problema: str | None = None  # with splitting by problem: the one it holds

    @property
    def paginas(self) -> Sequence[int]:
        return self.solo if self.solo is not None else range(self.inicio, self.fin)


@dataclass
class Zip:
    nombre: str
    archivos: list[Archivo] = field(default_factory=list)


def _clave(nivel: str, valor: str, orden_modelos: list[str], orden_secciones: Sequence[str] = ()) -> tuple:
    """How a level's folders sort: groups by name and models by
    model_words.orden_modelo, «Sin grupo»/«Sin modelo» last; sections in
    the exam's order; students by name."""
    if nivel == GRUPO:
        return (valor == SIN_GRUPO, valor.casefold())
    if nivel == MODELO:
        return (valor == SIN_MODELO, orden_modelos.index(valor) if valor in orden_modelos else 0)
    if nivel == SECCION:
        return (0, list(orden_secciones).index(valor) if valor in orden_secciones else len(orden_secciones))
    return (0, valor.casefold())


@dataclass(frozen=True)
class Secciones:
    """Each exam split in parts (splitting by problem, or the statement
    apart): `destinos` each page's destination(s) (a back without its own,
    its front's), `orden` the destinations in order (the statement first,
    then the problems' files, then OTROS), `sufijos` each one's file ending
    when not its own (several problems in one file: «p3-p4»), `quitadas`
    the cleaning's pages (a part left with none makes no file)."""

    destinos: Mapping[int, tuple[str, ...]]
    orden: Sequence[str]
    sufijos: Mapping[str, str] = field(default_factory=dict)
    quitadas: frozenset[int] = frozenset()

    def sufijo(self, destino: str) -> str:
        return self.sufijos.get(destino) or file_suffix(destino)

    def partes(self, inicio: int, fin: int) -> list[tuple[str, tuple[int, ...]]]:
        """One exam's parts: (destination, its pages), in order."""
        def de(pagina: int) -> tuple[str, ...]:
            if pagina in self.destinos:
                return self.destinos[pagina] or (OTROS,)
            if (pagina - inicio) % 2:
                return de(pagina - 1)
            return (OTROS,)

        partes = []
        for destino in self.orden:
            paginas = tuple(p for p in range(inicio, fin) if destino in de(p))
            if any(p not in self.quitadas for p in paginas):
                partes.append((destino, paginas))
        return partes


def distribuir(plan: SplitPlan, salida: str, modelos: dict[int, str | None], con_grupos: bool,
               arreglo: Estructura, secciones: Secciones | None = None) -> list[Zip]:
    """Every exam that goes in the main ZIPs, in its ZIP and at its path,
    the ZIPs and their files in order. `modelos`: each exam's model by
    start page (web.modelos.modelos_por_examen: empty without two models
    or more); `salida`: AppState.salida. Which exams: every one numbered
    without names; with names, those with a student -- and, for Moodle,
    a Moodle id (the rest are special cases, casos_especiales).
    `secciones`: each exam cut in its parts, a PDF each («…-p3.pdf»), the
    section a level like the others (unused: only the file names say it).
    Always at least one ZIP."""
    orden_modelos = sorted({m for m in modelos.values() if m}, key=orden_modelo)
    filas = []  # (sort key, ZIP key, path) per exam
    if salida == "numerados":
        fines = [*plan.boundaries[1:], plan.total_pages]
        for numero, (inicio, fin) in enumerate(zip(plan.boundaries, fines, strict=True), start=1):
            valores = {MODELO: modelos.get(inicio) or SIN_MODELO}
            filas.append((inicio, fin, valores, f"{numero:04d}.pdf"))
    else:
        for a in plan.assignments():
            if salida == "moodle" and a.id_moodle is None:
                continue
            alumno = a.student
            valores = {
                GRUPO: alumno.grupo or SIN_GRUPO,
                MODELO: modelos.get(a.start_page) or SIN_MODELO,
                ESTUDIANTE: carpeta_moodle(alumno.nombre, a.id_moodle) if salida == "moodle" and a.id_moodle
                else sanitize_filename(f"{alumno.nombre}_{alumno.id_alumno}"),
            }
            filas.append((a.start_page, a.end_page, valores,
                          sanitize_filename(f"{alumno.id_alumno}-{iniciales(alumno.nombre)}.pdf")))

    orden_secciones = [secciones.sufijo(d) for d in secciones.orden] if secciones else []
    ordenadas = []
    for inicio, fin, valores, nombre_pdf in filas:
        partes: list[tuple[str | None, tuple[int, ...] | None]] = (
            list(secciones.partes(inicio, fin)) if secciones else [(None, None)])
        for k, (destino, paginas) in enumerate(partes):
            suyos, nombre = dict(valores), nombre_pdf
            if destino is not None:
                suyos[SECCION] = secciones.sufijo(destino)  # type: ignore[union-attr]
                stem, punto, ext = nombre_pdf.rpartition(".")
                nombre = f"{stem}-{suyos[SECCION]}{punto}{ext}"
            carpetas = [sanitize_filename(suyos[n]) for n in arreglo.orden]
            clave = tuple(_clave(n, suyos[n], orden_modelos, orden_secciones) for n in arreglo.orden)
            archivo = Archivo(inicio, fin, PurePosixPath(*carpetas, nombre), tuple(sorted(suyos.items())),
                              paginas, destino)
            ordenadas.append((clave, inicio, k, carpetas, archivo))
    ordenadas.sort(key=lambda f: (f[0], f[1], f[2]))

    zips: dict[tuple[str, ...], Zip] = {}
    for _, _, _, carpetas, archivo in ordenadas:
        parte = tuple(carpetas[: arreglo.corte])
        if parte not in zips:
            nombre = f"aurora_{'_'.join(parte)}.zip" if parte else NOMBRE_ZIP[salida]
            zips[parte] = Zip(nombre)
        zips[parte].archivos.append(archivo)
    return list(zips.values()) or [Zip(NOMBRE_ZIP[salida])]




def por_problemas(zip_: Zip, secciones: Secciones) -> Zip:
    """A ZIP whose PDFs are each cut in their exam's parts, at the same
    path, the part at the end of the name («…-p3.pdf») -- the special
    cases, flat (the main ZIPs get theirs from distribuir)."""
    archivos = []
    for a in zip_.archivos:
        for destino, paginas in secciones.partes(a.inicio, a.fin):
            nombre = f"{a.ruta.stem}-{secciones.sufijo(destino)}{a.ruta.suffix}"
            archivos.append(Archivo(a.inicio, a.fin, a.ruta.with_name(nombre), a.valores, paginas, destino))
    return Zip(zip_.nombre, archivos)


NOMBRE_ZIP_ESPECIALES = "aurora_casos_especiales.zip"


def casos_especiales(plan: SplitPlan, salida: str, nombre_de_pagina) -> Zip | None:
    """The exams the main ZIPs leave out, in a ZIP of their own: with names,
    the splits matched to no student and, for Moodle, the students with no
    Moodle id. Flat files, never in the main ZIPs (whose contract is "ready
    for Moodle's feedback upload"). A "00-" prefix sorts them first in any
    listing; each name carries what's known: the student's name, or where
    the exam starts -- `nombre_de_pagina(page)` names it in its own scanned
    file ("pagina-41", web/informe.nombre_de_pagina). None without any."""
    if salida == "numerados":
        return None  # every exam is numbered in the main ZIP: nothing apart
    archivos = []
    if salida == "moodle":
        for a in plan.assignments():
            if a.id_moodle is None:
                nombre = sanitize_filename(f"00-sin-id-en-la-tarea_{a.student.nombre}.pdf")
                archivos.append(Archivo(a.start_page, a.end_page, PurePosixPath(nombre)))
    for u in plan.unassigned_splits():
        nombre = sanitize_filename(f"00-sin-estudiante_{nombre_de_pagina(u.start_page)}.pdf")
        archivos.append(Archivo(u.start_page, u.end_page, PurePosixPath(nombre)))
    return Zip(NOMBRE_ZIP_ESPECIALES, archivos) if archivos else None


def _arbol(rutas: list[PurePosixPath]) -> list[dict]:
    """The folders and files of these paths, as nested {nombre, n, hijos}
    (n: the PDFs below a folder; a file has neither), in the paths'
    order."""
    raiz: dict = {}
    for ruta in rutas:
        nodo = raiz
        for parte in ruta.parts[:-1]:
            nodo = nodo.setdefault(parte, {})
        nodo[ruta.parts[-1]] = None

    def listar(nodo: dict) -> list[dict]:
        salida = []
        for nombre, hijos in nodo.items():
            if hijos is None:
                salida.append({"nombre": nombre})
            else:
                debajo = listar(hijos)
                salida.append({"nombre": nombre, "n": sum(h.get("n", 1) for h in debajo), "hijos": debajo})
        return salida

    return listar(raiz)


# The levels one usually makes a ZIP per (a few models, a dozen groups, a
# section per grader): more ZIPs than the biggest of them, used or not, is
# more than usual.
NIVELES_DE_ZIP = (GRUPO, MODELO, SECCION)


def zips_habituales(archivos: list[Archivo], disponibles: tuple[str, ...]) -> dict:
    """How many ZIPs is still usual: as many as the biggest of the run's
    groups or models ({nivel, n}; one ZIP, nivel None, without either)."""
    mejor: dict = {"nivel": None, "n": 1}
    for nivel in NIVELES_DE_ZIP:
        if nivel in disponibles:
            n = len({dict(a.valores).get(nivel) for a in archivos})
            if n > mejor["n"]:
                mejor = {"nivel": TITULOS[nivel], "n": n}
    return mejor


def vista_previa(zips: list[Zip], salida: str, arreglo: Estructura, disponibles: tuple[str, ...],
                 bytes_por_pagina: float, quitadas: set[int], especiales: Zip | None = None,
                 por_partes: str | None = None) -> dict:
    """The Exportar screen's preview: the arrangement as made valid, each
    level's title and how many folders it makes, each ZIP with its tree
    and estimated size (the scan's average bytes per page times the pages
    kept), whether Moodle will take it, and whether this is the default
    arrangement («Como al principio» greyed out). `por_partes`: how each
    exam was split -- "problemas", "enunciado" (the statement apart) or None."""
    archivos = [a for z in zips for a in z.archivos]
    cuantos = {n: len({a.ruta.parts[i] for a in archivos}) for i, n in enumerate(arreglo.orden)}

    def tamano(z: Zip) -> int:
        paginas = sum(1 for a in z.archivos for p in a.paginas if p not in quitadas)
        return round(paginas * bytes_por_pagina)

    debajo = list(arreglo.orden[arreglo.orden.index(ESTUDIANTE) + 1:]) if ESTUDIANTE in arreglo.orden else []
    if salida != "moodle":
        moodle = "sin-tabla"  # nothing to bulk-upload without the assignment's table
    elif ESTUDIANTE not in arreglo.orden:
        moodle = "sin-estudiante"
    else:
        # Moodle keeps what's below the student's folder as the feedback
        # file's own folders: it imports, but each student sees their PDF
        # inside them.
        moodle = "lista-con-carpetas" if debajo else "lista"
    return {
        "estructura": arreglo.como_dict(),
        "por_defecto": arreglo == estructura(None, disponibles),
        "corte_maximo": corte_maximo(arreglo.orden),  # the last «›» the screen offers
        # What comes after the last «›»: each PDF's name.
        "patron_archivo": ("<nº>" if salida == "numerados" else "<ID>-<iniciales>")
        + {"problemas": "-<problema>.pdf", "enunciado": "-<enunciado o respuestas>.pdf"}.get(por_partes or "", ".pdf"),
        "zips_habituales": zips_habituales(archivos, disponibles),
        "debajo_del_estudiante": [TITULOS[n] for n in debajo],
        "niveles": {n: {"titulo": TITULOS[n], "n": cuantos.get(n)} for n in disponibles},
        "zips": [{"nombre": z.nombre, "archivos": len(z.archivos), "tamano": tamano(z),
                  "arbol": _arbol([a.ruta for a in z.archivos])} for z in zips],
        # The special cases' ZIP, apart (none: None).
        "especiales": {"nombre": especiales.nombre, "archivos": len(especiales.archivos),
                       "tamano": tamano(especiales), "arbol": _arbol([a.ruta for a in especiales.archivos])}
        if especiales else None,
        "moodle": moodle,
    }
