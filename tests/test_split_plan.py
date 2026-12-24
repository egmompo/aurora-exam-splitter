import dataclasses

import pytest

from aurora_exam_splitter.core.roster import Student
from aurora_exam_splitter.core.split_plan import NoReading, SplitPlan


def con_moodle(alumnos, mapa):
    """The students with their Moodle number, as the assignment's table gives it."""
    return [dataclasses.replace(s, id_moodle=mapa.get(s.id_alumno)) for s in alumnos]

STUDENTS = [
    Student(id_alumno="1", nombre="Ana Garcia"),
    Student(id_alumno="2", nombre="Luis Perez"),
    Student(id_alumno="3", nombre="Eva Ruiz"),
]
MOODLE_MAP = {"1": "1001", "2": "1002"}  # student 3 deliberately missing


class _EnOrden:
    """A stand-in proposer: the Nth split gets the Nth student, nothing
    doubtful, and a robbed exam gets nobody (no reading to refill it
    from) -- so these tests check SplitPlan's own rules (steal, reset on
    split edits) with a known, simple proposal."""

    zone = None

    def __init__(self, alumnos):
        self.ids = [s.id_alumno for s in alumnos]

    def propose(self, boundaries, total_pages):
        from aurora_exam_splitter.core.split_plan import Proposal

        return Proposal(assignments={p: (self.ids[i] if i < len(self.ids) else None)
                                     for i, p in enumerate(sorted(boundaries))})

    def best_free(self, page, taken):
        return None

    def suggestions(self, page):
        return []

    def probability(self, page, id_alumno):
        return None

    def name_page(self, page, id_alumno):
        return None

    def marks_on_page(self, page, id_alumno):
        return {}

    def by_elimination(self, page, id_alumno):
        return False

    def group_contradiction(self, page, id_alumno):
        return None


def make_plan(boundaries):
    return SplitPlan(total_pages=12, boundaries=boundaries, roster=con_moodle(STUDENTS, MOODLE_MAP),
                     proposer=_EnOrden(STUDENTS))


def test_assignments_pair_boundaries_with_roster_in_order():
    plan = make_plan([0, 4, 8])
    assignments = plan.assignments()

    assert [a.student.id_alumno for a in assignments] == ["1", "2", "3"]
    assert [(a.start_page, a.end_page) for a in assignments] == [(0, 4), (4, 8), (8, 12)]


def test_assignment_without_moodle_id_is_flagged():
    plan = make_plan([0, 4, 8])
    assignments = plan.assignments()

    assert assignments[2].id_moodle is None
    assert assignments[0].id_moodle == "1001"


def test_more_students_than_detected_exams_stops_early():
    plan = make_plan([0, 4])  # only 2 boundaries for 3 students
    assignments = plan.assignments()

    assert len(assignments) == 2


def test_add_split_inserts_and_sorts():
    plan = make_plan([0, 8])
    plan.add_split(4)

    assert plan.boundaries == [0, 4, 8]


def test_add_split_out_of_range_raises():
    plan = make_plan([0])
    with pytest.raises(ValueError):
        plan.add_split(99)


def test_remove_split():
    plan = make_plan([0, 4, 8])
    plan.remove_split(4)

    assert plan.boundaries == [0, 8]


def test_warnings_detect_sin_id_moodle_shows_full_names_not_ids():
    plan = make_plan([0, 4, 8])
    warnings = plan.warnings()

    # student 3 (Eva Ruiz) has no Moodle ID -- shown by name, not by the
    # bare ID, since an ID alone isn't meaningful to a human reviewer
    assert warnings.sin_id_moodle == ["Eva Ruiz"]


def test_warnings_sin_examen_empty_when_everyone_matched():
    plan = make_plan([0, 4, 8])  # 3 boundaries, 3 students -- no shortage
    assert plan.warnings().sin_examen == []


def test_warnings_sin_examen_lists_unmatched_roster_students():
    plan = make_plan([0, 4])  # only 2 boundaries for 3 students
    # Eva Ruiz (3rd in the stand-in's order) never gets matched to any split.
    assert plan.warnings().sin_examen == ["Eva Ruiz"]


def test_warnings_sin_examen_catches_a_steal_displaced_student():
    # Balanced counts (3 boundaries, 3 students) -- but a steal can still
    # displace someone with nowhere else to go.
    plan = make_plan([0, 4, 8])
    plan.set_assignment(0, "3")  # Eva now at page0, overwriting Ana there

    # Ana (the student page0 used to hold) isn't picked up anywhere else --
    # she's simply displaced, with no exam at all now.
    assert plan.warnings().sin_examen == ["Ana Garcia"]


