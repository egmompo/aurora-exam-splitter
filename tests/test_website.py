"""The project's web page (website/): every file it references exists once
assembled, the way .github/workflows/website.yml assembles it, and its
download panels match the release's ZIP names."""

import pathlib
import re

RAIZ = pathlib.Path(__file__).resolve().parent.parent
SITIO = RAIZ / "website"
INDEX = (SITIO / "index.html").read_text(encoding="utf-8")


def _publicado(ruta: str) -> pathlib.Path:
    """Where a path of the published site comes from (website.yml's copy)."""
    if ruta.startswith("imagenes/"):
        return RAIZ / "docs" / ruta
    return SITIO / ruta


def test_cada_archivo_que_usa_la_pagina_existe():
    rutas = re.findall(r'(?:src|href)="([^"#:]+)"', INDEX)
    assert rutas, "no local references found"
    for ruta in rutas:
        assert _publicado(ruta).is_file(), ruta


def test_cada_sistema_tiene_su_boton_su_panel_y_su_descarga():
    workflow = (RAIZ / ".github" / "workflows" / "build.yml").read_text(encoding="utf-8")
    for sistema in ("windows", "macos", "linux"):
        # build.yml names each zip AuroraExamSplitter-<tag>-<label>.zip,
        # which descargas.js finds by its "-<label>.zip" ending.
        assert f'"label":"{sistema}"' in workflow, sistema
        for atributo in ("data-elegir", "data-sistema", "data-descarga", "data-tam"):
            assert f'{atributo}="{sistema}"' in INDEX, (atributo, sistema)


def test_sin_recursos_de_terceros():
    # Nothing loaded from other sites (fonts, scripts, styles): the page
    # only talks to GitHub's API, from descargas.js, for the latest release.
    cargados = re.findall(r'<(?:script|link|img)[^>]+(?:src|href)="(https?://[^"]+)"', INDEX)
    ajenos = [url for url in cargados if not url.startswith("https://egmompo.github.io/aurora-exam-splitter/")]
    assert ajenos == [], ajenos
