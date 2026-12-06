"""Modos de carga (dual > legacy > no disponible) y mensajes amables. Sin clases ni resultados escritos en código."""
import json
import shutil

import cv2
import numpy as np
import pytest

pytest.importorskip("tensorflow")

from app.services.cnn_service import (  # noqa: E402
    MENSAJE_NO_DISPONIBLE, MODO_DUAL, MODO_LEGACY, MODO_NO_DISPONIBLE, CNNService, ModeloNoDisponible,
    directorio_modelos, ruta_modelo_legacy,
)
from synthetic import CLASES, generar_imagen  # noqa: E402


def _png(base, marca, semilla=1):
    img = generar_imagen(np.random.default_rng(semilla), base, marca)
    return cv2.imencode(".jpg", img)[1].tobytes()


@pytest.fixture(scope="module")
def modelo_legacy_dir(tmp_path_factory):
    """Un .h5 legacy pequeño entrenado con las imágenes sintéticas; sus clases salen de un JSON."""
    import tensorflow as tf

    d = tmp_path_factory.mktemp("legacy")
    pares = [c for c in CLASES if c[2] != "Sana"]
    rng = np.random.default_rng(0)
    x = np.stack([cv2.cvtColor(cv2.resize(generar_imagen(rng, c[3], c[4]), (32, 32)), cv2.COLOR_BGR2RGB)
                  for c in pares for _ in range(20)]).astype("float32") / 255.0
    y = np.repeat(np.arange(len(pares)), 20)
    m = tf.keras.Sequential([tf.keras.Input((32, 32, 3)), tf.keras.layers.Flatten(),
                             tf.keras.layers.Dense(len(pares), activation="softmax")])
    m.compile("adam", "sparse_categorical_crossentropy")
    m.fit(x, y, epochs=60, verbose=0)
    m.save(d / "plant_disease_cnn.h5")
    (d / "plant_disease_cnn_classes.json").write_text(json.dumps({"clases": [
        {"planta": c[0], "nombre_cientifico": c[1], "enfermedad": c[2]} for c in pares]}, ensure_ascii=False),
        encoding="utf-8")
    return d, pares


def test_rutas_absolutas_independientes_del_directorio_actual(monkeypatch, tmp_path):
    antes = (directorio_modelos(), ruta_modelo_legacy())
    monkeypatch.chdir(tmp_path)
    assert (directorio_modelos(), ruta_modelo_legacy()) == antes
    assert antes[0].is_absolute() and antes[0].parts[-4:] == ("backend", "app", "services", "models")


def test_sin_modelos_mensaje_amable_y_estado(tmp_path):
    s = CNNService(models_dir=tmp_path)
    assert s.detectar_modo() == MODO_NO_DISPONIBLE
    e = s.estado()
    assert e["disponible"] is False and e["modo"] == MODO_NO_DISPONIBLE and not e["modelo_planta"]
    with pytest.raises(ModeloNoDisponible) as err:
        s.clasificar(_png(CLASES[0][3], CLASES[0][4]))
    assert str(err.value) == MENSAJE_NO_DISPONIBLE
    for tecnico in ("ml.train", "README", ".keras"):
        assert tecnico not in str(err.value)
    assert "ml.train" in err.value.detalle_tecnico  # el detalle va solo al log


def test_modo_legacy_usa_el_h5_y_no_inventa(modelo_legacy_dir):
    d, pares = modelo_legacy_dir
    s = CNNService(models_dir=d)
    assert s.detectar_modo() == MODO_LEGACY
    e = s.estado()
    assert e == {**e, "disponible": True, "modo": "legacy", "modelo_planta": False}
    for planta, cientifico, enfermedad, base, marca, _ in pares:
        r = s.clasificar(_png(base, marca, semilla=77))
        assert (r["planta"], r["enfermedad"]) == (planta, enfermedad)
        assert r["nombre_cientifico"] == cientifico and 0 < r["confianza_enfermedad"] <= 1


def test_h5_sin_archivo_de_clases_no_se_usa(modelo_legacy_dir, tmp_path):
    shutil.copy2(modelo_legacy_dir[0] / "plant_disease_cnn.h5", tmp_path)
    assert CNNService(models_dir=tmp_path).detectar_modo() == MODO_NO_DISPONIBLE


def test_modelos_nuevos_tienen_prioridad_sobre_legacy(modelo_legacy_dir, tmp_path):
    for f in modelo_legacy_dir[0].iterdir():
        shutil.copy2(f, tmp_path)
    s = CNNService(models_dir=tmp_path)
    assert s.detectar_modo() == MODO_LEGACY
    for nombre in ("plant_classifier.keras", "disease_classifier.keras", "plant_classes.json",
                   "disease_classes.json", "model_version.json"):
        (tmp_path / nombre).write_text("{}", encoding="utf-8")
    assert s.detectar_modo() == MODO_DUAL
    assert s.estado()["modo"] in (MODO_DUAL, MODO_NO_DISPONIBLE)  # archivos de relleno: solo se verifica la prioridad