def test_set_assignment_steals_from_wherever_the_student_currently_is():
    plan = make_plan([0, 4, 8])  # default: page0=Ana(1), page4=Luis(2), page8=Eva(3)
    plan.set_assignment(0, "3")  # assign Eva Ruiz to the 1st split instead

    assignments = {a.start_page: a.student.id_alumno for a in plan.assignments()}
    # Exactly one other page is affected -- the one Eva was stolen from
    # (page8) -- and it's left unassigned, not reshuffled onto someone else.
    # page4 (Luis), untouched by this operation, keeps its original student.
    assert assignments == {0: "3", 4: "2"}
    assert 8 not in assignments


def test_snapshot_restores_assignments_doubts_and_splits():
    """Undo puts back exactly what was there -- a doubtful pick doubtful
    again, not re-confirmed -- across a reassignment and a split edit."""
    plan, _ = _plan_leyendo({0: "a", 4: "b", 8: "c"}, dudosas={4})
    copia = plan.snapshot()
    plan.set_assignment(4, "b")  # confirmed
    plan.add_split(2)
    plan.restore(copia)
    assert plan.boundaries == [0, 4, 8] and plan.is_doubtful(4)
    assert {a.start_page: a.student.id_alumno for a in plan.assignments()} == {0: "a", 4: "b", 8: "c"}
    assert plan.decided_pages() == []


def test_set_assignment_unknown_student_raises():
    plan = make_plan([0, 4, 8])
    with pytest.raises(ValueError):
        plan.set_assignment(0, "no-existe")


def test_set_assignment_inactive_page_raises():
    plan = make_plan([0, 4, 8])
    with pytest.raises(ValueError):
        plan.set_assignment(99, "1")


def test_set_assignment_none_unassigns_the_split():
    plan = make_plan([0, 4, 8])
    plan.set_assignment(0, None)

    assignments = {a.start_page: a.student.id_alumno for a in plan.assignments()}
    assert 0 not in assignments
    assert assignments == {4: "2", 8: "3"}  # the other two splits are untouched


def test_add_split_in_the_middle_proposes_again_from_scratch():
    # OCR missed the boundary at page4: Ana got 0..8, Luis got 8..12.
    plan = make_plan([0, 8])
    plan.add_split(4)  # the user restores the missing split mid-sequence

    assignments = {a.start_page: a.student.id_alumno for a in plan.assignments()}
    # Every split follows the (stand-in's) proposal again -- the restored
    # split gets Luis (not the last-proposed Eva), and the one after it
    # isn't shifted.
    assert assignments == {0: "1", 4: "2", 8: "3"}


def test_remove_split_in_the_middle_proposes_again_from_scratch():
    plan = make_plan([0, 2, 4, 8])  # a spurious split at page2
    plan.remove_split(2)

    assignments = {a.start_page: a.student.id_alumno for a in plan.assignments()}
    assert assignments == {0: "1", 4: "2", 8: "3"}


def test_a_split_edit_keeps_the_picks_of_the_exams_it_doesnt_change():
    plan = make_plan([0, 4, 8])
    plan.set_assignment(8, "1")

    plan.add_split(2)  # splits the exam at 0; the one at 8 has the same pages
    assignments = {a.start_page: a.student.id_alumno for a in plan.assignments()}
    # The stand-in proposes in order (0: "1"): "1" stays where the user put it.
    assert assignments == {2: "2", 4: "3", 8: "1"}
    assert plan.decided_pages() == [8] and not plan.is_doubtful(8)


def test_a_split_edit_drops_the_picks_of_the_exams_it_changes():
    plan = make_plan([0, 4, 8])
    plan.set_assignment(8, "1")
    plan.add_split(10)  # the exam at 8 is shorter now: proposed again
    assert plan.decided_pages() == []
    assert {a.start_page: a.student.id_alumno for a in plan.assignments()} == {0: "1", 4: "2", 8: "3"}

    plan.set_assignment(8, "1")
    plan.remove_split(4)  # the exam before a removed split grows; 8 stays
    assert plan.decided_pages() == [8] and plan.boundaries == [0, 8, 10]


