"""Every onnxruntime session the app makes has spinning off
(boundary_detector.SPINNING): with it on, OCR ran 3.6x slower on a hybrid
Windows CPU. Loads the real
models, hence slow."""

import numpy as np
import pytest

from aurora_exam_splitter.core.boundary_detector import SPINNING, build_ocr_engine, session_options
from aurora_exam_splitter.core.ctc_scorer import CtcLineScorer

pytestmark = pytest.mark.slow


def test_session_options_turn_spinning_off_unless_asked():
    assert session_options().get_session_config_entry(SPINNING) == "0"
    with pytest.raises(RuntimeError):  # not set at all: onnxruntime's default (on)
        session_options(spinning=True).get_session_config_entry(SPINNING)


def test_the_name_scorer_session_does_not_spin():
    scorer = CtcLineScorer(lambda _p: np.zeros((10, 10, 3), dtype=np.uint8), 0.3)
    assert scorer._session.get_session_options().get_session_config_entry(SPINNING) == "0"


def test_every_ocr_engine_session_does_not_spin(monkeypatch):
    from rapidocr.inference_engine.onnxruntime import main as ort_rapidocr

    vistas = []
    original = ort_rapidocr.InferenceSession

    def espia(*args, **kwargs):
        sesion = original(*args, **kwargs)
        vistas.append(sesion.get_session_options().get_session_config_entry(SPINNING))
        return sesion

    monkeypatch.setattr(ort_rapidocr, "InferenceSession", espia)
    build_ocr_engine()
    assert vistas == ["0", "0", "0"]  # detection, orientation, recognition
    assert ort_rapidocr.InferenceSession is espia  # the wrapper is undone afterwards
