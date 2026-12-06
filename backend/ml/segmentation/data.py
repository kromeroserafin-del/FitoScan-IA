"""Carga, división y aumento de datos del dataset de segmentación (imagen + máscara)."""
import csv
import hashlib
import random
from pathlib import Path

import cv2
import numpy as np

BACKEND_DIR = Path(__file__).resolve().parents[2]
IMAGES_DIR = BACKEND_DIR / "dataset" / "segmentation" / "images"
MASKS_DIR = BACKEND_DIR / "dataset" / "segmentation" / "masks"
EXT = {".jpg", ".jpeg", ".png"}


class SegDatasetError(Exception):
    pass


def listar_pares(images_dir: Path = IMAGES_DIR, masks_dir: Path = MASKS_DIR) -> list[tuple[Path, Path]]:
    if not images_dir.is_dir() or not masks_dir.is_dir():
        raise SegDatasetError(f"No existen {images_dir} y/o {masks_dir}. Falta el dataset de segmentación.")
    mascaras = {m.stem: m for m in masks_dir.iterdir() if m.suffix.lower() == ".png"}
    pares = [(i, mascaras[i.stem]) for i in sorted(images_dir.iterdir())
             if i.suffix.lower() in EXT and i.stem in mascaras]
    if not pares:
        raise SegDatasetError("No hay pares imagen/máscara con el mismo nombre base.")
    return pares


def dividir_pares(pares: list, manifiesto: Path):
    """Respeta los splits de captura y comprueba los duplicados exactos."""
    with manifiesto.open(encoding="utf-8-sig", newline="") as f:
        filas = list(csv.DictReader(f))
    por_nombre = {fila["imagen"]: fila for fila in filas}
    if len(por_nombre) != len(filas) or set(por_nombre) != {img.name for img, _ in pares}:
        raise SegDatasetError("El CSV debe identificar cada imagen una sola vez.")
    splits = {nombre: [] for nombre in ("train", "validation", "test")}
    grupos, hashes = {}, {}
    for imagen, mascara in pares:
        fila = por_nombre[imagen.name]
        split, grupo, planta = (fila[k].strip() for k in ("split", "grupo", "planta"))
        if split not in splits or not grupo or not planta:
            raise SegDatasetError(f"Metadatos inválidos para {imagen.name}.")
        grupo = grupo.casefold()
        huella = hashlib.sha256(imagen.read_bytes()).hexdigest()
        if grupos.setdefault(grupo, split) != split or hashes.setdefault(huella, split) != split:
            raise SegDatasetError(f"Fuga entre splits detectada en {imagen.name}.")
        splits[split].append((imagen, mascara, planta))
    if len(pares) < 10 or any(not parte for parte in splits.values()):
        raise SegDatasetError("Se necesitan como mínimo 10 pares y los tres splits no vacíos.")
    return splits["train"], splits["validation"], splits["test"]


def cargar_par(img_path: Path, mask_path: Path, size: int) -> tuple[np.ndarray, np.ndarray]:
    """Devuelve imagen RGB float32 (size,size,3) en [0,255] y máscara entera (size,size) con clases 0, 1 y 2."""
    img = cv2.imdecode(np.frombuffer(img_path.read_bytes(), np.uint8), cv2.IMREAD_COLOR)
    msk = cv2.imdecode(np.frombuffer(mask_path.read_bytes(), np.uint8), cv2.IMREAD_UNCHANGED)
    if img is None or msk is None:
        raise SegDatasetError(f"Archivo corrupto: {img_path.name} / {mask_path.name}")
    if img.shape[:2] != msk.shape or not np.isin(msk, (0, 1, 2)).all() or not (msk > 0).any():
        raise SegDatasetError(f"La máscara debe ser PNG alineado con clases 0, 1 y 2: {mask_path.name}.")
    img = cv2.cvtColor(cv2.resize(img, (size, size), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB)
    msk = cv2.resize(msk, (size, size), interpolation=cv2.INTER_NEAREST)
    return img.astype("float32"), msk.astype("int32")


def cargar_conjunto(pares: list, size: int) -> tuple[np.ndarray, np.ndarray]:
    xs, ys = zip(*(cargar_par(i, m, size) for i, m, *_ in pares))
    return np.stack(xs), np.stack(ys)


def aumentar(img: np.ndarray, msk: np.ndarray, rng: random.Random) -> tuple[np.ndarray, np.ndarray]:
    """Aumento geométrico (aplicado igual a imagen y máscara) + brillo/contraste solo a la imagen."""
    if rng.random() < 0.5:
        img, msk = img[:, ::-1], msk[:, ::-1]
    if rng.random() < 0.5:
        img, msk = img[::-1], msk[::-1]
    k = rng.randint(0, 3)
    img, msk = np.rot90(img, k), np.rot90(msk, k)
    alfa, beta = rng.uniform(0.85, 1.15), rng.uniform(-15, 15)
    return np.clip(img * alfa + beta, 0, 255).astype("float32"), msk.copy()
