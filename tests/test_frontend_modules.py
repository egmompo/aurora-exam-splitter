"""Static checks of the frontend's ES modules (web/static/js/).

CI has no browser, so these catch the breakages a module split makes
likely -- a stale import, a renamed export, an id that no longer exists in
index.html, an import cycle -- without running any JavaScript. No sample data
needed, so they always run in CI.
"""

import re
import shutil
import subprocess
from pathlib import Path

import pytest

from aurora_exam_splitter.web.app import create_app

STATIC = Path(__file__).parent.parent / "aurora_exam_splitter" / "web" / "static"
JS = STATIC / "js"
MODULOS = sorted(JS.glob("*.js"))

IMPORTACION = re.compile(r'import \{([^}]*)\} from "\./([\w-]+\.js)";')
EXPORTACION = re.compile(r"^export (?:async function|function|const|let) ([A-Za-z_$][\w$]*)", re.M)


def _importaciones(ruta: Path) -> dict[str, list[str]]:
    resultado: dict[str, list[str]] = {}
    for nombres, destino in IMPORTACION.findall(ruta.read_text(encoding="utf-8")):
        resultado.setdefault(destino, []).extend(n.strip() for n in nombres.split(",") if n.strip())
    return resultado


def test_cada_importacion_apunta_a_un_nombre_exportado():
    exportados = {m.name: set(EXPORTACION.findall(m.read_text(encoding="utf-8"))) for m in MODULOS}
    for modulo in MODULOS:
        for destino, nombres in _importaciones(modulo).items():
            assert destino in exportados, f"{modulo.name} imports missing module {destino}"
            faltan = set(nombres) - exportados[destino]
            assert not faltan, f"{modulo.name} imports {faltan} not exported by {destino}"


# And the other way round: a module exports only what another imports (an
# export nobody uses is dead code that looks alive). main.js is the entry.
def test_cada_exportacion_se_importa_en_algun_modulo():
    importados: dict[str, set[str]] = {}
    for modulo in MODULOS:
        for destino, nombres in _importaciones(modulo).items():
            importados.setdefault(destino, set()).update(nombres)
    for modulo in MODULOS:
        sobran = set(EXPORTACION.findall(modulo.read_text(encoding="utf-8"))) - importados.get(modulo.name, set())
        assert not sobran, f"{modulo.name} exports {sobran}, which no module imports"


def test_sin_ciclos_de_importacion():
    grafo = {m.name: set(_importaciones(m)) for m in MODULOS}

    def visitar(nodo, pila):
        assert nodo not in pila, "import cycle: " + " -> ".join([*pila, nodo])
        for siguiente in grafo[nodo]:
            visitar(siguiente, [*pila, nodo])

    for nodo in grafo:
        visitar(nodo, [])


def test_los_ids_usados_existen_en_index_html():
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    ids_html = set(re.findall(r'id="([^"]+)"', html))
    for modulo in MODULOS:
        # literal ids only -- template-literal ones like `drop-${tipo}` are built at runtime
        for id_usado in re.findall(r'getElementById\("([^"]+)"\)', modulo.read_text(encoding="utf-8")):
            assert id_usado in ids_html, f"{modulo.name} looks up #{id_usado}, missing from index.html"


def test_index_carga_main_como_modulo():
    # Also guards the checks above: an empty glob would let them all pass.
    assert (JS / "main.js") in MODULOS and len(MODULOS) > 5
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    assert '<script type="module" src="/static/js/main.js"></script>' in html


def test_los_modulos_se_sirven_como_javascript():
    # Browsers refuse module scripts served as text/plain (as some Windows
    # registries map .js) -- web/app.py registers the type explicitly.
    app, state = create_app()
    try:
        respuesta = app.test_client().get("/static/js/main.js")
        assert respuesta.status_code == 200
        assert respuesta.mimetype == "text/javascript"
    finally:
        state.cleanup()


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js no está instalado")
@pytest.mark.parametrize("modulo", MODULOS, ids=lambda m: m.name)
def test_cada_modulo_es_javascript_valido(modulo, tmp_path):
    # A syntax error (e.g. a variable declared twice) stops the module from
    # loading at all -- a blank page -- and nothing else here would notice:
    # the checks above read the source with regexes. Copied as .mjs so Node
    # always parses it as an ES module.
    copia = tmp_path / (modulo.stem + ".mjs")
    copia.write_text(modulo.read_text(encoding="utf-8"), encoding="utf-8")
    resultado = subprocess.run(["node", "--check", str(copia)], capture_output=True, text=True)
    assert resultado.returncode == 0, resultado.stderr


