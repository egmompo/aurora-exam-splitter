import os
import time
from pathlib import Path

from aurora_exam_splitter.web.state import WORK_DIR_PREFIX, limpiar_directorios_huerfanos


def _crear_directorio_con_edad(base: Path, nombre: str, antiguedad_segundos: float) -> Path:
    ruta = base / nombre
    ruta.mkdir()
    marca = time.time() - antiguedad_segundos
    os.utime(ruta, (marca, marca))
    return ruta


def test_elimina_solo_directorios_antiguos_con_el_prefijo(tmp_path, monkeypatch):
    import tempfile

    monkeypatch.setattr(tempfile, "gettempdir", lambda: str(tmp_path))

    viejo = _crear_directorio_con_edad(tmp_path, f"{WORK_DIR_PREFIX}viejo", 3 * 60 * 60)
    reciente = _crear_directorio_con_edad(tmp_path, f"{WORK_DIR_PREFIX}reciente", 60)
    otro_prefijo = _crear_directorio_con_edad(tmp_path, "otra_cosa_viejo", 3 * 60 * 60)

    limpiar_directorios_huerfanos(excluir=Path("/no/existe"), umbral_segundos=60 * 60)

    assert not viejo.exists()
    assert reciente.exists()
    assert otro_prefijo.exists()  # no tiene el prefijo, no se toca


def test_no_elimina_el_directorio_excluido_aunque_sea_antiguo(tmp_path, monkeypatch):
    import tempfile

    monkeypatch.setattr(tempfile, "gettempdir", lambda: str(tmp_path))

    propio = _crear_directorio_con_edad(tmp_path, f"{WORK_DIR_PREFIX}actual", 3 * 60 * 60)

    limpiar_directorios_huerfanos(excluir=propio, umbral_segundos=60 * 60)

    assert propio.exists()
