"""Pure domain logic: boundaries + roster + moodle map -> exam assignments.

No I/O here -- this is what makes it unit-testable without a PDF, an OCR
engine, or any spreadsheet file.
"""

import statistics
from dataclasses import dataclass, field
from typing import Protocol

from .roster import Student

_OUTLIER_RATIO = 2.0
"""An exam's page count must be at least double, or at most half, the
median to be flagged -- targets a likely missed/spurious split (which
roughly doubles or halves a merged/cut exam's length), not ordinary
length variation between legitimately different exams. (Until 2026-11-09
the rule was |count - median| / median >= 1, which could only flag the
long side: a short exam would have needed 0 pages. Found in a doc review.)"""


@dataclass(frozen=True)
class ExamAssignment:
    student: Student
    start_page: int  # 0-indexed, inclusive
    end_page: int  # 0-indexed, exclusive
    id_moodle: str | None

    @property
    def page_count(self) -> int:
        return self.end_page - self.start_page


@dataclass(frozen=True)
class ExamStat:
    assignment: ExamAssignment
    is_outlier: bool


@dataclass(frozen=True)
class UnassignedSplit:
    """An active split with no resolved student at all -- unlike
    ExamAssignment, there's no Student to attach here, since nobody could
    be matched to it (more active splits than available students). Still
    carries its page range, so this content can be exported separately
    instead of silently dropped -- see web/exportacion.casos_especiales()."""

    start_page: int  # 0-indexed, inclusive
    end_page: int  # 0-indexed, exclusive


REFILL_MIN_PROBABILITY = 0.4
"""An exam robbed of its student by a manual change is
refilled with its best still-free reading only from this probability up;
below, it's left without a student (red) -- once the plausible readings
are taken the "best" one can be a ~1% guess, which amber would understate."""


@dataclass(frozen=True)
class SplitPlanWarnings:
    # full names (not IDs) -- IDs aren't meaningful to a human reviewer
    sin_id_moodle: list[str] = field(default_factory=list)
    # full names: Moodle students matched to NO exam at all -- the
    # student's-eye-view mirror of a split with no student (see
    # SplitPlan.unassigned_splits()). Deliberately informational, not an
    # alarming per-card badge: usually correct (the student was absent),
    # sometimes a real mismatch (a reassignment moved them elsewhere).
    sin_examen: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Proposal:
    assignments: dict[int, str | None]  # exam start page -> id_alumno (None: no student left)
    doubtful: set[int] = field(default_factory=set)  # pages whose pick needs confirming


class AssignmentProposer(Protocol):
    """Where the default assignment comes from: core/name_reader.NameReader
    (reading the handwritten names)."""

    zone: list[float] | None  # the learned name zone (page fractions), for the UI

    def propose(self, boundaries: list[int], total_pages: int) -> Proposal: ...

    def best_free(self, page: int, taken: set[str]) -> str | None: ...

    def suggestions(self, page: int) -> list[str]: ...

    def probability(self, page: int, id_alumno: str) -> float | None: ...

    def by_elimination(self, page: int, id_alumno: str) -> bool: ...

    def group_contradiction(self, page: int, id_alumno: str) -> str | None: ...

    def name_page(self, page: int, id_alumno: str) -> int | None: ...

    def marks_on_page(self, page: int, id_alumno: str | None) -> dict[str, list[tuple]]: ...


class NoReading:
    """The proposer when no Moodle table was given: no students to read, so every exam stays without one,
    nothing doubtful -- the exams are only split, and exported numbered."""

    zone: list[float] | None = None

    def propose(self, boundaries: list[int], total_pages: int) -> Proposal:
        return Proposal(assignments=dict.fromkeys(boundaries))

    def best_free(self, page: int, taken: set[str]) -> str | None:
        return None

    def suggestions(self, page: int) -> list[str]:
        return []

    def probability(self, page: int, id_alumno: str) -> float | None:
        return None

    def by_elimination(self, page: int, id_alumno: str) -> bool:
        return False

    def group_contradiction(self, page: int, id_alumno: str) -> str | None:
        return None

    def name_page(self, page: int, id_alumno: str) -> int | None:
        return None

    def marks_on_page(self, page: int, id_alumno: str | None) -> dict[str, list[tuple]]:
        return {}


