"""Each exam's model (version) from the words printed on its cover: "Modelo A" / "Modelo B", "EXAMEN FINAL" / "EXAMEN
PARCIAL"... read in the cover text detection already has (OcrLine, the
top 30% of every odd page), so it costs nothing. With the exam's originals
the model comes from them instead (core/originals.py); these words then
only confirm it.

The rule, matching ignoring case and
accents, as whole words:
- A word (or phrase) the user gave that is on nearly every cover
  (LABEL_SHARE) is a label: the model is the word after it ("MODELO" ->
  "MODELO A", "EXAMEN" -> "EXAMEN FINAL").
- One that is on only some covers is a model name itself ("FINAL",
  "PARCIAL", "MODELO A").
- With a single such name, the covers without it are "Otro" (the other
  exam: printed titles read reliably, unlike single letters).
- Without user words, "Modelo/Tipo/Versión/Variante" followed by a letter
  or a number is looked for on its own.
- A model read after a label counts only when it's on two covers or more
  (a "B" misread as "8" once doesn't make a model).
- A cover matching two models, or none, has its model unread (None).
- Fewer than two models found: no models at all ({}).

Pure: OCR lines in, readings out -- no I/O.
"""

import re
import unicodedata
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # boundary_detector imports this module (pages_with)
    from .boundary_detector import OcrLine

LABEL_SHARE = 0.8
"""A word on at least this share of the covers is a label, not a name."""

BUILT_IN_LABELS = ("MODELO", "TIPO", "VERSION", "VARIANTE")
_VALOR_INTEGRADO = re.compile(r"^(?:[A-Z]|\d{1,2})$")
OTHER = "Otro"


def orden_modelo(nombre: str) -> tuple:
    """Models sorted by name, numbers by value ("Tipo 2" before "Tipo 10"),
    «Otro» last (B was listed before A)."""
    partes = re.split(r"(\d+)", nombre.casefold())
    return (nombre == OTHER, [(0, int(t), "") if t.isdigit() else (1, 0, t) for t in partes])


@dataclass(frozen=True)
class ModelReading:
    model: str | None  # None: unread (no model word, or two)
    box: tuple[float, float, float, float] | None  # where it was read (page fractions), for the zoom


def _tokens(texto: str) -> list[str]:
    sin_tildes = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.findall(r"[A-Z0-9]+", sin_tildes.upper())


def _find(fichas: list[str], frase: list[str]) -> int | None:
    """Where the phrase starts among a line's tokens, as whole words."""
    n = len(frase)
    return next((i for i in range(len(fichas) - n + 1) if fichas[i:i + n] == frase), None)


def _occurrence(lines: Sequence["OcrLine"], frase: list[str]) -> tuple[str | None, tuple] | None:
    """The phrase on a page: (the word after it, or None, and the line's
    box), first occurrence; None when it isn't there."""
    for line in lines:
        fichas = _tokens(line.text)
        i = _find(fichas, frase)
        if i is not None:
            siguiente = fichas[i + len(frase)] if i + len(frase) < len(fichas) else None
            return siguiente, line.box
    return None


def _display(texto: str) -> str:
    """A model's name as shown: the word as the user typed it, upper case."""
    return " ".join(texto.split()).upper()


def read_models(lines_by_page: Mapping[int, Sequence["OcrLine"]], covers: list[int],
                words: Sequence[str] = ()) -> dict[int, ModelReading]:
    """Each cover's model by the rule above: {cover page: ModelReading},
    or {} when fewer than two models are found."""
    if len(covers) < 2:
        return {}
    palabras = [w for w in words if _tokens(w)]
    candidatos: dict[int, list[tuple[str, tuple]]] = {p: [] for p in covers}
    de_etiqueta: Counter[str] = Counter()
    nombres = []
    if palabras:
        etiquetas = []
        for palabra in palabras:
            frase = _tokens(palabra)
            presentes = {p: o for p in covers if (o := _occurrence(lines_by_page.get(p, ()), frase))}
            if len(presentes) >= LABEL_SHARE * len(covers):
                etiquetas.append((palabra, presentes))
            else:
                nombres.append((palabra, presentes))
        for palabra, presentes in etiquetas:
            for p, (siguiente, caja) in presentes.items():
                if siguiente is not None:
                    modelo = f"{_display(palabra)} {siguiente}"
                    candidatos[p].append((modelo, caja))
                    de_etiqueta[modelo] += 1
        for palabra, presentes in nombres:
            for p, (_, caja) in presentes.items():
                candidatos[p].append((_display(palabra), caja))
    else:
        for p in covers:
            for etiqueta in BUILT_IN_LABELS:
                o = _occurrence(lines_by_page.get(p, ()), [etiqueta])
                if o is not None and o[0] is not None and _VALOR_INTEGRADO.match(o[0]):
                    modelo = f"{etiqueta.capitalize()} {o[0]}"
                    candidatos[p].append((modelo, o[1]))
                    de_etiqueta[modelo] += 1
                    break

    lecturas: dict[int, ModelReading] = {}
    for p in covers:
        validos: dict[str, tuple] = {}
        for modelo, caja in candidatos[p]:
            if modelo in de_etiqueta and de_etiqueta[modelo] < 2:
                continue  # read once only: likely a misreading
            validos.setdefault(modelo, caja)
        if len(validos) == 1:
            ((modelo, caja),) = validos.items()
            lecturas[p] = ModelReading(modelo, caja)
        else:
            lecturas[p] = ModelReading(None, None)
    # A single name given: the covers without it are the other exam --
    # when their text was read at all.
    if palabras and len(nombres) == 1 and not de_etiqueta:
        for p, lectura in lecturas.items():
            if lectura.model is None and not candidatos[p] and lines_by_page.get(p):
                lecturas[p] = ModelReading(OTHER, None)
    if len({lectura.model for lectura in lecturas.values() if lectura.model is not None}) < 2:
        return {}
    return lecturas


def pages_with(lines_by_page: Mapping[int, Sequence["OcrLine"]], word: str) -> list[int]:
    """The pages whose text has this word or phrase (whole words, ignoring
    case and accents) -- to find covers of a model whose look differs."""
    frase = _tokens(word)
    if not frase:
        return []
    return sorted(p for p, lines in lines_by_page.items() if _occurrence(lines, frase) is not None)
