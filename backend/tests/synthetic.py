"""
Imágenes sintéticas ETIQUETADAS para probar el pipeline completo sin fotos reales.

Cada clase tiene una apariencia propia (color de fondo por planta y marcas por enfermedad). Los nombres
de archivo son ENGAÑOSOS a propósito (p. ej. 'antracnosis_caf_000.jpg' es Café/Roya del café): la
etiqueta verdadera solo está en metadata.csv.
Valida la mecánica de entrenamiento/inferencia; NO mide la precisión sobre plantas reales.
"""
import csv
from pathlib import Path

import cv2
import numpy as np

# (planta, nombre científico, enfermedad, color base BGR, color de marcas BGR, prefijo engañoso)
CLASES = [
    ("Guácimo", "Guazuma ulmifolia", "Tuberculosis", (40, 120, 40), (20, 20, 20), "oidio"),
    ("Café", "Coffea arabica", "Roya del café", (30, 90, 20), (0, 140, 255), "antracnosis"),
    ("Salvia", "Salvia officinalis", "Oídio", (110, 150, 110), (250, 250, 250), "tuberculosis"),
    ("Café", "Coffea arabica", "Sana", (30, 90, 20), None, "roya"),
]


def generar_imagen(rng, base, marca, size: int = 128) -> np.ndarray:
    img = np.empty((size, size, 3), dtype=np.uint8)
    img[:] = np.clip(np.array(base) + rng.integers(-12, 12, 3), 0, 255)
    img = np.clip(img.astype(int) + rng.integers(-10, 10, (size, size, 1)), 0, 255).astype(np.uint8)
    if marca is not None:
        for _ in range(int(rng.integers(12, 22))):
            centro = (int(rng.integers(8, size - 8)), int(rng.integers(8, size - 8)))
            cv2.circle(img, centro, int(rng.integers(3, 7)), marca, -1)
    return img


def crear_dataset(destino: Path, por_clase: int = 14, semilla: int = 0):
    imagenes = destino / "images"
    imagenes.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(semilla)
    csv_path = destino / "metadata.csv"
    with open(csv_path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["imagen", "planta", "nombre_cientifico", "enfermedad", "estado"])
        for k, (planta, cientifico, enfermedad, base, marca, prefijo) in enumerate(CLASES):
            for i in range(por_clase):
                nombre = f"{prefijo}_c{k}_{i:03d}.jpg"
                cv2.imwrite(str(imagenes / nombre), generar_imagen(rng, base, marca))
                w.writerow([nombre, planta, cientifico, enfermedad, "Sana" if enfermedad == "Sana" else "Enferma"])
    return csv_path, imagenes


