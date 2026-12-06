"""Combina Field-PDD con hojas sanas y sus archivos segmentados de PlantVillage."""
import argparse
import csv
import hashlib
import shutil
from pathlib import Path

import cv2
import numpy as np


def decorar(campo: Path, sanas: Path, salida: Path) -> dict:
    salida.mkdir(parents=True, exist_ok=False)
    for nombre in ("images", "masks"):
        shutil.copytree(campo / nombre, salida / nombre)
    with (campo / "pares.csv").open(newline="", encoding="utf-8") as f:
        filas = list(csv.DictReader(f))
    with (sanas / "pares.csv").open(newline="", encoding="utf-8") as f:
        fuentes = list(csv.DictReader(f))

    rechazadas = []
    vistos = set()
    admitidas = 0
    for item in fuentes:
        ident = item["ident"]
        if Path(ident).name != ident or item["split"] not in {"train", "validation"}:
            raise ValueError("Identificador o partición no permitidos.")
        ruta = sanas / (ident + ".jpg")
        raw = ruta.read_bytes()
        huella = hashlib.sha256(raw).digest()
        if huella in vistos:
            rechazadas.append(ident)
            continue
        vistos.add(huella)
        foto = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
        segmentada = cv2.imdecode(np.frombuffer((sanas / (ident + "_seg.jpg")).read_bytes(), np.uint8),
                                  cv2.IMREAD_COLOR)
        if foto is None or segmentada is None or foto.shape != segmentada.shape:
            rechazadas.append(ident)
            continue
        hoja = (segmentada.max(axis=-1) > 15).astype("uint8")
        interior = cv2.erode(hoja, np.ones((5, 5), np.uint8)).astype(bool)
        if not (0.10 < hoja.mean() < 0.95) or not interior.any() or (
            np.abs(foto[interior].astype("int16") - segmentada[interior].astype("int16")).mean() > 18
        ):
            rechazadas.append(ident)
            continue
        # La variante segmentada de la fuente aporta el contorno; estas fotos están etiquetadas como sanas.
        nombre = "sana_" + ident
        (salida / "images" / (nombre + ".jpg")).write_bytes(raw)
        ok, codificada = cv2.imencode(".png", hoja)
        if not ok:
            raise ValueError(nombre)
        (salida / "masks" / (nombre + ".png")).write_bytes(codificada.tobytes())
        filas.append({"imagen": nombre + ".jpg", "grupo": nombre, "planta": item["planta"], "split": item["split"]})
        admitidas += 1

    with (salida / "pares.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=("imagen", "grupo", "planta", "split"))
        writer.writeheader()
        writer.writerows(filas)
    return {"aceptadas": admitidas, "rechazadas": rechazadas}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("campo", type=Path)
    parser.add_argument("sanas", type=Path)
    parser.add_argument("salida", type=Path)
    args = parser.parse_args()
    print(decorar(args.campo, args.sanas, args.salida))
