"""
Prepara el dataset de segmentación: valida calidad, verifica pares imagen/máscara y escribe un manifiesto
de la división train/validation/test (reproducible). NO fabrica máscaras: deben anotarse manualmente
(p. ej. con CVAT, Label Studio o LabelMe) y exportarse como PNG con 0 = fondo, 1 = tejido sin lesión, 2 = lesión.

Uso (desde backend/):  python -m ml.segmentation.prepare_segmentation_dataset
"""
import argparse
import json
import sys
from pathlib import Path

from ml.dataset_quality import revisar_segmentacion
from ml.segmentation.data import BACKEND_DIR, IMAGES_DIR, MASKS_DIR, SegDatasetError, dividir_pares, listar_pares


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifiesto", type=Path, default=IMAGES_DIR.parent / "pares.csv")
    ap.add_argument("--salida", default=str(BACKEND_DIR / "dataset" / "segmentation" / "split.json"))
    args = ap.parse_args(argv)

    informe = revisar_segmentacion(IMAGES_DIR, MASKS_DIR, semantica=True)
    print(json.dumps(informe, ensure_ascii=False, indent=2))
    if not informe["apto_para_entrenar"]:
        print("\nDataset NO apto para entrenar. Corrige los problemas indicados.", file=sys.stderr)
        return 1
    try:
        train, val, test = dividir_pares(listar_pares(), args.manifiesto)
    except (SegDatasetError, OSError, KeyError) as exc:
        print(f"\n{exc}", file=sys.stderr)
        return 1
    split = {
             "train": [i.name for i, _, _ in train], "validation": [i.name for i, _, _ in val],
             "test": [i.name for i, _, _ in test]}
    Path(args.salida).write_text(json.dumps(split, indent=2), encoding="utf-8")
    print(f"\nDivisión guardada en {args.salida}: train={len(train)} val={len(val)} test={len(test)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
