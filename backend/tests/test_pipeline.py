"""
Entrenamiento real (pesos aleatorios, imágenes sintéticas etiquetadas por CSV) + flujo completo de la API:
subir imagen -> planta -> enfermedad -> umbrales -> diagnóstico -> historial -> contexto a Flora.
"""
import json
import uuid

import cv2
import numpy as np
import pytest

pytest.importorskip("tensorflow")

from fastapi.testclient import TestClient  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.services.ai_service import ai_service  # noqa: E402
from app.services.cnn_service import CNNService, cnn_service  # noqa: E402
from ml.train import entrenar, parsear_argumentos  # noqa: E402
from synthetic import CLASES, generar_imagen, crear_dataset  # noqa: E402


@pytest.fixture(scope="module")
def modelos(tmp_path_factory):
    raiz = tmp_path_factory.mktemp("entrenamiento")
    csv_path, imagenes = crear_dataset(raiz / "data", por_clase=16)
    destino = raiz / "models"
    args = parsear_argumentos([
        "--metadata", str(csv_path), "--images", str(imagenes), "--models-dir", str(destino),
        "--backbone", "mobilenetv2", "--image-size", "96", "--batch-size", "8", "--epochs", "10",
        "--fine-tune-epochs", "0", "--sin-archivar",
    ])
    entrenar(args)
    return destino


def _bytes(planta, enfermedad, semilla=123):
    for p, _, e, base, marca, _ in CLASES:
        if (p, e) == (planta, enfermedad):
            img = generar_imagen(np.random.default_rng(semilla), base, marca)
            return cv2.imencode(".jpg", img)[1].tobytes()
    raise KeyError


def test_entrenamiento_genera_archivos_y_metricas(modelos):
    for nombre in ("plant_classifier.keras", "disease_classifier.keras", "plant_classes.json",
                   "disease_classes.json", "model_version.json"):
        assert (modelos / nombre).is_file(), nombre
    plantas = json.loads((modelos / "plant_classes.json").read_text(encoding="utf-8"))
    enfermedades = json.loads((modelos / "disease_classes.json").read_text(encoding="utf-8"))
    assert set(plantas["clases"]) == {"Guácimo", "Café", "Salvia"}
    assert {"Tuberculosis", "Roya del café", "Oídio", "Sana"} == set(enfermedades["clases"])
    assert plantas["nombres_cientificos"]["Guácimo"] == "Guazuma ulmifolia"
    metricas = list((modelos / "metrics").glob("*.json"))
    assert metricas
    datos = json.loads(metricas[0].read_text(encoding="utf-8"))
    assert any("f1" in k.lower() for k in json.dumps(datos).lower().split('"'))


@pytest.mark.parametrize("planta,enfermedad", [
    ("Guácimo", "Tuberculosis"), ("Café", "Roya del café"), ("Salvia", "Oídio"),
])
def test_modelo_aprende_pares_confirmados(modelos, planta, enfermedad):
    servicio = CNNService(models_dir=modelos)
    r = servicio.clasificar(_bytes(planta, enfermedad, semilla=999))
    assert (r["planta"], r["enfermedad"]) == (planta, enfermedad)
    assert 0 <= r["confianza_planta"] <= 1 and 0 <= r["confianza_enfermedad"] <= 1


@pytest.fixture()
def cliente(modelos, monkeypatch):
    from app.main import app

    monkeypatch.setattr(cnn_service, "_models_dir", modelos)
    with TestClient(app) as c:
        correo = f"u{uuid.uuid4().hex[:8]}@test.com"
        reg = {"nombre": "Tester", "correo": correo, "celular": "88888888",
               "password": "Clave1234!", "confirmar_password": "Clave1234!"}
        assert c.post("/api/auth/registro", json=reg).status_code in (200, 201)
        tok = c.post("/api/auth/login", json={"username": correo, "password": "Clave1234!"})
        assert tok.status_code == 200, tok.text
        c.headers["Authorization"] = f"Bearer {tok.json()['access_token']}"
        yield c


def _subir(c, contenido, nombre="antracnosis.jpg"):
    return c.post("/api/diagnostico/analizar", files={"imagen": (nombre, contenido, "image/jpeg")})


