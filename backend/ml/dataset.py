"""
Lectura de metadatos del dataset de FitoScan.

La etiqueta de cada imagen sale EXCLUSIVAMENTE de dataset/metadata.csv, jamás del nombre del archivo:
  imagen,planta,nombre_cientifico,enfermedad,estado
  cafe_001.jpg,Café,Coffea arabica,Roya del café,Enferma
"""
import csv
import hashlib
import random
import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

COLUMNAS = ["imagen", "planta", "nombre_cientifico", "enfermedad", "estado"]
ETIQUETA_SANA = "Sana"
_ESTADOS_SANOS = {"sana", "sano", "saludable", "healthy"}
_SANAS = _ESTADOS_SANOS | {"planta sana", "planta saludable"}


class DatasetError(ValueError):
    """Metadatos inválidos o inconsistentes."""


@dataclass(frozen=True)
class Muestra:
    ruta: Path
    planta: str
    nombre_cientifico: str
    enfermedad: str  # "Sana" cuando no hay enfermedad

    @property
    def par(self) -> tuple[str, str]:
        return (self.planta, self.enfermedad)


def _limpiar(texto: str | None) -> str:
    return unicodedata.normalize("NFC", (texto or "").strip())


def leer_metadatos(
    csv_path: Path, images_dir: Path, omitir_faltantes: bool = False
) -> tuple[list[Muestra], list[str]]:
    """Devuelve (muestras, imágenes_faltantes). Sin `omitir_faltantes`, una imagen ausente es un error."""
    if not csv_path.is_file():
        raise DatasetError(f"No existe el archivo de metadatos: {csv_path}")

    muestras: list[Muestra] = []
    faltantes: list[str] = []
    cientificos: dict[str, str] = {}

    with open(csv_path, encoding="utf-8-sig", newline="") as f:
        lector = csv.DictReader(f)
        faltan = [c for c in COLUMNAS if c not in (lector.fieldnames or [])]
        if faltan:
            raise DatasetError(f"Faltan columnas en {csv_path.name}: {', '.join(faltan)}")

        for n, fila in enumerate(lector, start=2):
            imagen = _limpiar(fila["imagen"])
            if not imagen or imagen.startswith("#"):
                continue
            planta = _limpiar(fila["planta"])
            enfermedad = _limpiar(fila["enfermedad"])
            estado = _limpiar(fila["estado"]).lower()
            if not planta:
                raise DatasetError(f"Línea {n}: falta la planta de '{imagen}'")

            es_sana = estado in _ESTADOS_SANOS or enfermedad.lower() in _SANAS
            if es_sana:
                if enfermedad and enfermedad.lower() not in _SANAS:
                    raise DatasetError(f"Línea {n}: '{imagen}' está marcada como sana pero tiene enfermedad '{enfermedad}'")
                enfermedad = ETIQUETA_SANA
            elif not enfermedad:
                raise DatasetError(f"Línea {n}: '{imagen}' no indica la enfermedad ni que esté sana")

            cientifico = _limpiar(fila["nombre_cientifico"])
            if cientifico:
                if cientificos.setdefault(planta, cientifico) != cientifico:
                    raise DatasetError(f"Línea {n}: '{planta}' tiene dos nombres científicos distintos")

            ruta = images_dir / imagen
            if not ruta.is_file():
                faltantes.append(imagen)
                continue
            muestras.append(Muestra(ruta, planta, cientifico, enfermedad))

    if faltantes and not omitir_faltantes:
        lista = ", ".join(faltantes[:10]) + (" ..." if len(faltantes) > 10 else "")
        raise DatasetError(
            f"{len(faltantes)} imagen(es) listadas en {csv_path.name} no existen en {images_dir}: {lista}. "
            "Agrégalas o usa --omitir-faltantes."
        )
    # completar el nombre científico de todas las muestras de una especie
    muestras = [Muestra(m.ruta, m.planta, cientificos.get(m.planta, ""), m.enfermedad) for m in muestras]
    return muestras, faltantes


def dividir(
    muestras: list[Muestra], val: float, test: float, seed: int
) -> tuple[list[Muestra], list[Muestra], list[Muestra]]:
    """
    División estratificada por (planta, enfermedad), reproducible por `seed`.
    Grupos con menos de 3 imágenes van completos a entrenamiento.
    """
    grupos: dict[tuple[str, str], list[Muestra]] = defaultdict(list)
    for m in sorted(muestras, key=lambda m: str(m.ruta)):
        grupos[m.par].append(m)

    rng = random.Random(seed)
    train, validacion, prueba = [], [], []
    for par in sorted(grupos):
        items = grupos[par][:]
        rng.shuffle(items)
        n = len(items)
        if n < 3:
            train += items
            continue
        n_test = max(1, round(n * test)) if test > 0 else 0
        n_val = max(1, round(n * val)) if val > 0 else 0
        while n - n_test - n_val < 1:
            n_val, n_test = max(0, n_val - 1), max(0, n_test - 1)
        prueba += items[:n_test]
        validacion += items[n_test:n_test + n_val]
        train += items[n_test + n_val:]
    return train, validacion, prueba


def clases_de(muestras: list[Muestra]) -> tuple[list[str], list[str], dict[str, str]]:
    plantas = sorted({m.planta for m in muestras})
    enfermedades = sorted({m.enfermedad for m in muestras}, key=lambda e: (e != ETIQUETA_SANA, e))
    cientificos = {m.planta: m.nombre_cientifico for m in muestras if m.nombre_cientifico}
    return plantas, enfermedades, cientificos


def sha256_archivo(ruta: Path) -> str:
    return hashlib.sha256(ruta.read_bytes()).hexdigest()