# The in-app help's texts (textos-ayuda.js): every warning given an ⓘ has
# its explanation and every explanation is used; every screen with help
# exists; every "Señálamelo" id is in the page. A renamed warning or
# screen otherwise leaves a dead ⓘ or a help panel pointing at nothing.
def _textos_ayuda() -> str:
    return (JS / "textos-ayuda.js").read_text(encoding="utf-8")


def _bloque(texto: str, nombre: str) -> str:
    inicio = texto.index(f"export const {nombre} = {{")
    return texto[inicio : texto.index("\n};", inicio)]


def test_cada_aviso_con_su_explicacion_y_viceversa():
    explicaciones = set(re.findall(r'^  "([\w-]+)": \{', _bloque(_textos_ayuda(), "EXPLICACIONES"), re.M))
    usadas: set[str] = set()
    for modulo in MODULOS:
        texto = modulo.read_text(encoding="utf-8")
        usadas |= set(re.findall(r'conExplicacion\(\w+, "([\w-]+)"\)', texto))
        # a key chosen at run time: every literal in the expression counts
        for expresion in re.findall(r"conExplicacion\(\w+, ([^)]*\?[^)]*)\)", texto):
            usadas |= set(re.findall(r'"([\w-]+)"', expresion))
        # revision.js passes the key as a card line's 4th field
        if modulo.name == "revision.js":
            usadas |= set(re.findall(r'"((?:no-parece|parece|portada|paginas|antes)-[\w-]+)"', texto))
    assert usadas, "no conExplicacion() call found: the check is broken"
    assert usadas - explicaciones == set(), f"warnings without an explanation: {usadas - explicaciones}"
    assert explicaciones - usadas == set(), f"explanations no warning uses: {explicaciones - usadas}"


def test_la_ayuda_de_cada_pantalla_apunta_a_lo_que_existe():
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    ids_html = set(re.findall(r'id="([^"]+)"', html))
    ayuda = _bloque(_textos_ayuda(), "AYUDA")
    pasos = re.findall(r'^  "(paso-[\w-]+)": \{', ayuda, re.M)
    assert pasos and set(pasos) <= ids_html, f"help for screens not in index.html: {set(pasos) - ids_html}"
    # each thing to point at has the short name the pointing notice uses
    assert len(re.findall(r"selector: ", ayuda)) == len(re.findall(r'nombre: "', ayuda))
    # and what it points at, or highlights on hover, is in the page
    for selector in re.findall(r'(?:selector|resaltar|mostrarSi): "([^"]+)"', ayuda):
        for id_usado in re.findall(r"#([\w-]+)", selector):
            assert id_usado in ids_html, f"the help points at #{id_usado}, missing from index.html"


# The Moodle guides: every link (data-guia in the page, `guia` on a help
# item) names a guide, every guide's screenshot is in
# static/ayuda/, and every screenshot there is used -- by a guide or by
# the tutorial, whose pictures must exist too.
def test_las_guias_de_moodle_y_sus_capturas():
    textos = _textos_ayuda()
    guias = set(re.findall(r'^  "([\w-]+)": \{', _bloque(textos, "GUIAS"), re.M))
    assert guias, "no guide found: the check is broken"
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    enlazadas = set(re.findall(r'data-guia="([\w-]+)"', html))
    enlazadas |= set(re.findall(r'guia: "([\w-]+)"', _bloque(textos, "AYUDA")))
    assert enlazadas - guias == set(), f"links to missing guides: {enlazadas - guias}"
    assert guias - enlazadas == set(), f"guides nothing opens: {guias - enlazadas}"

    carpeta = STATIC / "ayuda"
    en_guias = set(re.findall(r'imagen: "([\w-]+)"', _bloque(textos, "GUIAS")))
    hay = {f.stem for f in carpeta.glob("*.webp")}
    assert en_guias - hay == set(), f"screenshots missing from static/ayuda: {en_guias - hay}"
    tutorial = (STATIC.parents[2] / "docs" / "TUTORIAL.md").read_text(encoding="utf-8")
    en_tutorial = set(re.findall(r"web/static/ayuda/([\w-]+)\.webp", tutorial))
    assert en_tutorial - hay == set(), f"tutorial pictures missing: {en_tutorial - hay}"
    assert hay - en_guias - en_tutorial == set(), f"unused screenshots: {hay - en_guias - en_tutorial}"


def test_solo_configuracion_toca_el_almacenamiento_del_navegador():
    """configuracion.js is the one module that touches localStorage (its
    keys listed once, reads and writes that never throw)."""
    fuera = [m.name for m in MODULOS
             if m.name != "configuracion.js" and "localStorage" in m.read_text(encoding="utf-8")]
    assert not fuera, f"use configuracion.js (CLAVES, leer, guardar) instead: {fuera}"