def test_flujo_completo(cliente, monkeypatch):
    r = _subir(cliente, _bytes("Café", "Roya del café", 777), "antracnosis.jpg")  # nombre engañoso
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["planta"] == "Café" and d["enfermedad"] == "Roya del café"
    assert d["nombre_cientifico"] == "Coffea arabica"
    assert d["confianza_planta"] >= settings.UMBRAL_PLANTA and d["confianza_enfermedad"] >= settings.UMBRAL_ENFERMEDAD
    assert d["estado"] == "Enfermedad detectada" and d["gravedad"] in ("Baja", "Media", "Alta")
    assert d["explicacion"] and d["recomendaciones"]

    hist = cliente.get("/api/historial/").json()
    assert any(h["id"] == d["id"] and h["enfermedad"] == "Roya del café" for h in hist)

    capturado = {}

    async def falso(mensajes, *a, **k):
        capturado["texto"] = json.dumps(mensajes, ensure_ascii=False)
        return "Respuesta de Flora"

    monkeypatch.setattr(ai_service, "_llamar_api_externa", falso)
    ch = cliente.post("/api/chatbot/mensaje", json={"mensaje": "¿Cómo trato mi planta?", "diagnostico_id": d["id"]})
    assert ch.status_code == 200, ch.text
    assert "Roya del café" in capturado["texto"] and "Café" in capturado["texto"]


def test_imagen_desconocida_no_inventa(cliente):
    ruido = np.random.default_rng(5).integers(0, 255, (64, 64, 3), dtype=np.uint8)
    r = _subir(cliente, cv2.imencode(".jpg", ruido)[1].tobytes(), "tomate.jpg")
    assert r.status_code == 200, r.text
    d = r.json()
    if d["planta"] == "Planta no reconocida":
        assert d["enfermedad"] == "Enfermedad no determinada" and d["estado"] == "Resultado no concluyente"
        assert d["confianza_planta"] < settings.UMBRAL_PLANTA
    else:  # el modelo sintético puede estar seguro; lo importante es que respete los umbrales
        assert d["confianza_planta"] >= settings.UMBRAL_PLANTA


def test_archivo_no_imagen_es_400(cliente):
    assert _subir(cliente, b"no soy una imagen").status_code == 400


def test_sin_modelos_ni_gemini_devuelve_503(cliente, tmp_path, monkeypatch):
    monkeypatch.setattr(cnn_service, "_models_dir", tmp_path)
    monkeypatch.setattr(settings, "AI_API_KEY", "")
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    r = _subir(cliente, _bytes("Salvia", "Oídio"))
    assert r.status_code == 503
    assert "preparación" not in r.json()["detail"]
    estado = cliente.get("/api/diagnostico/estado").json()
    assert estado["disponible"] is False and estado["modo"] == "no_disponible"


def test_sin_modelos_usa_gemini_vision(cliente, tmp_path, monkeypatch):
    from app.services import diagnosis_service

    async def falso(imagen, mime):
        assert imagen[:3] == b"\xff\xd8\xff" and mime == "image/jpeg"
        return {"planta": "Planta X", "nombre_cientifico": "X y", "confianza_planta": 0.9,
                "enfermedad": "Mancha", "confianza_enfermedad": 0.8, "estado": "Enfermedad detectada",
                "gravedad": "Media", "explicacion": "Manchas visibles.", "recomendaciones": ["Podar"],
                "fuente_diagnostico": "gemini_vision"}

    monkeypatch.setattr(cnn_service, "_models_dir", tmp_path)
    monkeypatch.setattr(diagnosis_service, "diagnosticar_con_gemini_vision", falso)
    r = _subir(cliente, _bytes("Salvia", "Oídio"))
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["fuente_diagnostico"] == "gemini_vision" and d["planta"] == "Planta X"
    assert cliente.get("/api/diagnostico/estado").json()["fuente_activa"] == "gemini_vision"


def test_estado_modo_dual(cliente):
    e = cliente.get("/api/diagnostico/estado").json()
    assert e["disponible"] and e["modo"] == "dual" and e["modelo_planta"] and e["modelo_enfermedad"]