def test_an_exam_left_without_a_student_on_purpose_stays_so():
    plan = make_plan([0, 4, 8])
    plan.set_assignment(8, None)
    plan.add_split(2)
    assert 8 not in {a.start_page for a in plan.assignments()}
    # proposed without a student too now (4 splits, 3 students): no work to lose
    assert plan.holds_decision(8) and plan.decided_pages() == []


def test_noop_split_edits_keep_manual_reassignments():
    plan = make_plan([0, 4, 8])
    plan.set_assignment(0, "3")

    plan.add_split(4)  # already active
    plan.remove_split(6)  # not active
    assignments = {a.start_page: a.student.id_alumno for a in plan.assignments()}
    assert assignments == {0: "3", 4: "2"}


def test_more_active_splits_than_students_leaves_the_extra_ones_unresolved():
    plan = make_plan([0, 2, 4, 6])  # 4 boundaries, only 3 students total
    plan.set_assignment(6, "3")  # pin the last student to the LAST split

    assignments = {a.start_page: a.student.id_alumno for a in plan.assignments()}
    # The stand-in's proposal: page6 had no student (3 students, 4 splits).
    # Stealing Eva from page4 leaves page4 unassigned instead.
    assert assignments == {0: "1", 2: "2", 6: "3"}
    assert 4 not in assignments


def test_unassigned_splits_is_empty_when_everyone_fits():
    plan = make_plan([0, 4, 8])  # 3 boundaries, 3 students -- no shortage
    assert plan.unassigned_splits() == []


def test_unassigned_splits_lists_the_ones_with_no_student():
    plan = make_plan([0, 2, 4, 6])  # 4 boundaries, only 3 students
    unresolved = plan.unassigned_splits()

    assert [(u.start_page, u.end_page) for u in unresolved] == [(6, 12)]


def test_unassigned_splits_reflects_a_steal_caused_orphan():
    plan = make_plan([0, 4, 8])
    plan.set_assignment(0, "3")  # steals Eva from page8, orphaning it

    unresolved = plan.unassigned_splits()
    assert [(u.start_page, u.end_page) for u in unresolved] == [(8, 12)]


def test_stats_flags_outlier_page_counts():
    # pages: student1 2..4(2pp), student2 4..6(2pp), student3 6..12(6pp);
    # 6pp is >2x the 2pp median -> outlier (likely a missed/merged split).
    plan = SplitPlan(total_pages=12, boundaries=[2, 4, 6], roster=con_moodle(STUDENTS, MOODLE_MAP),
                     proposer=_EnOrden(STUDENTS))
    stats = plan.stats()

    assert [s.assignment.page_count for s in stats] == [2, 2, 6]
    assert [s.is_outlier for s in stats] == [False, False, True]


def test_stats_flags_a_half_length_exam_too():
    # 2pp against a 4pp median: an exam cut in two by a spurious split.
    # (The old |count - median| / median >= 1 rule could only flag the long
    # side: a short exam would have needed 0 pages.)
    alumnos = [Student(str(i), f"Alumno {i}", id_moodle=str(i)) for i in range(5)]
    plan = SplitPlan(total_pages=18, boundaries=[0, 4, 8, 12, 14], roster=alumnos, proposer=_EnOrden(alumnos))
    stats = plan.stats()

    assert [s.assignment.page_count for s in stats] == [4, 4, 4, 2, 4]
    assert [s.is_outlier for s in stats] == [False, False, False, True, False]


def test_stats_does_not_flag_ordinary_length_variation():
    # 6pp vs a 4pp median is legitimately longer (e.g. a different exam
    # model), not a 2x+ jump -> must NOT be flagged as an outlier.
    plan = SplitPlan(total_pages=28, boundaries=[0, 4, 8, 12, 16, 22], roster=con_moodle(STUDENTS * 2, MOODLE_MAP),
                     proposer=_EnOrden(STUDENTS * 2))
    stats = plan.stats()

    assert [s.assignment.page_count for s in stats] == [4, 4, 4, 4, 6, 6]
    assert all(not s.is_outlier for s in stats)


def test_decided_pages():
    plan = make_plan([0, 4, 8])
    assert plan.decided_pages() == []

    plan.set_assignment(0, "3")
    assert plan.decided_pages() == [0]

    plan.add_split(2)  # a split edit proposes again
    assert plan.decided_pages() == []


def test_reassigning_back_to_the_proposal_is_not_manual():
    plan = make_plan([0, 4, 8])
    plan.set_assignment(0, "3")
    plan.set_assignment(0, "1")
    plan.set_assignment(8, "3")  # every split back to its proposed student
    assert plan.decided_pages() == []


