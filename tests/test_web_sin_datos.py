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
