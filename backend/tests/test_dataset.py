"""Pruebas del dataset: la etiqueta sale del CSV, nunca del nombre del archivo."""
from pathlib import Path

import pytest

from ml.dataset import DatasetError, clases_de, dividir, leer_metadatos
from synthetic import crear_dataset


def test_etiqueta_viene_del_csv_no_del_nombre(tmp_path):
    csv_path, imagenes = crear_dataset(tmp_path, por_clase=3)
    muestras, _ = leer_metadatos(csv_path, imagenes)

    engañosa = [m for m in muestras if m.ruta.name.startswith("antracnosis_")]
    assert engañosa, "debe existir la imagen cuyo nombre sugiere antracnosis"
    assert {(m.planta, m.enfermedad) for m in engañosa} == {("Café", "Roya del café")}


def test_clases_confirmadas_se_aprenden_del_dataset(tmp_path):
    csv_path, imagenes = crear_dataset(tmp_path, por_clase=3)
    muestras, _ = leer_metadatos(csv_path, imagenes)
    plantas, enfermedades, cientificos = clases_de(muestras)
    assert {"Guácimo", "Café", "Salvia"} <= set(plantas)
    assert {"Tuberculosis", "Roya del café", "Oídio", "Sana"} <= set(enfermedades)
    assert cientificos["Salvia"] == "Salvia officinalis"
    assert {m.par for m in muestras} >= {("Guácimo", "Tuberculosis"), ("Café", "Roya del café"), ("Salvia", "Oídio")}


def test_imagen_faltante_es_error_claro(tmp_path):
    csv_path, imagenes = crear_dataset(tmp_path, por_clase=2)
    (imagenes / "oidio_c0_000.jpg").unlink()
    with pytest.raises(DatasetError, match="no existen"):
        leer_metadatos(csv_path, imagenes)
    muestras, faltantes = leer_metadatos(csv_path, imagenes, omitir_faltantes=True)
    assert faltantes == ["oidio_c0_000.jpg"]
    assert len(muestras) == 7


def test_metadata_del_proyecto_declara_las_tres_clases_confirmadas():
    ruta = Path(__file__).resolve().parents[1] / "dataset" / "metadata.csv"
    muestras, faltantes = leer_metadatos(ruta, ruta.parent / "images", omitir_faltantes=True)
    assert len(muestras) + len(faltantes) >= 3  # el CSV declara las filas; las fotos reales las aporta el usuario
    texto = ruta.read_text(encoding="utf-8-sig")
    for fila in ("Guácimo,Guazuma ulmifolia,Tuberculosis", "Café,Coffea arabica,Roya del café",
                 "Salvia,Salvia officinalis,Oídio"):
        assert fila in texto


def test_division_estratificada_reproducible(tmp_path):
    csv_path, imagenes = crear_dataset(tmp_path, por_clase=10)
    muestras, _ = leer_metadatos(csv_path, imagenes)
    a = dividir(muestras, 0.2, 0.2, seed=1)
    b = dividir(muestras, 0.2, 0.2, seed=1)
    assert a == b
    train, val, test = a
    assert len(train) + len(val) + len(test) == len(muestras)
    assert not set(train) & set(test) and not set(val) & set(test)
    assert {m.par for m in train} == {m.par for m in muestras}
    assert {m.par for m in test} == {m.par for m in muestras}

