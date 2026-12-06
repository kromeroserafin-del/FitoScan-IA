"""
Entrenamiento SUPERVISADO del clasificador local de intenciones de Flora:
TF-IDF (n-gramas de palabras y caracteres) + Regresión Logística (scikit-learn), serializado con joblib.

Métricas (conjunto de prueba estratificado, nunca usado para entrenar): accuracy, precision, recall,
F1 (por clase y macro) y matriz de confusión. Además se reporta validación cruzada estratificada.
El modelo final se reentrena con TODO el corpus para el despliegue; las métricas reportadas son las del hold-out.

Uso (desde backend/):  python -m ml.intents.train_intent_classifier
"""
import argparse
import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedKFold, cross_val_predict, train_test_split
from sklearn.pipeline import FeatureUnion, Pipeline

from app.services.intent_text import normalizar
from ml.intents import INTENCIONES
from ml.train import _guardar_metricas, metricas

BACKEND_DIR = Path(__file__).resolve().parents[2]
CORPUS = BACKEND_DIR / "dataset" / "intents" / "intents.csv"
MODELS_DIR = BACKEND_DIR / "app" / "services" / "models"
MIN_POR_INTENCION = 8


def leer_corpus(ruta: Path) -> tuple[list[str], list[str]]:
    with open(ruta, encoding="utf-8-sig", newline="") as f:
        filas = [(r["texto"].strip(), r["intencion"].strip().upper()) for r in csv.DictReader(f)
                 if r.get("texto") and r.get("intencion")]
    desconocidas = {i for _, i in filas} - set(INTENCIONES)
    if desconocidas:
        raise ValueError(f"Intenciones desconocidas en el corpus: {sorted(desconocidas)}")
    textos, etiquetas = zip(*dict.fromkeys(filas))  # elimina duplicados exactos
    conteo = {i: etiquetas.count(i) for i in INTENCIONES}
    pocas = {i: n for i, n in conteo.items() if n < MIN_POR_INTENCION}
    if pocas:
        raise ValueError(f"Intenciones con menos de {MIN_POR_INTENCION} ejemplos: {pocas}")
    return list(textos), list(etiquetas)


def construir_pipeline() -> Pipeline:
    vec = FeatureUnion([
        ("palabras", TfidfVectorizer(preprocessor=normalizar, ngram_range=(1, 2), sublinear_tf=True)),
        ("caracteres", TfidfVectorizer(preprocessor=normalizar, analyzer="char_wb", ngram_range=(3, 5),
                                       sublinear_tf=True)),
    ])
    return Pipeline([("tfidf", vec),
                     ("clf", LogisticRegression(C=10.0, max_iter=2000, class_weight="balanced"))])


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--corpus", type=Path, default=CORPUS)
    ap.add_argument("--semilla", type=int, default=42)
    ap.add_argument("--test", type=float, default=0.25)
    args = ap.parse_args(argv)

    try:
        textos, etiquetas = leer_corpus(args.corpus)
    except (OSError, ValueError, KeyError) as exc:
        print(f"Corpus inválido: {exc}", file=sys.stderr)
        return 1

    idx = {c: i for i, c in enumerate(INTENCIONES)}
    y = np.array([idx[e] for e in etiquetas])
    x_tr, x_te, y_tr, y_te = train_test_split(textos, y, test_size=args.test, stratify=y, random_state=args.semilla)

    modelo = construir_pipeline().fit(x_tr, y_tr)
    m_test = metricas(list(y_te), list(modelo.predict(x_te)), INTENCIONES)

    k = min(5, int(np.bincount(y).min()))
    cv_pred = cross_val_predict(construir_pipeline(), textos, y, cv=StratifiedKFold(k, shuffle=True,
                                                                                    random_state=args.semilla))
    m_cv = metricas(list(y), list(cv_pred), INTENCIONES)

    final = construir_pipeline().fit(textos, y)
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(final, MODELS_DIR / "intent_classifier.joblib")
    meta = {
        "version": datetime.now(timezone.utc).strftime("intents-%Y%m%d"),
        "algoritmo": "TF-IDF + LogisticRegression", "aprendizaje": "supervisado",
        "intenciones": INTENCIONES,
        "entrenado_en": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "muestras": {"total": len(textos), "train_holdout": len(x_tr), "test_holdout": len(x_te)},
        "metricas_holdout": {"accuracy": m_test["accuracy"], "macro": m_test["macro"]},
        "metricas_validacion_cruzada": {"folds": k, "accuracy": m_cv["accuracy"], "macro": m_cv["macro"]},
        "advertencia": "Corpus pequeño escrito a mano: ampliar con consultas reales antes de confiar en producción.",
    }
    (MODELS_DIR / "intent_metadata.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2),
                                                     encoding="utf-8")
    _guardar_metricas(MODELS_DIR / "metrics", "intents_holdout", m_test)
    _guardar_metricas(MODELS_DIR / "metrics", "intents_cv", m_cv)
    print(json.dumps(meta, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