# ---------------------------------------------------------------------------
# The names read: the default comes from the proposer
# ---------------------------------------------------------------------------


class _ProponenteFalso:
    """Proposes by a fixed page -> student table; pages listed in `dudosas`
    come back doubtful; best_free returns the first free id in `orden`."""

    zone = None

    def __init__(self, tabla, dudosas=(), orden=("a", "b", "c", "d")):
        self.tabla, self.dudosas, self.orden = tabla, set(dudosas), orden
        self.llamadas = 0

    def propose(self, boundaries, total_pages):
        from aurora_exam_splitter.core.split_plan import Proposal

        self.llamadas += 1
        return Proposal(assignments={p: self.tabla.get(p) for p in boundaries},
                        doubtful=self.dudosas & set(boundaries))

    def best_free(self, page, taken):
        return next((i for i in self.orden if i not in taken), None)

    def suggestions(self, page):
        return []

    def probability(self, page, id_alumno):
        return None



def _plan_leyendo(tabla, dudosas=(), boundaries=(0, 4, 8)):
    alumnos = [Student(i, f"Alumno {i.upper()}") for i in ("a", "b", "c", "d")]
    proponente = _ProponenteFalso(tabla, dudosas)
    plan = SplitPlan(
        total_pages=12,
        boundaries=list(boundaries),
        roster=con_moodle(alumnos, {i: f"m{i}" for i in "abcd"}),
        proposer=proponente,
    )
    return plan, proponente


def test_reading_names_starts_from_the_proposal_with_its_doubtful_picks():
    plan, _ = _plan_leyendo({0: "c", 4: "a", 8: "b"}, dudosas={8})
    assert [(a.start_page, a.student.id_alumno) for a in plan.assignments()] == [(0, "c"), (4, "a"), (8, "b")]
    assert plan.is_doubtful(8) and not plan.is_doubtful(0)
    assert plan.decided_pages() == []


def test_reading_names_confirming_clears_doubtful_and_counts_as_manual():
    plan, _ = _plan_leyendo({0: "c", 4: "a", 8: "b"}, dudosas={8})
    plan.set_assignment(8, "b")  # "confirm this one": same student
    assert not plan.is_doubtful(8)
    assert plan.decided_pages() == [8]  # a split edit there would lose that confirmation


def test_reading_names_steal_refills_the_robbed_exam_with_a_free_student_marked_doubtful():
    plan, _ = _plan_leyendo({0: "c", 4: "a", 8: "b"})
    plan.set_assignment(0, "a")  # takes "a" from page 4; "c" (page 0's) is now free
    asignado = {a.start_page: a.student.id_alumno for a in plan.assignments()}
    assert asignado[0] == "a"
    assert asignado[4] == "c"  # best free (proposer order a, b, c, d: a and b taken)
    assert asignado[8] == "b"  # untouched: still exactly one other page affected
    assert plan.is_doubtful(4) and not plan.is_doubtful(0)


def test_reading_names_split_edit_proposes_again_for_the_new_splits():
    plan, proponente = _plan_leyendo({0: "c", 4: "a", 8: "b", 6: "d"})
    plan.set_assignment(0, "b")
    plan.add_split(6)
    assert proponente.llamadas == 2
    # The user's pick stays; the exam it takes "b" from gets its best free one, to confirm.
    assert {a.start_page: a.student.id_alumno for a in plan.assignments()} == {0: "b", 4: "a", 6: "d", 8: "c"}
    assert plan.decided_pages() == [0] and plan.is_doubtful(8) and not plan.is_doubtful(0)


def test_reading_names_lists_the_moodle_students_without_an_exam():
    # The roster is the whole Moodle export (4), only 3 exams: not a problem.
    plan, _ = _plan_leyendo({0: "c", 4: "a", 8: "b"})
    assert plan.warnings().sin_examen == ["Alumno D"]


def test_reading_names_a_refill_is_doubtful_unless_it_restores_the_proposal():
    # Two exams whose students the reading is sure of: swapping them by
    # hand and back must leave both clean (a refill was always amber before).
    # Any other refill waits for confirmation, however sure the reading:
    # the user didn't touch that exam.
    alumnos = [Student(i, f"Alumno {i.upper()}") for i in ("a", "b")]
    proponente = _ProponenteFalso({0: "a", 4: "b"}, orden=("a", "b"))  # both proposals sure
    plan = SplitPlan(total_pages=8, boundaries=[0, 4], roster=con_moodle(alumnos, {"a": "1", "b": "2"}),
                     proposer=proponente)
    plan.set_assignment(0, "b")  # take b's student: page 4 refilled with a, which the reading doesn't back
    assert plan.is_doubtful(4)
    plan.set_assignment(0, "a")  # back: page 4 refilled with b, which it's sure of
    assert {a.start_page: a.student.id_alumno for a in plan.assignments()} == {0: "a", 4: "b"}
    assert not plan.is_doubtful(0) and not plan.is_doubtful(4)


