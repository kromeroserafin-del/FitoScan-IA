"""
Entrenamiento SUPERVISADO de la U-Net de segmentación de la zona enferma.
Requiere dataset/segmentation/{images,masks} anotado y TensorFlow instalado.

Uso: python -m ml.segmentation.train_segmentation --epochs 40 --salida runs/unet-v1
Genera disease_segmentation.keras y segmentation_metadata.json en el directorio de la ejecución.
"""
import argparse
import json
import random
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from ml.dataset_quality import revisar_segmentacion
from ml.segmentation.data import (IMAGES_DIR, SegDatasetError, aumentar, cargar_conjunto,
                                  dividir_pares, listar_pares)
from ml.segmentation.metrics import metricas_conjunto


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--size", type=int, default=256)
    ap.add_argument("--epochs", type=int, default=40)
    ap.add_argument("--batch", type=int, default=8)
    ap.add_argument("--lr", type=float, default=1e-3)
    ap.add_argument("--semilla", type=int, default=42)
    ap.add_argument("--datos", type=Path, default=IMAGES_DIR.parent)
    ap.add_argument("--manifiesto", type=Path)
    ap.add_argument("--pesos-iniciales", type=Path)
    ap.add_argument("--salida", type=Path, required=True, help="Directorio nuevo para esta ejecución")
    ap.add_argument("--filtros-base", type=int, default=16)
    ap.add_argument("--dice", action="store_true", help="Añade Dice de tejido y lesión a la entropía")
    ap.add_argument("--forzar", action="store_true", help="Entrena aunque el control de calidad avise de problemas")
    args = ap.parse_args(argv)
    if args.size < 16 or args.size % 16 or min(args.batch, args.epochs, args.filtros_base) < 1 or args.lr <= 0:
        ap.error('El tamaño debe ser múltiplo de 16. Usa parámetros de entrenamiento positivos.')

    images_dir, masks_dir = args.datos / "images", args.datos / "masks"
    informe = revisar_segmentacion(images_dir, masks_dir, semantica=True)
    if not informe["apto_para_entrenar"] and not args.forzar:
        print(json.dumps(informe, ensure_ascii=False, indent=2))
        print("Dataset no apto: modelo PENDIENTE DE ENTRENAMIENTO.", file=sys.stderr)
        return 1
    try:
        train, val, test = dividir_pares(listar_pares(images_dir, masks_dir), args.manifiesto or args.datos / "pares.csv")
    except (SegDatasetError, OSError, KeyError) as exc:
        print(exc, file=sys.stderr)
        return 1

    try:
        import tensorflow as tf
    except ImportError:
        print("TensorFlow no está instalado (requiere Python 3.9-3.12).", file=sys.stderr)
        return 2
    from ml.segmentation.unet import construir_unet

    random.seed(args.semilla), np.random.seed(args.semilla), tf.random.set_seed(args.semilla)
    try:
        x_tr, y_tr = cargar_conjunto(train, args.size)
        x_va, y_va = cargar_conjunto(val, args.size)
        x_te, y_te = cargar_conjunto(test, args.size)
    except SegDatasetError as exc:
        print(exc, file=sys.stderr)
        return 1
    if any(set(np.unique(y)) != {0, 1, 2} for y in (y_tr, y_va, y_te)):
        print("Cada split debe representar las tres clases de segmentación.", file=sys.stderr)
        return 1
    conteos = np.bincount(y_tr.ravel(), minlength=3)
    pesos = np.minimum(np.sqrt(conteos.max() / conteos), 8).astype("float32")
    pesos /= np.average(pesos, weights=conteos).astype("float32")
    rng = random.Random(args.semilla)

    def generador():
        for i in rng.sample(range(len(x_tr)), len(x_tr)):
            imagen, mascara = aumentar(x_tr[i], y_tr[i], rng)
            yield imagen, mascara, pesos[mascara]

    ds = tf.data.Dataset.from_generator(
        generador, output_signature=(tf.TensorSpec((args.size, args.size, 3), tf.float32),
                                     tf.TensorSpec((args.size, args.size), tf.int32),
                                     tf.TensorSpec((args.size, args.size), tf.float32))).batch(args.batch).repeat()

    modelo = construir_unet(args.size, args.filtros_base)
    if args.pesos_iniciales:
        inicial = tf.keras.models.load_model(args.pesos_iniciales, compile=False)
        modelo.set_weights(inicial.get_weights())
    def perdida_semantica(y, scores):
        y = tf.reshape(tf.cast(y, tf.int32), tf.shape(scores)[:-1])
        cce = tf.keras.losses.sparse_categorical_crossentropy(y, scores)
        def perdida_dice(objetivo, prediccion):
            objetivo = tf.cast(objetivo, prediccion.dtype)
            inter = tf.reduce_sum(objetivo * prediccion, axis=(1, 2))
            total = tf.reduce_sum(objetivo + prediccion, axis=(1, 2))
            return 1.0 - (2.0 * inter + 1.0) / (total + 1.0)
        tejido = perdida_dice(y > 0, 1.0 - scores[..., 0])
        lesion = perdida_dice(y == 2, scores[..., 2])
        return cce + 0.35 * (tejido + lesion)[:, None, None]

    perdida = perdida_semantica if args.dice else "sparse_categorical_crossentropy"
    modelo.compile(tf.keras.optimizers.Adam(args.lr), loss=perdida,
                   metrics=[tf.keras.metrics.IoU(num_classes=3, target_class_ids=[2], sparse_y_pred=False, name="iou")])
    args.salida.mkdir(parents=True, exist_ok=False)
    destino = args.salida / "disease_segmentation.keras"
    callbacks = [
        tf.keras.callbacks.ModelCheckpoint(str(destino), monitor="val_iou", mode="max", save_best_only=True),
        tf.keras.callbacks.EarlyStopping(monitor="val_iou", mode="max", patience=8, restore_best_weights=True),
        tf.keras.callbacks.ReduceLROnPlateau(monitor="val_loss", patience=4, factor=0.5),
    ]
    historial = modelo.fit(ds, steps_per_epoch=(len(x_tr) + args.batch - 1) // args.batch,
                           epochs=args.epochs, validation_data=(x_va, y_va, pesos[y_va]), callbacks=callbacks, verbose=2)

    modelo = tf.keras.models.load_model(destino, compile=False)
    pred = modelo.predict(x_te, batch_size=args.batch, verbose=0).argmax(axis=-1)
    metricas = {
        "lesion": metricas_conjunto(list(y_te == 2), list(pred == 2)),
        "tejido": metricas_conjunto(list(y_te > 0), list(pred > 0)),
        "por_planta": {},
    }
    for planta in sorted({p for _, _, p in test}):
        indices = [i for i, (_, _, p) in enumerate(test) if p == planta]
        metricas["por_planta"][planta] = {
            "lesion": metricas_conjunto(list(y_te[indices] == 2), list(pred[indices] == 2)),
            "tejido": metricas_conjunto(list(y_te[indices] > 0), list(pred[indices] > 0)),
            "imagenes_con_lesion": int(np.any(y_te[indices] == 2, axis=(1, 2)).sum()),
        }
    meta = {
        "version": datetime.now(timezone.utc).strftime("unet-%Y%m%dT%H%M%SZ"),
        "arquitectura": "U-Net", "aprendizaje": "supervisado",
        "image_size": args.size, "semilla": args.semilla,
        "clases": ["fondo", "tejido_sin_lesion", "lesion"],
        "plantas_validadas": [],
        "entrenado_en": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "muestras": {"train": len(train), "validation": len(val), "test": len(test)},
        "metricas_test": metricas,
        "configuracion": {k: str(v) if isinstance(v, Path) else v for k, v in vars(args).items()},
        "historial": {nombre: [float(valor) for valor in curva]
                      for nombre, curva in historial.history.items()},
    }
    (args.salida / "segmentation_metadata.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2),
                                                             encoding="utf-8")
    print(json.dumps(meta, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
