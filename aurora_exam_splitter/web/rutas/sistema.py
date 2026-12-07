"""The page itself, the version, the factory settings, the heartbeat and
«Salir»."""

import json
import threading
import time
from pathlib import Path

from flask import Blueprint, current_app, jsonify

from ...version import app_version
from .comun import estado

bp = Blueprint("sistema", __name__)



@bp.get("/")
def index():
    return current_app.send_static_file("index.html")


@bp.get("/api/configuracion")
def configuracion():
    assert current_app.static_folder is not None
    with open(Path(current_app.static_folder) / "configuracion-de-fabrica.json", encoding="utf-8") as f:
        fabrica = json.load(f)
    return jsonify({"ok": True, "lanzamiento": current_app.config["LANZAMIENTO"], "fabrica": fabrica})


@bp.get("/api/version")
def version():
    # For the "Acerca de" dialog: the release tag in a packaged build.
    return jsonify({"ok": True, "version": app_version()})


@bp.post("/api/heartbeat")
def heartbeat():
    return jsonify({"ok": True})


@bp.post("/api/salir")
def salir():
    state = estado()
    server = current_app.config.get("SERVER")
    state.shutdown_requested = True

    def _shutdown_soon():
        time.sleep(0.3)
        if server is not None:
            server.shutdown()

    if server is not None:
        threading.Thread(target=_shutdown_soon, daemon=True).start()

    return jsonify({"ok": True, "mensaje": "Cerrando la aplicación..."})
