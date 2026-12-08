"""Generated parts of docs/development/ARCHITECTURE.md, read from the code itself so
they can't drift: the Python and JavaScript module dependency graphs and
the API routes with the frontend modules that call them.

    .venv/bin/python tests/architecture_map.py      # rewrite them in place

tests/test_architecture_doc.py fails when the file is out of date (or
when a module or route has no hand-written description).
"""

import ast
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
PAQUETE = RAIZ / "aurora_exam_splitter"
JS = PAQUETE / "web" / "static" / "js"
RUTAS = PAQUETE / "web" / "rutas"
# Blueprints in screen order, as create_app registers them.
ORDEN_RUTAS = ["sistema", "subir", "cortes", "modelos", "asignacion", "limpieza", "exportar", "deshacer"]
DOC = RAIZ / "docs" / "development" / "ARCHITECTURE.md"

# Leaf helpers almost every module imports: drawn once as a note, not as
# arrows, so the graph stays readable.
JS_COMUNES = {"estado", "iconos"}


def modulos_python() -> list[Path]:
    """Every module with code (not __init__/_version), package-relative."""
    return sorted(
        p for p in PAQUETE.rglob("*.py")
        if p.name not in {"__init__.py", "_version.py"} and "static" not in p.parts
    )


def _nombre(p: Path) -> str:
    return ".".join(p.relative_to(PAQUETE).with_suffix("").parts)


def dependencias_python() -> dict[str, set[str]]:
    """module -> internal modules it imports (top-level or in functions)."""
    nombres = {_nombre(p) for p in modulos_python()}
    deps: dict[str, set[str]] = {}
    for p in modulos_python():
        yo = _nombre(p)
        paquete = yo.split(".")[:-1]
        usados: set[str] = set()
        for nodo in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
            if not isinstance(nodo, ast.ImportFrom):
                continue
            if nodo.level:
                base = paquete[: len(paquete) - (nodo.level - 1)]
            elif nodo.module and nodo.module.startswith("aurora_exam_splitter"):
                base = []
            else:
                continue
            modulo = (nodo.module or "").removeprefix("aurora_exam_splitter").lstrip(".")
            ruta = [*base, *modulo.split(".")] if modulo else base
            for alias in nodo.names:  # "from . import cover_look" names a module
                candidato = ".".join([*ruta, alias.name])
                if candidato in nombres:
                    usados.add(candidato)
                elif ".".join(ruta) in nombres:
                    usados.add(".".join(ruta))
        deps[yo] = usados - {yo}
    return deps


def modulos_js() -> list[str]:
    return sorted(p.stem for p in JS.glob("*.js"))


def dependencias_js() -> dict[str, set[str]]:
    return {
        m: set(re.findall(r'from "\./([\w-]+)\.js"', (JS / f"{m}.js").read_text(encoding="utf-8")))
        for m in modulos_js()
    }


def rutas() -> list[tuple[str, str, str]]:
    """(method, path, handler as module.function) for every route in
    web/rutas/, by Blueprint (screen order), each in file order."""
    resultado = []
    for modulo in ORDEN_RUTAS + sorted(p.stem for p in RUTAS.glob("*.py") if p.stem not in ORDEN_RUTAS):
        texto = (RUTAS / f"{modulo}.py").read_text(encoding="utf-8")
        # The decorators between too, with their arguments.
        patron = r'@bp\.(get|post)\("([^"]+)"\)\s*\n(?:\s*@\w+(?:\([^)]*\))?\s*\n)*\s*def (\w+)'
        resultado += [(m, r, f"{modulo}.{f}") for m, r, f in re.findall(patron, texto)]
    return resultado


def llamadores(ruta: str) -> list[str]:
    """Frontend modules that call this route (exact path, or its prefix
    before a `<param>` or a query string). "/" is the page itself."""
    if ruta == "/":
        return []
    fija = ruta.split("<")[0]
    patron = re.compile(r'["`]' + re.escape(fija) + (r'["`?$]' if fija == ruta else ""))
    return [m for m in modulos_js() if patron.search((JS / f"{m}.js").read_text(encoding="utf-8"))]


def _id(nombre: str) -> str:
    return re.sub(r"\W", "_", nombre)


def grafo_python() -> str:
    deps = dependencias_python()
    grupos: dict[str, list[str]] = {}
    for m in deps:
        grupos.setdefault(m.split(".")[0] if "." in m else "entrada", []).append(m)
    lineas = ["```mermaid", "flowchart LR"]
    for grupo, titulo in (("entrada", "entry points"), ("web", "web/"), ("core", "core/")):
        lineas.append(f'  subgraph {grupo}["{titulo}"]')
        lineas += [f'    {_id(m)}["{m.split(".")[-1]}"]' for m in sorted(grupos.get(grupo, []))]
        lineas.append("  end")
    for m in sorted(deps):
        lineas += [f"  {_id(m)} --> {_id(d)}" for d in sorted(deps[m])]
    lineas.append("```")
    return "\n".join(lineas)


def grafo_js() -> str:
    deps = dependencias_js()
    lineas = ["```mermaid", "flowchart LR"]
    lineas += [f'  {_id(m)}["{m}.js"]' for m in modulos_js() if m not in JS_COMUNES]
    for m in modulos_js():
        lineas += [f"  {_id(m)} --> {_id(d)}" for d in sorted(deps[m] - JS_COMUNES)]
    lineas.append("```")
    usan = {c: sorted(m for m in modulos_js() if c in deps[m]) for c in sorted(JS_COMUNES)}
    lineas.append("")
    lineas += [f"Not drawn: `{c}.js`, imported by {', '.join(f'`{m}`' for m in u)}." for c, u in usan.items()]
    return "\n".join(lineas)


def tabla_rutas() -> str:
    lineas = ["| Method | Route | Handler (`web/rutas/`) | Called from |", "|---|---|---|---|"]
    for metodo, ruta, funcion in rutas():
        quien = ", ".join(f"`{m}.js`" for m in llamadores(ruta)) or ("the browser" if ruta == "/" else "--")
        lineas.append(f"| {metodo.upper()} | `{ruta}` | `{funcion}` | {quien} |")
    return "\n".join(lineas)


BLOQUES = {"python-deps": grafo_python, "js-deps": grafo_js, "api-routes": tabla_rutas}


def regenerar(texto: str) -> str:
    for nombre, generar in BLOQUES.items():
        inicio, fin = f"<!-- generated:{nombre} -->", f"<!-- /generated:{nombre} -->"
        if inicio not in texto or fin not in texto:
            raise ValueError(f"{DOC.name} lacks the {inicio} ... {fin} markers")
        antes, resto = texto.split(inicio, 1)
        _, despues = resto.split(fin, 1)
        texto = f"{antes}{inicio}\n{generar()}\n{fin}{despues}"
    return texto


if __name__ == "__main__":
    DOC.write_text(regenerar(DOC.read_text(encoding="utf-8")), encoding="utf-8")
    print(f"{DOC.relative_to(RAIZ)} regenerated")
