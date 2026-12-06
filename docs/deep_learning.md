# Deep Learning en FitoScan

> **El aprendizaje es SUPERVISADO.** Tanto la clasificación (imagen → etiqueta de planta/enfermedad), como la segmentación (imagen → máscara de lesión) y el clasificador de intenciones (texto → intención) se entrenan con ejemplos **etiquetados por personas**. No hay aprendizaje no supervisado ni por refuerzo.

## 1. Clasificación visual (CNN)

```mermaid
flowchart LR
    A[Dataset] --> B[Control de calidad] --> C[Etiquetado] --> D[Preprocesamiento] --> E[Augmentation]
    E --> F["Split train / validation / test"] --> G[CNN] --> H[Evaluación] --> I[Modelo entrenado] --> J[Inferencia]
```

| Etapa | Implementación |
|---|---|
| Dataset | `backend/dataset/images/` + `metadata.csv` |
| Control de calidad | `python -m ml.dataset_quality clasificacion` (corruptas, duplicados, etiquetas faltantes, desbalance, muestras insuficientes, formatos inválidos) |
| Etiquetado | Columnas `planta`, `nombre_cientifico`, `enfermedad`, `estado` |
| Preprocesamiento | Redimensionado y normalización (`ml/dataset.py`) |
| Augmentation | Giros, rotación, zoom, brillo/contraste (solo en train) |
| Split | Estratificado train / validation / test, con semilla fija |
| CNN | Transfer learning con EfficientNetB0 o MobileNetV2 (ImageNet) + cabeza softmax, un modelo para planta y otro para enfermedad (`ml/train.py`) |
| Evaluación | Accuracy, Precision, Recall, F1-score y matriz de confusión (`models/metrics/`) |
| Inferencia | `app/services/cnn_service.py` + umbrales de confianza (`UMBRAL_PLANTA`, `UMBRAL_ENFERMEDAD`) |

## 2. Segmentación de la zona enferma (U-Net)

```mermaid
flowchart LR
    A["Imagen + máscara"] --> B[U-Net] --> C["Encoder<br/>(Conv + MaxPool)"] --> D[Bottleneck] --> E["Decoder<br/>(UpSampling + skip connections)"] --> F["Máscara predicha<br/>(sigmoide, umbral 0,5)"] --> G["IoU / Dice"]
```

- Arquitectura: `ml/segmentation/unet.py` (`construir_unet`). Pérdida BCE + Dice.
- Datos: `backend/dataset/segmentation/images/` y `.../masks/` (mismo nombre base; máscara 0/255).
- Calidad: `python -m ml.dataset_quality segmentacion` (incluye máscaras faltantes, huérfanas, de distinto tamaño y vacías).
- Entrenamiento: `python -m ml.segmentation.prepare_segmentation_dataset`, `train_segmentation`, `evaluate_segmentation`.
- Métricas: **IoU, Dice, Precision y Recall** (`ml/segmentation/metrics.py`).
- Salida en producción: máscara, imagen con la zona resaltada y **% de área afectada** = píxeles de lesión / píxeles de tejido vegetal visible.

> **Estado: pendiente de entrenamiento.** No hay dataset de máscaras todavía (mínimo exigido: 30 pares válidos; recomendable ≥ 300). Mientras tanto el servicio usa una **estimación por color (HSV)**, etiquetada como `heuristica_color` y marcada como *aproximada* en la API y en la interfaz. No se simulan ni se generan máscaras aleatorias.

## 3. Intenciones de Flora (TF-IDF + Regresión Logística)

```mermaid
flowchart LR
    T[Texto] --> N["Normalización<br/>(minúsculas, sin tildes)"] --> V["TF-IDF<br/>(palabras 1-2g + caracteres 3-5g)"] --> LR["LogisticRegression"] --> O["Intención + confianza"]
```

Aprendizaje supervisado sobre `backend/dataset/intents/intents.csv`. Entrenamiento: `python -m ml.intents.train_intent_classifier` (scikit-learn + joblib). Métricas: Accuracy, Precision, Recall, F1 y matriz de confusión en hold-out estratificado y validación cruzada de 5 pliegues. Ver `modelos_ia.md` para los valores reales.
