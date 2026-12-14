"""What the routes share: the session's state, and turning the actions'
answers (web/aplicacion/) into HTTP -- JSON, PNG, files -- and their
refusals into JSON errors."""

import io
from pathlib import Path

from flask import Flask, current_app, jsonify, send_file

from ..aplicacion.comun import Rechazo
from ..state import AppState

ESTADO = "aurora"  # app.extensions key


def estado() -> AppState:
    """The session's state (one per app: create_app puts it there)."""
    return current_app.extensions[ESTADO]


def ok(datos: dict | None = None):
    """An action's answer, as the frontend reads it."""
    return jsonify({"ok": True, **(datos or {})})


def png(datos: bytes):
    return send_file(io.BytesIO(datos), mimetype="image/png")


def descarga(ruta: Path):
    return send_file(ruta, as_attachment=True, download_name=ruta.name)


def registrar_rechazos(app: Flask) -> None:
    """Every refused action answers {ok: false, error[, campo]} with its
    status: the upload screen shows a `campo`'s error on that box."""

    @app.errorhandler(Rechazo)
    def _rechazo(exc: Rechazo):
        cuerpo: dict = {"ok": False, "error": exc.mensaje}
        if exc.campo is not None:
            cuerpo = {"ok": False, "campo": exc.campo, "error": exc.mensaje}
        return jsonify(cuerpo), exc.status
