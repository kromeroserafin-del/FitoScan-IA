"""
Revisión de calidad de los datasets de FitoScan (clasificación y segmentación).

Detecta: imágenes corruptas, formatos inválidos, duplicados exactos (SHA-256), etiquetas faltantes,
máscaras faltantes/huérfanas/vacías/de tamaño distinto, clases desbalanceadas y muestras insuficientes.

Uso (desde backend/):
    python -m ml.dataset_quality clasificacion
    python -m ml.dataset_quality segmentacion
"""
import argparse
import csv
import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import cv2
import numpy as np

BACKEND_DIR = Path(__file__).resolve().parents[1]
EXTENSIONES_VALIDAS = {".jpg", ".jpeg", ".png"}
MIN_POR_CLASE = 20  # imágenes mínimas por (planta, enfermedad) para entrenar con garantías razonables
MIN_PARES_SEGMENTACION = 30
RATIO_DESBALANCE = 5.0  # clase mayoritaria / minoritaria a partir del cual se avisa


def _sha256(ruta: Path) -> str:
    return hashlib.sha256(ruta.read_bytes()).hexdigest()


def _decodificar(ruta: Path, flags: int = cv2.IMREAD_COLOR):
    try:
        return cv2.imdecode(np.frombuffer(ruta.read_bytes(), np.uint8), flags)
    except OSError:
        return None


def _duplicados(rutas: list[Path]) -> list[list[str]]:
    grupos: dict[str, list[str]] = defaultdict(list)
    for r in rutas:
        grupos[_sha256(r)].append(r.name)
    return [sorted(g) for g in grupos.values() if len(g) > 1]


def _desbalance(conteos: dict[str, int]) -> dict:
    if len(conteos) < 2:
        return {"ratio": None, "desbalanceado": False}
    mayor, menor = max(conteos.values()), min(conteos.values())
    ratio = round(mayor / menor, 2) if menor else None
    return {"ratio": ratio, "desbalanceado": menor == 0 or (ratio is not None and ratio > RATIO_DESBALANCE)}


def revisar_clasificacion(csv_path: Path, images_dir: Path, minimo_por_clase: int = MIN_POR_CLASE) -> dict:
    """Revisa dataset/metadata.csv + carpeta de imágenes. No modifica nada."""
    informe = {"tipo": "clasificacion", "total_filas": 0, "imagenes_validas": 0, "corruptas": [],
               "formatos_invalidos": [], "imagenes_faltantes": [], "etiquetas_faltantes": [], "duplicados": [],
               "no_listadas_en_csv": [], "clases": {}, "clases_insuficientes": {}, "balance": {}, "problemas": []}
    if not csv_path.is_file():
        informe["problemas"].append(f"No existe {csv_path}")
        informe["apto_para_entrenar"] = False
        return informe

    validas: list[Path] = []
    listadas: set[str] = set()
    conteo: Counter = Counter()
    with open(csv_path, encoding="utf-8-sig", newline="") as f:
        for n, fila in enumerate(csv.DictReader(f), start=2):
            nombre = (fila.get("imagen") or "").strip()
            if not nombre or nombre.startswith("#"):
                continue
            informe["total_filas"] += 1
            listadas.add(nombre)
            planta = (fila.get("planta") or "").strip()
            enfermedad = (fila.get("enfermedad") or "").strip()
            estado = (fila.get("estado") or "").strip().lower()
            sana = estado in {"sana", "sano", "saludable", "healthy"}
            if not planta or (not enfermedad and not sana):
                informe["etiquetas_faltantes"].append({"linea": n, "imagen": nombre})
                continue
            ruta = images_dir / nombre
            if ruta.suffix.lower() not in EXTENSIONES_VALIDAS:
                informe["formatos_invalidos"].append(nombre)
                continue
            if not ruta.is_file():
                informe["imagenes_faltantes"].append(nombre)
                continue
            if _decodificar(ruta) is None:
                informe["corruptas"].append(nombre)
                continue
            validas.append(ruta)
            conteo[f"{planta} / {'Sana' if sana else enfermedad}"] += 1

    if images_dir.is_dir():
        informe["no_listadas_en_csv"] = sorted(
            p.name for p in images_dir.iterdir() if p.suffix.lower() in EXTENSIONES_VALIDAS and p.name not in listadas)
    informe["imagenes_validas"] = len(validas)
    informe["duplicados"] = _duplicados(validas)
    informe["clases"] = dict(sorted(conteo.items()))
    informe["clases_insuficientes"] = {k: v for k, v in conteo.items() if v < minimo_por_clase}
    informe["balance"] = _desbalance(dict(conteo))
    _resumir(informe, minimo_por_clase, "clasificacion")
    return informe


