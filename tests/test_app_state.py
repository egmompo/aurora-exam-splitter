import copy
import dataclasses
import threading
import time

import pytest

from aurora_exam_splitter.web import state as state_module
from aurora_exam_splitter.web.registro import Tipo
from aurora_exam_splitter.web.state import STAGE_DONE, STAGE_IDLE, AppState


@pytest.fixture
def nuevo_estado():
    """Builds AppState instances and removes each one's per-run temp dir
    afterwards -- otherwise every test run leaked one into the OS temp dir."""
    creados = []

    def _crear():
        estado = AppState()
        creados.append(estado)
        return estado

    yield _crear
    for estado in creados:
        estado.cleanup()


def test_get_ocr_engine_builds_only_once_under_concurrency(monkeypatch, nuevo_estado):
    build_count = 0
    build_lock = threading.Lock()

    def fake_build_ocr_engine():
        nonlocal build_count
        with build_lock:
            build_count += 1
        time.sleep(0.05)  # simulate slow model loading, widen the race window
        return object()

    monkeypatch.setattr(state_module, "build_ocr_engine", fake_build_ocr_engine)

    app_state = nuevo_estado()
    results = []

    def call_get_ocr_engine():
        results.append(app_state.get_ocr_engine())

    threads = [threading.Thread(target=call_get_ocr_engine) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert build_count == 1
    assert len({id(r) for r in results}) == 1  # every caller got the same instance


def test_reset_upload_bumps_generation_and_clears_run_state(nuevo_estado):
    app_state = nuevo_estado()
    app_state.plan = object()
    app_state.thumbnails = {0: b"fake-png"}
    app_state.set_progress({"etapa": STAGE_DONE})
    starting_generation = app_state.upload_generation

    app_state.reset_upload()

    assert app_state.upload_generation == starting_generation + 1
    assert app_state.plan is None
    assert app_state.thumbnails == {}
    assert app_state.get_progress() == {"etapa": STAGE_IDLE}


def test_progress_get_set_roundtrip(nuevo_estado):
    app_state = nuevo_estado()
    app_state.set_progress({"etapa": "ocr", "actual": 3, "total": 10})

    assert app_state.get_progress() == {"etapa": "ocr", "actual": 3, "total": 10}


def test_stop_detection_makes_the_job_stale_and_waits_for_it(nuevo_estado):
    """«Cancelar» while analysing: the job's generation goes stale (its next
    progress check stops it) and stop_detection returns only once it has,
    so the next analysis starts clean."""
    estado = nuevo_estado()
    generacion = estado.upload_generation
    terminado = threading.Event()

    def trabajo():
        while estado.upload_generation == generacion:  # one "page" at a time
            time.sleep(0.01)
        time.sleep(0.05)  # the page being read when it went stale...
        estado.set_progress({"etapa": "ocr", "actual": 5, "total": 10})  # ...reports once more
        terminado.set()

    estado.detection_thread = threading.Thread(target=trabajo, daemon=True)
    estado.detection_thread.start()
    estado.set_progress({"etapa": "ocr", "actual": 3, "total": 10})
    estado.stop_detection()
    assert terminado.is_set()
    assert estado.get_progress() == {"etapa": STAGE_IDLE}
    estado.stop_detection()  # nothing running: harmless


def test_forget_exam_survives_reset_upload_until_asked(nuevo_estado):
    estado = nuevo_estado()
    estado.enunciado_recordado = {"reverso_portada": False}
    estado.reset_upload()
    assert estado.enunciado_recordado == {"reverso_portada": False}  # the next group of the same exam
    estado.forget_exam()
    assert estado.enunciado_recordado == {}


def test_reset_upload_puts_every_upload_field_back_to_its_default(nuevo_estado):
    """Every field declared on UploadState (ReviewState's included) goes
    back to its default -- a new field is reset with nothing else to add --
    while what outlives an upload stays."""
    estado = nuevo_estado()
    limpio = state_module.UploadState()
    for f in dataclasses.fields(state_module.UploadState):
        if f.name not in ("pdf", "plan", "paginas_blanco"):  # need real objects; covered below as None
            setattr(estado, f.name, {"x": 1} if isinstance(getattr(limpio, f.name), dict) else ["x"])
    estado.enunciado_recordado = {"reverso_portada": False}
    estado.numero_deshacer = 7
    estado.reset_upload()
    for f in dataclasses.fields(state_module.UploadState):
        assert getattr(estado, f.name) == getattr(limpio, f.name), f.name
    assert estado.enunciado_recordado == {"reverso_portada": False} and estado.numero_deshacer == 7


def test_undo_restores_every_review_field(nuevo_estado):
    """review_snapshot / restore_review walk ReviewState's fields: each one
    changed after the copy comes back as it was (a new review field is
    undoable with nothing else to add)."""
    estado = nuevo_estado()
    nombres = [f.name for f in dataclasses.fields(state_module.ReviewState)
               if f.name not in ("plan", "paginas_blanco", "decisiones")]  # their own snapshots: the web tests
    for k, nombre in enumerate(nombres):
        valor = getattr(estado, nombre)
        valor.update({k: 0.5} if isinstance(valor, dict) else {k})
    antes = {n: copy.deepcopy(getattr(estado, n)) for n in nombres}
    estado.decisiones.decidir(Tipo.MODELO, 0, "Modelo B", "Modelo A")
    copia = estado.review_snapshot()
    for nombre in nombres:
        getattr(estado, nombre).clear()  # in place: the copy mustn't share it
    estado.decisiones.decidir(Tipo.MODELO, 4, None)
    estado.decisiones.anular(Tipo.MODELO, "al cambiar los cortes")
    estado.restore_review(copia)
    assert {n: getattr(estado, n) for n in nombres} == antes
    assert estado.decisiones.valores(Tipo.MODELO) == {0: "Modelo B"} and estado.decisiones.anuladas == []
