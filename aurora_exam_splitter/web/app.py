"""Flask app: upload -> detect (background job + progress: the splits, then
the names) -> review/edit -> confirm (writes + zips in one step) -> download.

All routes are JSON APIs except '/', which serves the single-page UI; each
screen's are a Blueprint in web/rutas/, the analysis job is web/pipeline.py
and which model each exam gets is web/modelos.py.
"""

import mimetypes
import uuid

from flask import Flask

from .rutas import asignacion, cortes, deshacer, exportar, limpieza, modelos, problemas, sistema, subir
from .rutas.comun import ESTADO, registrar_rechazos
from .state import AppState

# The frontend is ES modules (static/js/), and browsers refuse to run a
# module script unless it's served with a JavaScript MIME type. Flask guesses
# it from the OS's own type table, and on some Windows machines the registry
# maps .js to text/plain -- which would leave the packaged app a blank page
# there. Register it explicitly, before anything is served.
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("image/webp", ".webp")  # the help's Moodle screenshots; same registry risk


def create_app() -> tuple[Flask, AppState]:
    app = Flask(__name__)
    state = AppState()
    app.extensions[ESTADO] = state
    # This run of the app: the page drops the settings a browser kept from
    # another run (same port by chance), so every launch starts from the
    # factory settings (static/configuracion-de-fabrica.json).
    app.config["LANZAMIENTO"] = uuid.uuid4().hex

    @app.before_request
    def _touch_activity():
        state.touch()

    for modulo in (sistema, subir, cortes, modelos, asignacion, limpieza, problemas, exportar, deshacer):
        app.register_blueprint(modulo.bp)
    registrar_rechazos(app)
    return app, state
