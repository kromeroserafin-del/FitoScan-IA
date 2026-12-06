"""
Convierte un dataset con carpetas estilo PlantVillage (p. ej. "Tomato___Late_blight/") al formato
de FitoScan: copia las imágenes a dataset/images/ y AGREGA filas a dataset/metadata.csv.

Es solo una herramienta de importación de datos; las etiquetas quedan en el CSV y el modelo las aprende.
Los nombres desconocidos se conservan tal cual: edita el CSV si quieres otro nombre.

Uso (desde backend/):
    python -m ml.import_plantvillage RUTA\\plantvillage --max-por-clase 300
"""
import argparse
import csv
import shutil
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from ml.dataset import COLUMNAS, ETIQUETA_SANA  # noqa: E402

PLANTAS = {
    "Apple": ("Manzana", "Malus domestica"), "Blueberry": ("Arándano", "Vaccinium corymbosum"),
    "Cherry_(including_sour)": ("Cereza", "Prunus cerasus"), "Cherry": ("Cereza", "Prunus cerasus"),
    "Corn_(maize)": ("Maíz", "Zea mays"), "Corn": ("Maíz", "Zea mays"),
    "Grape": ("Vid", "Vitis vinifera"), "Orange": ("Naranja", "Citrus sinensis"),
    "Peach": ("Durazno", "Prunus persica"), "Pepper,_bell": ("Pimiento", "Capsicum annuum"),
    "Pepper": ("Pimiento", "Capsicum annuum"), "Potato": ("Papa", "Solanum tuberosum"),
    "Raspberry": ("Frambuesa", "Rubus idaeus"), "Soybean": ("Soya", "Glycine max"),
    "Squash": ("Zapallo", "Cucurbita pepo"), "Strawberry": ("Fresa", "Fragaria x ananassa"),
    "Tomato": ("Tomate", "Solanum lycopersicum"),
}
ENFERMEDADES = {
    "healthy": ETIQUETA_SANA, "Apple_scab": "Sarna", "Black_rot": "Podredumbre negra",
    "Cedar_apple_rust": "Roya del cedro", "Powdery_mildew": "Oídio",
    "Cercospora_leaf_spot_Gray_leaf_spot": "Mancha foliar por Cercospora", "Common_rust_": "Roya común",
    "Common_rust": "Roya común", "Northern_Leaf_Blight": "Tizón foliar del norte",
    "Esca_(Black_Measles)": "Esca", "Leaf_blight_(Isariopsis_Leaf_Spot)": "Tizón foliar",
    "Haunglongbing_(Citrus_greening)": "Huanglongbing", "Bacterial_spot": "Mancha bacteriana",
    "Early_blight": "Tizón temprano", "Late_blight": "Tizón tardío", "Leaf_Mold": "Moho foliar",
    "Septoria_leaf_spot": "Septoriosis", "Spider_mites_Two-spotted_spider_mite": "Ácaros (araña roja)",
    "Target_Spot": "Mancha anillada", "Tomato_Yellow_Leaf_Curl_Virus": "Virus del rizado amarillo",
    "Tomato_mosaic_virus": "Virus del mosaico", "Leaf_scorch": "Quemadura foliar",
}
EXTENSIONES = {".jpg", ".jpeg", ".png"}


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("origen")
    p.add_argument("--metadata", default=str(BACKEND_DIR / "dataset" / "metadata.csv"))
    p.add_argument("--images", default=str(BACKEND_DIR / "dataset" / "images"))
    p.add_argument("--max-por-clase", type=int, default=0, help="0 = todas")
    a = p.parse_args()

    destino, csv_path = Path(a.images), Path(a.metadata)
    destino.mkdir(parents=True, exist_ok=True)
    nuevo = not csv_path.exists()
    total = 0
    with open(csv_path, "a", encoding="utf-8-sig" if nuevo else "utf-8", newline="") as f:
        w = csv.writer(f)
        if nuevo:
            w.writerow(COLUMNAS)
        for carpeta in sorted(d for d in Path(a.origen).iterdir() if d.is_dir()):
            crudo_planta, _, crudo_enf = carpeta.name.partition("___")
            planta, cientifico = PLANTAS.get(crudo_planta, (crudo_planta.replace("_", " "), ""))
            enfermedad = ENFERMEDADES.get(crudo_enf, crudo_enf.replace("_", " "))
            imagenes = sorted(i for i in carpeta.iterdir() if i.suffix.lower() in EXTENSIONES)
            if a.max_por_clase:
                imagenes = imagenes[: a.max_por_clase]
            for img in imagenes:
                nombre = f"{carpeta.name}__{img.name}"
                shutil.copy2(img, destino / nombre)
                w.writerow([nombre, planta, cientifico, enfermedad,
                            "Sana" if enfermedad == ETIQUETA_SANA else "Enferma"])
            total += len(imagenes)
            print(f"{carpeta.name}: {len(imagenes)} -> {planta} / {enfermedad}")
    print(f"Importadas {total} imágenes. Revisa {csv_path} antes de entrenar.")


if __name__ == "__main__":
    main()
