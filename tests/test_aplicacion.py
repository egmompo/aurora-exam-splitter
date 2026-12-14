"""web/aplicacion/: the app's actions without Flask -- importable and usable
by another front end (a desktop window, the browser itself)."""

import subprocess
import sys

import pytest

from aurora_exam_splitter.web.aplicacion import cortes, exportar, subir
from aurora_exam_splitter.web.aplicacion.comun import Rechazo
from aurora_exam_splitter.web.state import AppState


def test_el_paquete_no_importa_flask():
    codigo = (
        "import sys, pkgutil, importlib, aurora_exam_splitter.web.aplicacion as a\n"
        "for m in pkgutil.iter_modules(a.__path__):\n"
        "    importlib.import_module(f'{a.__name__}.{m.name}')\n"
        "print(sorted(n for n in sys.modules if n.split('.')[0] in ('flask', 'werkzeug')))\n"
    )
    salida = subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True, check=True).stdout
    assert salida.strip() == "[]"


@pytest.fixture
def state():
    s = AppState()
    yield s
    s.cleanup()


def test_sin_cortes_se_rechaza_con_el_mensaje_de_la_pantalla(state):
    with pytest.raises(Rechazo) as e:
        cortes.anadir_corte(state, 2)
    assert (e.value.mensaje, e.value.status) == ("Todavía no se han detectado los cortes.", 404)


def test_sin_pdf_no_hay_analisis(state):
    with pytest.raises(Rechazo, match="Primero carga los archivos"):
        subir.detectar(state)


def test_un_archivo_que_no_es_pdf_se_rechaza_en_su_casilla(state, tmp_path):
    class Archivo:
        filename = "examenes.docx"

        def save(self, destino):
            raise AssertionError("never saved: refused by its name")

    with pytest.raises(Rechazo) as e:
        subir.subir(state, [Archivo()])
    assert e.value.campo == "pdf"


def test_sin_exportar_no_hay_zip_que_descargar(state):
    with pytest.raises(Rechazo) as e:
        exportar.zip_principal(state)
    assert e.value.status == 404
    exportar.limpiar(state)  # idempotent, nothing to delete
