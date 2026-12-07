"""docs/development/ARCHITECTURE.md stays true to the code: its generated parts match
(tests/architecture_map.py), and every module and route is described."""

import re

import architecture_map as mapa

TEXTO = mapa.DOC.read_text(encoding="utf-8")


def _sin_generado(texto: str) -> str:
    for nombre in mapa.BLOQUES:
        antes, resto = texto.split(f"<!-- generated:{nombre} -->", 1)
        texto = antes + resto.split(f"<!-- /generated:{nombre} -->", 1)[1]
    return texto


def test_las_partes_generadas_estan_al_dia():
    assert mapa.regenerar(TEXTO) == TEXTO, "run: .venv/bin/python tests/architecture_map.py"


def test_cada_modulo_python_esta_descrito():
    escrito = _sin_generado(TEXTO)
    # By name, or by its path below core/ or web/ (two modelos.py: web/ and web/rutas/).
    faltan = [p.name for p in mapa.modulos_python()
              if f"`{p.name}`" not in escrito
              and f"`{p.relative_to(mapa.PAQUETE).relative_to(p.relative_to(mapa.PAQUETE).parts[0]).as_posix()}`"
              not in escrito]
    assert not faltan, f"describe them in docs/development/ARCHITECTURE.md section 3: {faltan}"


def test_cada_modulo_js_esta_descrito():
    escrito = _sin_generado(TEXTO)
    faltan = [m for m in mapa.modulos_js() if f"`{m}.js`" not in escrito]
    assert not faltan, f"describe them in docs/development/ARCHITECTURE.md section 3: {faltan}"


def test_cada_ruta_de_la_api_aparece_en_el_recorrido():
    escrito = _sin_generado(TEXTO)
    faltan = [
        ruta for _, ruta, _ in mapa.rutas()
        if ruta != "/" and not re.search(re.escape(ruta.split("<")[0].rstrip("/")) + r"[`/ ,?]", escrito)
    ]
    assert not faltan, f"add them to docs/development/ARCHITECTURE.md section 2: {faltan}"
