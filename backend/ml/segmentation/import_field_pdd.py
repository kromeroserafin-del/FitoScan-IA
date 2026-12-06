"""Importa las etiquetas triclase originales de Field-PDD desde su ZIP."""
import argparse
import csv
import random
from pathlib import Path, PurePosixPath
from zipfile import ZipFile

import cv2
import numpy as np

PLANTAS = {"cedar_apple_rust": "Manzana", "soybean_bacterial_blight": "Soja", "wheat_stripe_rust": "Trigo"}


def importar(archivo: Path, salida: Path) -> int:
    salida.mkdir(parents=True, exist_ok=False)
    for nombre in ("images", "masks"):
        (salida / nombre).mkdir()
    filas = []
    with ZipFile(archivo) as zip_data:
        nombres = set(zip_data.namelist())
        for categoria, planta in PLANTAS.items():
            prefijo = f"Dataset/{categoria}/"
            fotos = sorted(n for n in nombres if n.startswith(prefijo) and n.lower().endswith(".jpg"))
            if len(fotos) != 80:
                raise ValueError(f"Se esperaban 80 pares en {categoria}; hay {len(fotos)}.")
            random.Random(42).shuffle(fotos)
            for indice, foto in enumerate(fotos):
                etiqueta = str(PurePosixPath(foto).with_suffix("")) + "_label.png"
                pixeles = cv2.imdecode(np.frombuffer(zip_data.read(etiqueta), np.uint8), cv2.IMREAD_UNCHANGED)
                if pixeles is None:
                    raise ValueError(f"Etiqueta ilegible: {etiqueta}")
                if pixeles.ndim == 3:
                    if not ((pixeles[..., 0] == pixeles[..., 1]) & (pixeles[..., 0] == pixeles[..., 2])).all():
                        raise ValueError(f"Etiqueta no monocromática: {etiqueta}")
                    pixeles = pixeles[..., 0]
                valores = np.unique(pixeles)
                if len(valores) != 3 or valores[0] != 0 or valores[-1] != 255:
                    raise ValueError(f"Paleta inesperada en {etiqueta}: {valores.tolist()}")
                mascara = np.searchsorted(valores, pixeles).astype("uint8")
                stem = categoria + "_" + PurePosixPath(foto).stem
                nombre = stem + ".jpg"
                (salida / "images" / nombre).write_bytes(zip_data.read(foto))
                ok, encoded = cv2.imencode(".png", mascara)
                if not ok:
                    raise ValueError(f"No se pudo codificar {nombre}.")
                (salida / "masks" / (stem + ".png")).write_bytes(encoded.tobytes())
                split = "test" if indice < 16 else "validation" if indice < 28 else "train"
                filas.append((nombre, stem, planta, split))
    with (salida / "pares.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(("imagen", "grupo", "planta", "split"))
        writer.writerows(filas)
    return len(filas)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archivo", type=Path)
    parser.add_argument("salida", type=Path)
    args = parser.parse_args()
    print(importar(args.archivo, args.salida), "pares importados.")
