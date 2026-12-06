"""
Entrenamiento reproducible de los modelos de FitoScan (TensorFlow/Keras + OpenCV).

  Modelo A -> especie vegetal      (plant_classifier.keras)
  Modelo B -> enfermedad / "Sana"  (disease_classifier.keras)

Ambos usan transfer learning (EfficientNetB0 o MobileNetV2 preentrenados en ImageNet):
primero se entrena solo la cabeza y luego se afinan las últimas capas del backbone.

Uso (desde backend/):
    python -m ml.train
    python -m ml.train --backbone mobilenetv2 --epochs 10 --fine-tune-epochs 5

Lee dataset/metadata.csv, separa train/val/test (estratificado), aplica data augmentation,
guarda modelos + clases + model_version.json en app/services/models/ y métricas en models/metrics/.
"""
import argparse
import csv
import json
import shutil
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.cnn_service import (  # noqa: E402
    ARCHIVO_CLASES_ENFERMEDAD,
    ARCHIVO_CLASES_PLANTA,
    ARCHIVO_MODELO_ENFERMEDAD,
    ARCHIVO_MODELO_PLANTA,
    ARCHIVO_VERSION,
)
from app.services.image_processing import imagen_a_rgb_redimensionada, leer_imagen_desde_archivo  # noqa: E402
from ml.dataset import DatasetError, clases_de, dividir, leer_metadatos, sha256_archivo  # noqa: E402


def construir_modelo(n_clases: int, backbone: str, size: int, pretrained: bool):
    """Backbone + GAP + Dropout + Dense softmax. La normalización va DENTRO del modelo (entrada 0-255)."""
    import tensorflow as tf

    pesos = "imagenet" if pretrained else None
    entrada = tf.keras.Input((size, size, 3))
    if backbone == "efficientnetb0":
        base = tf.keras.applications.EfficientNetB0(include_top=False, weights=pesos, input_shape=(size, size, 3))
        x = entrada  # EfficientNet ya incluye su capa de reescalado
    elif backbone == "mobilenetv2":
        base = tf.keras.applications.MobileNetV2(include_top=False, weights=pesos, input_shape=(size, size, 3))
        x = tf.keras.layers.Rescaling(1 / 127.5, offset=-1)(entrada)
    else:
        raise ValueError(f"Backbone no soportado: {backbone}")
    # Sin pesos preentrenados (solo pruebas) el backbone debe entrenarse; con ImageNet se congela primero.
    base.trainable = not pretrained
    x = base(x, training=False) if pretrained else base(x)
    x = tf.keras.layers.GlobalAveragePooling2D()(x)
    x = tf.keras.layers.Dropout(0.3)(x)
    salida = tf.keras.layers.Dense(n_clases, activation="softmax")(x)
    return tf.keras.Model(entrada, salida), base


def _dataset(muestras, indices, size, batch, entrenamiento, augment, seed):
    import tensorflow as tf

    rng = np.random.default_rng(seed)

    def generador():
        orden = list(range(len(muestras)))
        if entrenamiento:
            rng.shuffle(orden)
        for i in orden:
            img = imagen_a_rgb_redimensionada(leer_imagen_desde_archivo(str(muestras[i].ruta)), size)
            yield img, indices[i]

    ds = tf.data.Dataset.from_generator(
        generador,
        output_signature=(tf.TensorSpec((size, size, 3), tf.float32), tf.TensorSpec((), tf.int32)),
    )
    if entrenamiento:
        ds = ds.repeat()  # el número de pasos por época se indica en fit()
    ds = ds.batch(batch)
    if entrenamiento and augment is not None:
        ds = ds.map(lambda x, y: (augment(x, training=True), y), num_parallel_calls=tf.data.AUTOTUNE)
    return ds.prefetch(tf.data.AUTOTUNE)


def _augmentation(seed):
    import tensorflow as tf

    L = tf.keras.layers
    return tf.keras.Sequential([
        L.RandomFlip("horizontal_and_vertical", seed=seed),
        L.RandomRotation(0.1, seed=seed),
        L.RandomZoom(0.15, seed=seed),
        L.RandomBrightness(0.15, value_range=(0, 255), seed=seed),
        L.RandomContrast(0.15, seed=seed),
    ])


def metricas(y_real: list[int], y_pred: list[int], clases: list[str]) -> dict:
    """Accuracy, precision, recall, F1 por clase y macro, y matriz de confusión (filas=real, columnas=predicho)."""
    k = len(clases)
    matriz = np.zeros((k, k), dtype=int)
    for r, p in zip(y_real, y_pred):
        matriz[r, p] += 1
    por_clase = {}
    for i, nombre in enumerate(clases):
        tp = int(matriz[i, i])
        fp = int(matriz[:, i].sum() - tp)
        fn = int(matriz[i, :].sum() - tp)
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        por_clase[nombre] = {"precision": round(precision, 4), "recall": round(recall, 4),
                             "f1": round(f1, 4), "soporte": int(matriz[i, :].sum())}
    presentes = [v for v in por_clase.values() if v["soporte"] > 0]
    macro = {m: round(float(np.mean([v[m] for v in presentes])), 4) if presentes else 0.0
             for m in ("precision", "recall", "f1")}
    total = int(matriz.sum())
    return {
        "accuracy": round(float(np.trace(matriz) / total), 4) if total else 0.0,
        "macro": macro,
        "por_clase": por_clase,
        "matriz_confusion": matriz.tolist(),
        "clases": clases,
        "n_muestras": total,
    }


