"""Métricas de segmentación (NumPy puro): IoU, Dice, Precision y Recall sobre máscaras binarias."""
import numpy as np


def _binarias(real: np.ndarray, predicha: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    if real.shape != predicha.shape:
        raise ValueError(f"Las máscaras tienen formas distintas: {real.shape} vs {predicha.shape}")
    return real.astype(bool), predicha.astype(bool)


def conteos(real: np.ndarray, predicha: np.ndarray) -> tuple[int, int, int]:
    """(TP, FP, FN) en píxeles."""
    r, p = _binarias(real, predicha)
    return int((r & p).sum()), int((~r & p).sum()), int((r & ~p).sum())


def _metricas_de_conteos(tp: int, fp: int, fn: int) -> dict:
    # Sin lesión real ni predicha la coincidencia es perfecta; con alguna de las dos, las razones se definen por conteo.
    def razon(num: float, den: float, vacio: float) -> float:
        return vacio if den == 0 else num / den

    return {
        "iou": razon(tp, tp + fp + fn, 1.0),
        "dice": razon(2 * tp, 2 * tp + fp + fn, 1.0),
        "precision": razon(tp, tp + fp, 1.0 if fn == 0 else 0.0),
        "recall": razon(tp, tp + fn, 1.0 if fp == 0 else 0.0),
    }


def metricas_mascara(real: np.ndarray, predicha: np.ndarray) -> dict:
    return _metricas_de_conteos(*conteos(real, predicha))


def metricas_conjunto(reales: list[np.ndarray], predichas: list[np.ndarray]) -> dict:
    """Métricas globales (suma de píxeles) y media por imagen."""
    if not reales or len(reales) != len(predichas):
        raise ValueError("Se requieren listas no vacías y del mismo tamaño")
    tp = fp = fn = 0
    por_imagen = []
    for r, p in zip(reales, predichas):
        a, b, c = conteos(r, p)
        tp, fp, fn = tp + a, fp + b, fn + c
        por_imagen.append(_metricas_de_conteos(a, b, c))
    global_ = _metricas_de_conteos(tp, fp, fn)
    media = {k: float(np.mean([m[k] for m in por_imagen])) for k in global_}
    return {"global": {k: round(v, 4) for k, v in global_.items()},
            "media_por_imagen": {k: round(v, 4) for k, v in media.items()},
            "imagenes": len(reales)}
