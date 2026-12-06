# Dataset y control de calidad

El aprendizaje es **supervisado**: todo dato de entrenamiento necesita etiqueta (o máscara) hecha por una persona.

## Datasets requeridos

| Dataset | Ubicación | Estado | Mínimo exigido por el verificador |
|---|---|---|---|
| Clasificación de plantas/enfermedades | `backend/dataset/images/` + `backend/dataset/metadata.csv` (`imagen,planta,nombre_cientifico,enfermedad,estado`) | **Insuficiente** — solo un CSV de ejemplo; **pendiente de entrenamiento** | 20 imágenes por clase |
| Segmentación de lesiones | `backend/dataset/segmentation/images/` y `.../masks/` (mismo nombre base; máscara 0 = fondo, 255 = lesión) | **Vacío** — **pendiente de entrenamiento** | 30 pares válidos (recomendable ≥ 300) |
| Intenciones de Flora | `backend/dataset/intents/intents.csv` (`texto,intencion`) | 144 frases escritas a mano (≈ 13–17 por intención); modelo entrenado, **corpus a ampliar** con consultas reales | — |

## Revisión de calidad

```
cd backend
python -m ml.dataset_quality clasificacion
python -m ml.dataset_quality segmentacion
```

| Control | Clasificación | Segmentación |
|---|---|---|
| Imágenes corruptas | ✔ | ✔ (imagen y máscara) |
| Formatos inválidos (solo jpg/jpeg/png/bmp/webp…) | ✔ | ✔ |
| Duplicados (hash SHA-256) | ✔ | ✔ |
| Etiquetas faltantes (planta/enfermedad vacías) | ✔ | — |
| Imágenes listadas en el CSV que no existen | ✔ | — |
| Máscaras faltantes / huérfanas | — | ✔ |
| Máscara de tamaño distinto a la imagen / vacía / no binaria | — | ✔ |
| Clases desbalanceadas (razón > 5) | ✔ | informa pares con/sin lesión |
| Muestras insuficientes | ✔ (por clase) | ✔ (por pares) |

El informe incluye `apto_para_entrenar`. Los scripts de entrenamiento **se niegan a entrenar** (salida distinta de 0, mensaje "pendiente de entrenamiento") si el dataset no es apto; nunca se rellenan datos sintéticos ni aleatorios.

## Cómo preparar los datos de segmentación

1. Fotografiar hojas con lesiones (buena luz, hoja enfocada).
2. Anotar la lesión con una herramienta de máscaras (p. ej. CVAT, Labelme) y exportar PNG 0/255 con el mismo nombre del archivo de imagen.
3. Ejecutar `python -m ml.dataset_quality segmentacion` y corregir los problemas.
4. `python -m ml.segmentation.prepare_segmentation_dataset` (genera `split.json` train/val/test estratificado y reproducible).
5. `python -m ml.segmentation.train_segmentation` y `python -m ml.segmentation.evaluate_segmentation`.
