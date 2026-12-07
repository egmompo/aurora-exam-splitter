"""Flask API routes that need no sample data and no OCR -- run everywhere,
CI included."""

import pytest

from aurora_exam_splitter.web.app import create_app


@pytest.fixture
def client():
    app, estado = create_app()
    app.config["TESTING"] = True
    yield app.test_client()
    estado.cleanup()


def test_version_para_acerca_de(client):
    respuesta = client.get("/api/version")
    assert respuesta.status_code == 200
    datos = respuesta.get_json()
    assert datos["ok"] is True
    assert datos["version"].startswith("v")


def test_confirmar_un_corte_sin_cortes_da_404(client):
    assert client.post("/api/plan/confirmar-corte", json={"pagina": 0}).status_code == 404


def test_paginas_en_blanco_sin_pedirlas_da_404(client):
    assert client.get("/api/paginas-blanco").status_code == 404
    assert client.post("/api/paginas-blanco/ninguna", json={}).status_code == 404


def test_configuracion_de_fabrica_y_un_id_por_lanzamiento():
    """Every launch starts from the factory settings: the page drops what a
    browser kept from another run, told apart by this run's id."""
    ids = []
    for _ in range(2):
        app, estado = create_app()
        try:
            datos = app.test_client().get("/api/configuracion").get_json()
            ids.append(datos["lanzamiento"])
            assert datos["fabrica"]["modo_revision"] in {"ninguna", "minima", "moderada", "completa"}
            assert datos["fabrica"]["limpiar_enunciado"] is False
        finally:
            estado.cleanup()
    assert ids[0] != ids[1]
    assert app.test_client().get("/api/configuracion").get_json()["lanzamiento"] == ids[1]  # a reload: the same


def test_detener_sin_analisis_no_falla(client):
    assert client.post("/api/detener").get_json()["ok"] is True


def test_quitar_archivos_olvida_lo_recordado_del_enunciado():
    app, estado = create_app()
    try:
        estado.enunciado_recordado = {"reverso_portada": False}
        generacion = estado.upload_generation
        assert app.test_client().post("/api/quitar-archivos").get_json()["ok"] is True
        assert estado.enunciado_recordado == {}
        assert estado.upload_generation > generacion
        assert estado.plan is None
    finally:
        estado.cleanup()