def revisar_segmentacion(images_dir: Path, masks_dir: Path, minimo_pares: int = MIN_PARES_SEGMENTACION,
                        *, semantica: bool = False) -> dict:
    """Revisa pares imagen/máscara (mismo nombre base). Una máscara marca con >0 los píxeles de lesión."""
    informe = {"tipo": "segmentacion", "imagenes": 0, "mascaras": 0, "pares_validos": 0, "corruptas": [],
               "formatos_invalidos": [], "mascaras_faltantes": [], "mascaras_huerfanas": [],
               "mascaras_tamano_distinto": [], "mascaras_vacias": [], "mascaras_no_binarias": [], "duplicados": [],
               "cobertura_media_lesion": None, "problemas": []}
    imagenes = sorted(p for p in images_dir.iterdir() if p.is_file()) if images_dir.is_dir() else []
    mascaras = sorted(p for p in masks_dir.iterdir() if p.is_file()) if masks_dir.is_dir() else []
    informe["imagenes"], informe["mascaras"] = len(imagenes), len(mascaras)
    por_stem = {m.stem: m for m in mascaras if m.suffix.lower() in EXTENSIONES_VALIDAS}
    stems_imagenes = {i.stem for i in imagenes}
    informe["mascaras_huerfanas"] = sorted(m.name for s, m in por_stem.items() if s not in stems_imagenes)
    informe["formatos_invalidos"] = sorted(
        p.name for p in [*imagenes, *mascaras] if p.suffix.lower() not in EXTENSIONES_VALIDAS)

    validas: list[Path] = []
    coberturas: list[float] = []
    for img in imagenes:
        if img.suffix.lower() not in EXTENSIONES_VALIDAS:
            continue
        mascara = por_stem.get(img.stem)
        if mascara is None:
            informe["mascaras_faltantes"].append(img.name)
            continue
        imagen = _decodificar(img)
        valores = _decodificar(mascara, cv2.IMREAD_GRAYSCALE)
        if imagen is None or valores is None:
            informe["corruptas"].append(img.name if imagen is None else mascara.name)
            continue
        if imagen.shape[:2] != valores.shape[:2]:
            informe["mascaras_tamano_distinto"].append(img.name)
            continue
        if semantica and (mascara.suffix.lower() != ".png" or not np.isin(valores, (0, 1, 2)).all()
                         or not (valores > 0).any()):
            informe["formatos_invalidos"].append(mascara.name)
            continue
        if not semantica and not set(np.unique(valores).tolist()) <= {0, 1, 255}:
            informe["mascaras_no_binarias"].append(mascara.name)  # se binarizan (>0) al cargar; solo se avisa
        lesion = float((valores == 2).sum() / (valores > 0).sum()) if semantica else float((valores > 0).mean())
        if lesion == 0:
            informe["mascaras_vacias"].append(mascara.name)
        coberturas.append(lesion)
        validas.append(img)

    informe["pares_validos"] = len(validas)
    informe["duplicados"] = _duplicados(validas)
    if coberturas:
        informe["cobertura_media_lesion"] = round(float(np.mean(coberturas)) * 100, 2)
        informe["balance"] = {"pares_con_lesion": sum(c > 0 for c in coberturas),
                              "pares_sin_lesion": sum(c == 0 for c in coberturas)}
    _resumir(informe, minimo_pares, "segmentacion")
    if semantica and (informe["formatos_invalidos"] or informe["mascaras_huerfanas"]):
        informe["apto_para_entrenar"] = False
    return informe


