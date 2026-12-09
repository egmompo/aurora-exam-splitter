"""app_version(): the build-stamped tag if present, else pyproject.toml."""

import sys
import types

from aurora_exam_splitter import version as modulo


def test_sin_sello_usa_pyproject_marcado_como_desarrollo(monkeypatch, tmp_path):
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text('[project]\nname = "x"\nversion = "1.2.3"\n')
    monkeypatch.setitem(sys.modules, "aurora_exam_splitter._version", None)  # import fails
    monkeypatch.setattr(modulo, "PYPROJECT", pyproject)
    assert modulo.app_version() == "v1.2.3 (desarrollo)"


def test_sin_sello_ni_pyproject(monkeypatch, tmp_path):
    monkeypatch.setitem(sys.modules, "aurora_exam_splitter._version", None)
    monkeypatch.setattr(modulo, "PYPROJECT", tmp_path / "no-existe.toml")
    assert modulo.app_version() == "desarrollo"


def test_el_sello_de_la_compilacion_manda(monkeypatch):
    sello = types.ModuleType("aurora_exam_splitter._version")
    sello.VERSION = "v9.9.9-beta.1"
    monkeypatch.setitem(sys.modules, "aurora_exam_splitter._version", sello)
    assert modulo.app_version() == "v9.9.9-beta.1"


def test_la_version_del_paquete_de_macos_solo_lleva_numeros(monkeypatch):
    sello = types.ModuleType("aurora_exam_splitter._version")
    sello.VERSION = "v1.4.1-beta.3"
    monkeypatch.setitem(sys.modules, "aurora_exam_splitter._version", sello)
    assert modulo.bundle_version() == "1.4.1"
    monkeypatch.setitem(sys.modules, "aurora_exam_splitter._version", None)
    monkeypatch.setattr(modulo, "app_version", lambda: "desarrollo")
    assert modulo.bundle_version() == "0.0.0"
