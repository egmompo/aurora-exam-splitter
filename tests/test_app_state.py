import threading
import time

import pytest

from aurora_exam_splitter.web import state as state_module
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
