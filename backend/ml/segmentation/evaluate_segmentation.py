"""
Evalúa el modelo U-Net entrenado sobre el subconjunto de test: IoU, Dice, Precision y Recall.

Uso (desde backend/):  python -m ml.segmentation.evaluate_segmentation
"""
import argparse
import json
from pathlib import Path

import cv2
import numpy as np
import sys


from app.services.segmentation_service import ARCHIVO_ONNX, _ModeloOnnx, clases_semanticas
from ml.segmentation.data import (BACKEND_DIR, SegDatasetError, cargar_conjunto, dividir_pares, listar_pares)
from ml.segmentation.metrics import metricas_conjunto

MODELS_DIR = BACKEND_DIR / "app" / "services" / "models"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--modelo", type=Path, default=MODELS_DIR)
    parser.add_argument("--datos", type=Path, default=BACKEND_DIR / "dataset/segmentation")
    parser.add_argument("--manifiesto", type=Path)
    parser.add_argument("--sanas", type=Path, help="Subcarpetas por cultivo con fotos sanas independientes")
    parser.add_argument("--calibrar", action="store_true", help="Elige el umbral usando solo la validación")
    parser.add_argument("--onnx", action="store_true", help="Evalúa el artefacto CPU desplegable")
    args = parser.parse_args()
    ruta = args.modelo / (ARCHIVO_ONNX if args.onnx else "disease_segmentation.keras")
    ruta_meta = args.modelo / "segmentation_metadata.json"
    if not ruta.is_file() or not ruta_meta.is_file():
        print("Modelo de segmentación no entrenado (pendiente de entrenamiento).", file=sys.stderr)
        return 1
    meta = json.loads(ruta_meta.read_text(encoding="utf-8"))
    try:
        _, validacion, test = dividir_pares(listar_pares(args.datos / "images", args.datos / "masks"),
                                      args.manifiesto or args.datos / "pares.csv")
    except (SegDatasetError, OSError, KeyError) as exc:
        print(exc, file=sys.stderr)
        return 1
    if args.onnx:
        modelo = _ModeloOnnx(ruta, meta["image_size"])

        def predecir(lote):
            return np.concatenate([modelo.predict(imagen[None], verbose=0) for imagen in lote])
    else:
        import tensorflow as tf

        modelo = tf.keras.models.load_model(ruta, compile=False)

        def predecir(lote):
            return modelo.predict(lote, verbose=0)
    x, y = cargar_conjunto(test, meta["image_size"])
    umbral = float(meta.get("umbral_lesion", 0.0))
    if args.calibrar:
        xv, yv = cargar_conjunto(validacion, meta["image_size"])
        pv = predecir(xv)
        fondo = yv == 0
        opciones = []
        for candidato in (0.0, 0.45, 0.55, 0.65, 0.75, 0.85):
            estimado = clases_semanticas(pv, candidato) == 2
            error_fondo = float((estimado & fondo).sum() / fondo.sum())
            iou = metricas_conjunto(list(yv == 2), list(estimado))["global"]["iou"]
            opciones.append((error_fondo <= 0.01, iou, -error_fondo, candidato))
        umbral = max(opciones)[-1]
    pred = clases_semanticas(predecir(x), umbral)
    resultado = {"umbral_lesion": umbral, "lesion": metricas_conjunto(list(y == 2), list(pred == 2)),
                 "tejido": metricas_conjunto(list(y > 0), list(pred > 0))}
    resultado["por_planta"] = {}
    for planta in sorted({p for _, _, p in test}):
        indices = [i for i, (_, _, p) in enumerate(test) if p == planta]
        real, estimado = y[indices], pred[indices]
        fondo = real == 0
        tejido_real = (real > 0).sum(axis=(1, 2))
        tejido_estimado = (estimado > 0).sum(axis=(1, 2))
        validos = tejido_estimado > 0
        area_real = (real[validos] == 2).sum(axis=(1, 2)) / tejido_real[validos]
        area_estimada = (estimado[validos] == 2).sum(axis=(1, 2)) / tejido_estimado[validos]
        medidas = {
            "lesion": metricas_conjunto(list(real == 2), list(estimado == 2)),
            "tejido": metricas_conjunto(list(real > 0), list(estimado > 0)),
            "lesion_en_fondo_pct": round(float(100 * ((estimado == 2) & fondo).sum() / fondo.sum()), 2),
            "imagenes_sin_tejido_predicho": int((~validos).sum()),
            "error_medio_area_pp": round(float(100 * np.abs(area_real - area_estimada).mean()), 2) if validos.any() else None,
        }
        resultado["por_planta"][planta] = medidas
    if args.sanas:
        resultado["fotos_sanas"] = {}
        for carpeta in sorted(p for p in args.sanas.iterdir() if p.is_dir()):
            fotos = []
            for ruta in sorted(carpeta.glob("*.jpg")):
                img = cv2.imdecode(np.frombuffer(ruta.read_bytes(), np.uint8), cv2.IMREAD_COLOR)
                if img is not None:
                    img = cv2.resize(img, (meta["image_size"], meta["image_size"]), interpolation=cv2.INTER_AREA)
                    fotos.append(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
            if fotos:
                sanas = clases_semanticas(predecir(np.asarray(fotos, dtype=np.float32)), umbral)
                tejido = (sanas > 0).sum(axis=(1, 2))
                fracciones = 100 * (sanas[tejido > 0] == 2).sum(axis=(1, 2)) / tejido[tejido > 0]
                resultado["fotos_sanas"][carpeta.name] = {
                    "muestras": len(fotos),
                    "sin_tejido": int((tejido == 0).sum()),
                    "mediana_pct": round(float(np.median(fracciones)), 2) if len(fracciones) else None,
                    "p95_pct": round(float(np.percentile(fracciones, 95)), 2) if len(fracciones) else None,
                }
    nombre_salida = "segmentation_metrics_onnx.json" if args.onnx else "segmentation_metrics.json"
    salida = args.modelo / "metrics" / nombre_salida
    salida.parent.mkdir(parents=True, exist_ok=True)
    salida.write_text(json.dumps(resultado, indent=2), encoding="utf-8")
    print(json.dumps(resultado, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
