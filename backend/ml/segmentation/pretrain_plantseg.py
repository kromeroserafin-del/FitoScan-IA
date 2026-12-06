"""Preentrena la salida de lesión con las máscaras binarias oficiales de PlantSeg."""
import argparse
import json
import random
from pathlib import Path, PurePosixPath
from zipfile import ZipFile

import cv2
import numpy as np

from ml.segmentation.data import aumentar
from ml.segmentation.metrics import metricas_conjunto
from ml.segmentation.unet import construir_unet


def leer_split(zip_data, split, size, maximo):
    nombres = zip_data.namelist()
    targets = ("apple_", "soybean_", "wheat_")
    anotaciones = sorted(n for n in nombres if n.startswith(f"plantseg/annotations/{split}/")
                        and n.lower().endswith(".png") and PurePosixPath(n).name.lower().startswith(targets))
    fotos = {PurePosixPath(n).stem: n for n in nombres if n.startswith(f"plantseg/images/{split}/")
             and n.lower().endswith((".jpg", ".jpeg", ".png"))}
    xs, ys = [], []
    for planta in targets:
        grupo = [a for a in anotaciones if PurePosixPath(a).name.lower().startswith(planta)]
        random.Random(42).shuffle(grupo)
        n_validos = 0
        for anotacion in grupo:
            foto = fotos.get(PurePosixPath(anotacion).stem)
            if foto is None:
                continue
            imagen = cv2.imdecode(np.frombuffer(zip_data.read(foto), np.uint8), cv2.IMREAD_COLOR)
            mascara = cv2.imdecode(np.frombuffer(zip_data.read(anotacion), np.uint8), cv2.IMREAD_GRAYSCALE)
            if imagen is None or mascara is None or imagen.shape[:2] != mascara.shape:
                continue
            m = cv2.resize(mascara, (size, size), interpolation=cv2.INTER_NEAREST) > 0
            if not m.any():
                continue
            resized = cv2.resize(imagen, (size, size), interpolation=cv2.INTER_AREA)
            xs.append(cv2.cvtColor(resized, cv2.COLOR_BGR2RGB).astype("float32"))
            ys.append(m.astype("float32"))
            n_validos += 1
            if n_validos >= maximo:
                break
        print(f"{split} {planta}: {n_validos} pares", flush=True)
        if not n_validos:
            raise ValueError(f"Falta el grupo {planta} de {split}")
    return np.stack(xs), np.stack(ys)


def entrenar(archivo, salida, size=128, filtros=8, epochs=8, maximo=120, inicial=None):
    import tensorflow as tf

    tf.keras.utils.set_random_seed(42)
    with ZipFile(archivo) as z:
        x_tr, y_tr = leer_split(z, "train", size, maximo)
        x_va, y_va = leer_split(z, "val", size, max(12, maximo // 5))
        x_te, y_te = leer_split(z, "test", size, max(12, maximo // 5))
    rng = random.Random(42)

    def muestras():
        for i in rng.sample(range(len(x_tr)), len(x_tr)):
            yield aumentar(x_tr[i], y_tr[i], rng)

    def perdida(y, scores):
        p = tf.clip_by_value(scores[..., 2], 1e-6, 1.0 - 1e-6)
        y = tf.cast(y, p.dtype)
        bce = -tf.reduce_mean(3.0 * y * tf.math.log(p) + (1.0 - y) * tf.math.log1p(-p))
        inter = tf.reduce_sum(y * p, axis=(1, 2))
        dice = (2.0 * inter + 1.0) / (tf.reduce_sum(y + p, axis=(1, 2)) + 1.0)
        return bce + 1.0 - tf.reduce_mean(dice)

    datos = tf.data.Dataset.from_generator(
        muestras, output_signature=(tf.TensorSpec((size, size, 3), tf.float32), tf.TensorSpec((size, size), tf.float32)),
    ).batch(8).repeat().prefetch(1)
    modelo = construir_unet(size, filtros)
    if inicial:
        modelo.set_weights(tf.keras.models.load_model(inicial, compile=False).get_weights())
    modelo.compile(tf.keras.optimizers.Adam(0.0006), loss=perdida)
    salida.mkdir(parents=True, exist_ok=False)
    destino = salida / "plantseg-inicial.keras"
    historial = modelo.fit(
        datos, epochs=epochs, steps_per_epoch=(len(x_tr) + 7) // 8, validation_data=(x_va, y_va), verbose=2,
        callbacks=[
            tf.keras.callbacks.ModelCheckpoint(str(destino), monitor="val_loss", save_best_only=True),
            tf.keras.callbacks.EarlyStopping(monitor="val_loss", patience=4, restore_best_weights=True),
        ],
    )
    mejor = tf.keras.models.load_model(destino, compile=False)
    pred = mejor.predict(x_te, batch_size=8, verbose=0)[..., 2] >= 0.5
    informe = {
        "fuente": "https://zenodo.org/records/17719108",
        "muestras": {"train": len(x_tr), "validation": len(x_va), "test": len(x_te)},
        "metricas_test_lesion": metricas_conjunto(list(y_te > 0), list(pred)),
        "historial": {key: list(map(float, serie)) for key, serie in historial.history.items()},
    }
    (salida / "metricas_plantseg.json").write_text(json.dumps(informe, indent=2), encoding="utf-8")
    print(json.dumps(informe, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archivo", type=Path)
    parser.add_argument("salida", type=Path)
    parser.add_argument("--epochs", type=int, default=8)
    parser.add_argument("--maximo", type=int, default=120)
    parser.add_argument("--inicial", type=Path)
    args = parser.parse_args()
    entrenar(args.archivo, args.salida, epochs=args.epochs, maximo=args.maximo, inicial=args.inicial)