def _resumir(informe: dict, minimo: int, tipo: str) -> None:
    p = informe["problemas"]
    for clave, texto in [("corruptas", "imagen(es) corruptas"), ("formatos_invalidos", "archivo(s) con formato inválido"),
                         ("imagenes_faltantes", "imagen(es) listadas que no existen"),
                         ("etiquetas_faltantes", "fila(s) sin etiqueta"), ("duplicados", "grupo(s) de duplicados"),
                         ("mascaras_faltantes", "imagen(es) sin máscara"),
                         ("mascaras_huerfanas", "máscara(s) sin imagen"),
                         ("mascaras_tamano_distinto", "máscara(s) con tamaño distinto a su imagen")]:
        if informe.get(clave):
            p.append(f"{len(informe[clave])} {texto}")
    if tipo == "clasificacion":
        if informe["clases_insuficientes"]:
            p.append(f"{len(informe['clases_insuficientes'])} clase(s) con menos de {minimo} imágenes")
        if informe["balance"].get("desbalanceado"):
            p.append(f"Clases desbalanceadas (ratio {informe['balance']['ratio']})")
        suficiente = informe["imagenes_validas"] >= minimo and not informe["clases_insuficientes"]
    else:
        suficiente = informe["pares_validos"] >= minimo
        if informe["pares_validos"] < minimo:
            p.append(f"Muestras insuficientes: {informe['pares_validos']} pares válidos (mínimo {minimo})")
    if informe.get("mascaras_vacias"):
        informe["avisos"] = [f"{len(informe['mascaras_vacias'])} máscara(s) vacías (imagen sin lesión)"]
    criticos = ["corruptas", "imagenes_faltantes", "etiquetas_faltantes", "mascaras_faltantes",
                "mascaras_tamano_distinto"]
    informe["apto_para_entrenar"] = bool(suficiente and not any(informe.get(c) for c in criticos))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Revisión de calidad del dataset de FitoScan")
    sub = ap.add_subparsers(dest="tipo", required=True)
    c = sub.add_parser("clasificacion")
    c.add_argument("--csv", type=Path, default=BACKEND_DIR / "dataset" / "metadata.csv")
    c.add_argument("--images", type=Path, default=BACKEND_DIR / "dataset" / "images")
    c.add_argument("--minimo-por-clase", type=int, default=MIN_POR_CLASE)
    s = sub.add_parser("segmentacion")
    s.add_argument("--images", type=Path, default=BACKEND_DIR / "dataset" / "segmentation" / "images")
    s.add_argument("--masks", type=Path, default=BACKEND_DIR / "dataset" / "segmentation" / "masks")
    s.add_argument("--minimo-pares", type=int, default=MIN_PARES_SEGMENTACION)
    ap.add_argument("--salida", type=Path, help="Guarda el informe JSON en esta ruta")
    args = ap.parse_args(argv)

    if args.tipo == "clasificacion":
        informe = revisar_clasificacion(args.csv, args.images, args.minimo_por_clase)
    else:
        informe = revisar_segmentacion(args.images, args.masks, args.minimo_pares)
    texto = json.dumps(informe, ensure_ascii=False, indent=2)
    if args.salida:
        args.salida.parent.mkdir(parents=True, exist_ok=True)
        args.salida.write_text(texto, encoding="utf-8")
    print(texto)
    return 0 if informe["apto_para_entrenar"] else 1


if __name__ == "__main__":
    sys.exit(main())