class SplitPlan:
    def __init__(
        self,
        total_pages: int,
        boundaries: list[int],
        roster: list[Student],
        *,
        proposer: AssignmentProposer,
    ):
        """`roster`: every Moodle student, the candidates (with their Moodle
        number when the assignment's table was given); `proposer`: who
        wrote each exam (the names read, core/name_reader.py)."""
        self._total_pages = total_pages
        self._boundaries = sorted(set(boundaries))
        self._roster = roster
        # Explicit, fully-materialized page -> student_id assignment (or
        # None for "no student"). This is the single source of truth for
        # who goes with which exam. Its default is the proposer's proposal,
        # fully recomputed whenever the boundaries themselves change
        # (add_split/remove_split): the split-review step comes BEFORE the
        # student-assignment step, so the assignment must follow the final
        # set of splits, not the OCR-detected one. set_assignment is the
        # only surgical, per-page operation -- its "steal" (see its
        # docstring) always affects exactly one other page, never a
        # cascade. Invariant maintained throughout: no two pages ever hold
        # the same student id at once. Some proposed picks are "doubtful"
        # (shown for the user to confirm) until set_assignment touches them.
        self._proposer = proposer
        self._assignments: dict[int, str | None] = {}
        self._default: dict[int, str | None] = {}
        self._doubtful: set[int] = set()
        self._default_doubtful: set[int] = set()
        self._reset()

    @property
    def proposer(self) -> AssignmentProposer:
        return self._proposer

    def _reset(self) -> None:
        """Discards every current assignment (including manual
        set_assignment overrides) and starts again from the proposer's
        proposal for the current boundaries."""
        propuesta = self._proposer.propose(list(self._boundaries), self._total_pages)
        self._default = {p: propuesta.assignments.get(p) for p in self._boundaries}
        self._default_doubtful = set(propuesta.doubtful) & set(self._boundaries)
        self._assignments = dict(self._default)
        self._doubtful = set(self._default_doubtful)

    def snapshot(self) -> tuple:
        """Everything an edit can change, copied: restore() puts it back
        exactly -- doubtful picks amber again included (undo: undoing a confirmation by sending the same
        student again confirmed it once more)."""
        return (list(self._boundaries), dict(self._assignments), dict(self._default), set(self._doubtful),
                set(self._default_doubtful))

    def restore(self, snapshot: tuple) -> None:
        boundaries, assignments, default, doubtful, default_doubtful = snapshot
        if boundaries != self._boundaries:
            # The proposer's own state (probabilities, suggestions, the zone)
            # follows the splits: proposing again for them is deterministic.
            self._proposer.propose(list(boundaries), self._total_pages)
        self._boundaries = list(boundaries)
        self._assignments, self._default = dict(assignments), dict(default)
        self._doubtful, self._default_doubtful = set(doubtful), set(default_doubtful)

    def has_manual_assignments(self) -> bool:
        """True if the user changed or confirmed anything a split edit
        (add_split/remove_split) would discard. Lets the UI warn first."""
        return self._assignments != self._default or self._doubtful != self._default_doubtful

    def proposed(self, page_index: int) -> str | None:
        """The student the proposal gave this exam, whatever was chosen since."""
        return self._default.get(page_index)

    def page_of(self, id_alumno: str | None) -> int | None:
        """The exam that student holds now, if any."""
        return next((p for p, a in self._assignments.items() if a == id_alumno), None) if id_alumno else None

    def is_doubtful(self, page_index: int) -> bool:
        """A proposed pick (name reading) the user hasn't confirmed or changed yet."""
        return page_index in self._doubtful

    def assignment_origin(self, page_index: int) -> str | None:
        """How this exam's student came to be (the export's report): "read"
        (the reading, sure), "confirmed" (read with doubt, the user
        confirmed it), "doubtful" (still to confirm: never reviewed, or
        refilled after a steal), "manual" (the user chose another), or
        None without a student."""
        if self._assignments.get(page_index) is None:
            return None
        if page_index in self._doubtful:
            return "doubtful"
        if self._assignments[page_index] != self._default.get(page_index):
            return "manual"
        return "confirmed" if page_index in self._default_doubtful else "read"

    @property
    def boundaries(self) -> list[int]:
        return list(self._boundaries)

    @property
    def total_pages(self) -> int:
        return self._total_pages

    @property
    def roster(self) -> list[Student]:
        return list(self._roster)

    def add_split(self, page_index: int) -> None:
        if not (0 <= page_index < self._total_pages):
            raise ValueError(f"Página {page_index} fuera de rango (0-{self._total_pages - 1}).")
        if page_index % 2 != 0:
            # Each exam is assumed to start on an odd physical page (0-indexed even),
            # matching the scanning convention the OCR detector also relies on.
            raise ValueError(f"Página {page_index}: un examen solo puede empezar en una página impar.")
        if page_index in self._boundaries:
            return  # already active -- no change, keep assignments as they are
        self._boundaries = sorted(set(self._boundaries) | {page_index})
        self._reset()

    def remove_split(self, page_index: int) -> None:
        if page_index not in self._boundaries:
            return  # not active -- no change, keep assignments as they are
        self._boundaries = [b for b in self._boundaries if b != page_index]
        self._reset()

    def set_assignment(self, page_index: int, id_alumno: str | None) -> None:
        """Assigns `id_alumno` to the exam starting at `page_index`.

        `id_alumno=None` unassigns `page_index` itself, nothing else.

        Otherwise: if `id_alumno` is currently assigned to a *different*
        active page, that page is stolen from -- left explicitly
        unassigned -- and nothing else changes. Exactly one other page can
        ever be affected, never a cascade: every other page's assignment is
        untouched, by construction (see the invariant noted in __init__).
        The robbed page isn't left empty: it gets its best
        still-free student (still exactly one other page), always doubtful
        -- a page the user didn't touch changed, so it waits for their OK --
        except when the refill gives it back the student the proposal gave
        it, confidently: that's undoing a swap, which shouldn't leave amber
        behind. Only a reading with
        real support, though: under REFILL_MIN_PROBABILITY the robbed page
        is left without a student (red), rather than given a guess.

        Either way `page_index` stops being doubtful: the user chose (or,
        with its current student, confirmed) it.
        """
        if page_index not in self._boundaries:
            raise ValueError(f"Página {page_index} no es un corte activo.")
        self._doubtful.discard(page_index)
        if id_alumno is None:
            self._assignments[page_index] = None
            return
        if id_alumno not in {s.id_alumno for s in self._roster}:
            raise ValueError("Ese estudiante no está en la lista de estudiantes.")
        robada = None
        for otra_pagina, asignado in self._assignments.items():
            if asignado == id_alumno and otra_pagina != page_index:
                self._assignments[otra_pagina] = None
                robada = otra_pagina
                break  # invariant: at most one page ever holds a given student
        self._assignments[page_index] = id_alumno
        if robada is not None:
            ocupados = {a for a in self._assignments.values() if a is not None}
            relleno = self._proposer.best_free(robada, ocupados)
            if relleno is not None:
                p = self._proposer.probability(robada, relleno)
                if p is not None and p < REFILL_MIN_PROBABILITY:
                    relleno = None
            self._assignments[robada] = relleno
            vuelve = relleno is not None and relleno == self._default.get(robada)
            if not vuelve or robada in self._default_doubtful:
                self._doubtful.add(robada)
            else:
                self._doubtful.discard(robada)

    def assignments(self) -> list[ExamAssignment]:
        by_id = {s.id_alumno: s for s in self._roster}
        result = []
        for i, start in enumerate(self._boundaries):
            id_alumno = self._assignments.get(start)
            if id_alumno is None:
                continue  # no student assigned to this split
            student = by_id[id_alumno]
            end = self._boundaries[i + 1] if i + 1 < len(self._boundaries) else self._total_pages
            result.append(
                ExamAssignment(
                    student=student,
                    start_page=start,
                    end_page=end,
                    id_moodle=student.id_moodle,
                )
            )
        return result

    def unassigned_splits(self) -> list[UnassignedSplit]:
        """The flip side of assignments(): active splits that have NO
        resolved student (more active splits than available students
        overall). Lets a caller export this content separately instead of
        silently dropping it, the way assignments() alone would -- it has
        no entry for these pages at all."""
        result = []
        for i, start in enumerate(self._boundaries):
            if self._assignments.get(start) is not None:
                continue
            end = self._boundaries[i + 1] if i + 1 < len(self._boundaries) else self._total_pages
            result.append(UnassignedSplit(start_page=start, end_page=end))
        return result

    def warnings(self) -> SplitPlanWarnings:
        assignments = self.assignments()
        asignados = {a.student.id_alumno for a in assignments}
        return SplitPlanWarnings(
            sin_id_moodle=[a.student.nombre for a in assignments if a.id_moodle is None],
            sin_examen=sorted(s.nombre for s in self._roster if s.id_alumno not in asignados),
        )

    def split_stats(self) -> dict[int, tuple[int, bool]]:
        """Every split's page count and whether it's an outlier (the same
        rule as stats()), with or without a student: without Moodle's
        tables no exam has one (NoReading), and the splits screen still
        shows each exam's length."""
        fines = [*self._boundaries[1:], self._total_pages]
        largos = {b: f - b for b, f in zip(self._boundaries, fines, strict=True)}
        if not largos:
            return {}
        median = statistics.median(largos.values())
        return {
            b: (n, median > 0 and (n >= _OUTLIER_RATIO * median or n <= median / _OUTLIER_RATIO))
            for b, n in largos.items()
        }

    def stats(self) -> list[ExamStat]:
        assignments = self.assignments()
        if not assignments:
            return []

        median = statistics.median(a.page_count for a in assignments)
        return [
            ExamStat(
                assignment=a,
                is_outlier=median > 0
                and (a.page_count >= _OUTLIER_RATIO * median or a.page_count <= median / _OUTLIER_RATIO),
            )
            for a in assignments
        ]