def test_reading_names_a_refill_without_real_support_leaves_the_exam_empty():
    # Once the plausible readings are taken, the best free one can be a
    # guess: under REFILL_MIN_PROBABILITY the robbed exam stays empty (red).
    from aurora_exam_splitter.core.split_plan import REFILL_MIN_PROBABILITY

    class _ConProbabilidad(_ProponenteFalso):
        def __init__(self, *args, probabilidades, **kwargs):
            super().__init__(*args, **kwargs)
            self.probabilidades = probabilidades

        def probability(self, page, id_alumno):
            return self.probabilidades.get((page, id_alumno), 0.0)

    alumnos = [Student(i, f"Alumno {i.upper()}") for i in ("a", "b", "c")]
    for p_relleno, esperado in ((REFILL_MIN_PROBABILITY - 0.01, None), (REFILL_MIN_PROBABILITY, "c")):
        proponente = _ConProbabilidad({0: "a", 4: "b"}, orden=("c", "a", "b"), probabilidades={(4, "c"): p_relleno})
        plan = SplitPlan(total_pages=8, boundaries=[0, 4], roster=con_moodle(alumnos, {i: i for i in "abc"}),
                         proposer=proponente)
        plan.set_assignment(0, "b")  # robs page 4; its best free reading is "c"
        asignado = {a.start_page: a.student.id_alumno for a in plan.assignments()}
        assert asignado.get(4) == esperado
        assert ([u.start_page for u in plan.unassigned_splits()] == [4]) == (esperado is None)


def test_reading_names_a_sure_refill_that_is_not_the_proposal_still_needs_confirming():
    alumnos = [Student(i, f"Alumno {i.upper()}") for i in ("a", "b", "c")]
    # page 4 proposed "b" (surely); once b is taken its best free reading is "c"
    proponente = _ProponenteFalso({0: "a", 4: "b"}, orden=("c", "a", "b"))
    plan = SplitPlan(total_pages=8, boundaries=[0, 4], roster=con_moodle(alumnos, {i: i for i in "abc"}),
                     proposer=proponente)
    plan.set_assignment(0, "b")  # robs page 4, refilled with "c": sure, but not what it had
    assert {a.start_page: a.student.id_alumno for a in plan.assignments()}[4] == "c"
    assert plan.is_doubtful(4)


def test_without_moodle_tables_no_student_but_every_split_has_its_length():
    """No Moodle table (NoReading): every split stays without a student,
    nothing doubtful, and split_stats() still gives each exam's length and
    outlier flag -- the splits screen shows them (no assignments to count
    from)."""
    plan = SplitPlan(total_pages=20, boundaries=[0, 4, 8, 16], roster=[], proposer=NoReading())
    assert plan.assignments() == []
    assert [s.start_page for s in plan.unassigned_splits()] == [0, 4, 8, 16]
    assert not any(plan.is_doubtful(p) for p in plan.boundaries)
    assert plan.split_stats() == {0: (4, False), 4: (4, False), 8: (8, True), 16: (4, False)}


def test_de_donde_sale_cada_estudiante():
    alumnos = [Student(i, f"Alumno {i.upper()}") for i in ("a", "b", "c")]

    class _ConDudas(_EnOrden):
        def propose(self, boundaries, total_pages):
            from aurora_exam_splitter.core.split_plan import Proposal

            return Proposal(assignments={0: "a", 4: "b", 8: None}, doubtful={4})

    plan = SplitPlan(total_pages=12, boundaries=[0, 4, 8], roster=alumnos, proposer=_ConDudas(alumnos))
    assert [plan.assignment_origin(p) for p in (0, 4, 8)] == ["read", "doubtful", None]
    plan.set_assignment(4, "b")  # confirmed as it is
    plan.set_assignment(8, "c")  # chosen by hand
    assert [plan.assignment_origin(p) for p in (0, 4, 8)] == ["read", "confirmed", "manual"]