def _guardar_metricas(dir_metricas: Path, nombre: str, m: dict) -> None:
    dir_metricas.mkdir(parents=True, exist_ok=True)
    (dir_metricas / f"{nombre}_metrics.json").write_text(
        json.dumps(m, ensure_ascii=False, indent=2), encoding="utf-8")
    with open(dir_metricas / f"{nombre}_confusion_matrix.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["real\\predicho", *m["clases"]])
        for clase, fila in zip(m["clases"], m["matriz_confusion"]):
            w.writerow([clase, *fila])


def _entrenar_clasificador(nombre, clases, etiquetas, train, val, test, args, models_dir, dir_metricas):
    import tensorflow as tf

    idx = {c: i for i, c in enumerate(clases)}
    y_train = [idx[etiquetas(m)] for m in train]
    faltan = [c for c in clases if c not in {etiquetas(m) for m in train}]
    if faltan:
        raise DatasetError(f"[{nombre}] Clases sin imágenes de entrenamiento: {faltan}. Agrega más imágenes.")

    conteo = Counter(y_train)
    pesos = {i: len(y_train) / (len(clases) * conteo[i]) for i in range(len(clases))}
    augment = _augmentation(args.seed)
    pasos = max(1, -(-len(train) // args.batch_size))

    ds_train = _dataset(train, y_train, args.image_size, args.batch_size, True, augment, args.seed)
    ds_val = (_dataset(val, [idx[etiquetas(m)] for m in val], args.image_size, args.batch_size, False, None, args.seed)
              if val else None)

    modelo, base = construir_modelo(len(clases), args.backbone, args.image_size, not args.sin_preentrenar)
    callbacks = [tf.keras.callbacks.EarlyStopping(
        monitor="val_loss" if ds_val else "loss", patience=3, restore_best_weights=True)]

    def compilar(lr):
        modelo.compile(optimizer=tf.keras.optimizers.Adam(lr), loss="sparse_categorical_crossentropy",
                       metrics=["accuracy"])

    print(f"\n=== Modelo '{nombre}': {len(clases)} clases, {len(train)} imágenes de entrenamiento ===")
    compilar(args.lr)
    modelo.fit(ds_train, validation_data=ds_val, epochs=args.epochs, steps_per_epoch=pasos, class_weight=pesos,
               callbacks=callbacks, verbose=2)

    if args.fine_tune_epochs > 0:
        base.trainable = True
        for capa in base.layers[:-args.fine_tune_layers]:
            capa.trainable = False
        for capa in base.layers:
            if isinstance(capa, tf.keras.layers.BatchNormalization):
                capa.trainable = False
        compilar(args.lr / 100)
        modelo.fit(ds_train, validation_data=ds_val, epochs=args.fine_tune_epochs, steps_per_epoch=pasos, class_weight=pesos,
                   callbacks=callbacks, verbose=2)

    evaluacion = test or val
    if evaluacion:
        ds_eval = _dataset(evaluacion, [idx[etiquetas(m)] for m in evaluacion], args.image_size,
                           args.batch_size, False, None, args.seed)
        pred = np.argmax(modelo.predict(ds_eval, verbose=0), axis=1).tolist()
        m = metricas([idx[etiquetas(x)] for x in evaluacion], pred, clases)
        m["conjunto_evaluado"] = "test" if test else "validacion"
        _guardar_metricas(dir_metricas, nombre, m)
        print(f"[{nombre}] {m['conjunto_evaluado']}: accuracy={m['accuracy']:.3f} "
              f"precision={m['macro']['precision']:.3f} recall={m['macro']['recall']:.3f} f1={m['macro']['f1']:.3f}")
    else:
        m = None
        print(f"[{nombre}] AVISO: no hay imágenes de validación/prueba (dataset muy pequeño); sin métricas.")

    destino = models_dir / (ARCHIVO_MODELO_PLANTA if nombre == "plant" else ARCHIVO_MODELO_ENFERMEDAD)
    modelo.save(destino)
    return m


def entrenar(args) -> dict:
    import tensorflow as tf

    tf.keras.utils.set_random_seed(args.seed)
    models_dir = Path(args.models_dir)
    models_dir.mkdir(parents=True, exist_ok=True)

    muestras, faltantes = leer_metadatos(Path(args.metadata), Path(args.images), args.omitir_faltantes)
    if faltantes:
        print(f"AVISO: se omiten {len(faltantes)} imágenes inexistentes: {faltantes[:5]}...")
    plantas, enfermedades, cientificos = clases_de(muestras)
    if len(plantas) < 2 or len(enfermedades) < 2:
        raise DatasetError(
            f"Se necesitan al menos 2 plantas y 2 enfermedades/estados distintos (hay {len(plantas)} y {len(enfermedades)})."
        )

    train, val, test = dividir(muestras, args.val_size, args.test_size, args.seed)
    print(f"Imágenes: {len(muestras)} (train={len(train)}, val={len(val)}, test={len(test)})")
    print(f"Plantas: {plantas}\nEnfermedades: {enfermedades}")

    dir_metricas = models_dir / "metrics"
    m_planta = _entrenar_clasificador("plant", plantas, lambda m: m.planta, train, val, test, args, models_dir, dir_metricas)
    m_enf = _entrenar_clasificador("disease", enfermedades, lambda m: m.enfermedad, train, val, test, args, models_dir, dir_metricas)

    (models_dir / ARCHIVO_CLASES_PLANTA).write_text(
        json.dumps({"clases": plantas, "nombres_cientificos": cientificos}, ensure_ascii=False, indent=2), encoding="utf-8")
    (models_dir / ARCHIVO_CLASES_ENFERMEDAD).write_text(
        json.dumps({"clases": enfermedades}, ensure_ascii=False, indent=2), encoding="utf-8")

    ahora = datetime.now(timezone.utc)
    sha = sha256_archivo(Path(args.metadata))
    version = {
        "version": f"{ahora:%Y%m%d-%H%M%S}-{sha[:8]}",
        "entrenado_en": ahora.isoformat(timespec="seconds"),
        "backbone": args.backbone,
        "preentrenado_imagenet": not args.sin_preentrenar,
        "image_size": args.image_size,
        "entrada": "RGB float32 0-255 (la normalización va dentro del modelo)",
        "semilla": args.seed,
        "epocas": args.epochs,
        "epocas_fine_tuning": args.fine_tune_epochs,
        "imagenes": {"train": len(train), "val": len(val), "test": len(test)},
        "dataset_metadata_sha256": sha,
        "plantas": plantas,
        "enfermedades": enfermedades,
        "pares_planta_enfermedad": [list(p) for p in sorted({m.par for m in muestras})],
        "metricas": {
            "planta": {"accuracy": m_planta["accuracy"], **m_planta["macro"]} if m_planta else None,
            "enfermedad": {"accuracy": m_enf["accuracy"], **m_enf["macro"]} if m_enf else None,
        },
        "tensorflow": tf.__version__,
    }
    (models_dir / ARCHIVO_VERSION).write_text(json.dumps(version, ensure_ascii=False, indent=2), encoding="utf-8")

    if not args.sin_archivar:
        archivo = models_dir / "versions" / version["version"]
        archivo.mkdir(parents=True, exist_ok=True)
        for nombre in (ARCHIVO_MODELO_PLANTA, ARCHIVO_MODELO_ENFERMEDAD, ARCHIVO_CLASES_PLANTA,
                       ARCHIVO_CLASES_ENFERMEDAD, ARCHIVO_VERSION):
            shutil.copy2(models_dir / nombre, archivo / nombre)
        shutil.copytree(dir_metricas, archivo / "metrics", dirs_exist_ok=True)

    print(f"\nModelos guardados en {models_dir} (versión {version['version']})")
    print("ENTRENAMIENTO COMPLETADO CORRECTAMENTE")
    return version


def parsear_argumentos(argv=None):
    p = argparse.ArgumentParser(description="Entrena los modelos de planta y enfermedad de FitoScan.")
    p.add_argument("--metadata", default=str(BACKEND_DIR / "dataset" / "metadata.csv"))
    p.add_argument("--images", default=str(BACKEND_DIR / "dataset" / "images"))
    p.add_argument("--models-dir", default=str(BACKEND_DIR / "app" / "services" / "models"))
    p.add_argument("--backbone", choices=["efficientnetb0", "mobilenetv2"], default="efficientnetb0")
    p.add_argument("--image-size", type=int, default=224)
    p.add_argument("--batch-size", type=int, default=32)
    p.add_argument("--epochs", type=int, default=10)
    p.add_argument("--fine-tune-epochs", type=int, default=5)
    p.add_argument("--fine-tune-layers", type=int, default=30)
    p.add_argument("--lr", type=float, default=1e-3)
    p.add_argument("--val-size", type=float, default=0.15)
    p.add_argument("--test-size", type=float, default=0.15)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--omitir-faltantes", action="store_true", help="Ignora imágenes del CSV que no existan.")
    p.add_argument("--sin-preentrenar", action="store_true", help="Sin pesos ImageNet (solo para pruebas).")
    p.add_argument("--sin-archivar", action="store_true", help="No copia el modelo a models/versions/.")
    return p.parse_args(argv)


if __name__ == "__main__":
    try:
        entrenar(parsear_argumentos())
    except DatasetError as err:
        print(f"ERROR en el dataset: {err}", file=sys.stderr)
        sys.exit(1)

