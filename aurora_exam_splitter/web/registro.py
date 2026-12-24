"""The record of the user's decisions on the review screens, in memory: one
entry per thing decided (a split, an exam's model or student, a page's
cleaning, a sheet's problem), with what Aurora had proposed for it. What
has no entry is Aurora's own, not reviewed. The screens read their choices
here, the export's report (web/informe.py) says what was changed, and undo
copies it whole (web.state.ReviewState). A decision that an earlier step's
change overrides is kept apart (`anuladas`), with the reason. No Flask."""

import dataclasses
from collections.abc import Iterable
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class Tipo(StrEnum):
    """What a decision is about; its key is a page (0-indexed) unless said."""

    CORTE = "corte"  # a split clicked: True added, False removed
    CORTE_CONFIRMADO = "corte confirmado"  # a splits card accepted as it is
    MODELO = "modelo"  # an exam's model (None: "Sin modelo"), by its first page
    ESTUDIANTE = "estudiante"  # an exam's student id (None: nobody), by its first page
    PAGINA = "página"  # the cleaning's: True removed, False kept
    CLASE = "clase"  # a whole kind of statement page, by kind: True removed
    PROBLEMA = "problema"  # a sheet's (or a back's) problems, a tuple
    PROBLEMA_CONFIRMADO = "problema confirmado"  # a sheet's proposal accepted
    PAGINA_SEPARADA = "página separada"  # shown as a card of its own
    DESTINO = "destino"  # where a kind of statement page goes, by kind


@dataclass(frozen=True)
class Decision:
    tipo: Tipo
    clave: int | str
    valor: Any
    propuesto: Any = None  # what Aurora had proposed (its reading; None: nothing)
    confirmada: bool = False  # chosen against the reading and pressed again
    motivo: str | None = None  # why it no longer holds (only in `anuladas`)

    @property
    def cambia(self) -> bool:
        """Whether it differs from what Aurora proposed."""
        return self.valor != self.propuesto


@dataclass
class Registro:
    vigentes: dict[Tipo, dict[int | str, Decision]] = field(default_factory=dict)
    anuladas: list[Decision] = field(default_factory=list)

    def __copy__(self) -> "Registro":
        """Entries are immutable: copying the containers is enough."""
        return Registro({t: dict(d) for t, d in self.vigentes.items()}, list(self.anuladas))

    def decidir(self, tipo: Tipo, clave: int | str, valor: Any = True, propuesto: Any = None,
                confirmada: bool = False) -> None:
        self.vigentes.setdefault(tipo, {})[clave] = Decision(tipo, clave, valor, propuesto, confirmada)

    def con_propuesta(self, tipo: Tipo, clave: int | str, propuesto: Any) -> None:
        """The proposal of a decision just made, when it's only known after."""
        self.vigentes[tipo][clave] = dataclasses.replace(self.vigentes[tipo][clave], propuesto=propuesto)

    def quitar(self, tipo: Tipo, clave: int | str) -> None:
        """Back to Aurora's proposal (the user's own doing: nothing overridden)."""
        self.vigentes.get(tipo, {}).pop(clave, None)

    def ver(self, tipo: Tipo, clave: int | str) -> Decision | None:
        return self.vigentes.get(tipo, {}).get(clave)

    def valores(self, tipo: Tipo) -> dict[Any, Any]:
        """Each decided key's value."""
        return {k: d.valor for k, d in self.vigentes.get(tipo, {}).items()}

    def decisiones(self, tipo: Tipo) -> list[Decision]:
        return list(self.vigentes.get(tipo, {}).values())

    def anular(self, tipo: Tipo, motivo: str, claves: Iterable[int | str] | None = None) -> None:
        """Decisions an earlier step's change overrides (`claves`; None: every
        one of that type): no longer in force, kept with the reason."""
        suyas = self.vigentes.get(tipo, {})
        for clave in list(suyas) if claves is None else [c for c in claves if c in suyas]:
            self.anuladas.append(dataclasses.replace(suyas.pop(clave), motivo=motivo))
