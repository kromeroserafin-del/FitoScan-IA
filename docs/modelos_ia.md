# Modelos de IA

| Modelo | Tipo | Artefacto | Estado |
|---|---|---|---|
| Clasificador de planta | CNN (transfer learning, supervisado) | `app/services/models/plant_classifier.keras` + `plant_classes.json`, `model_version.json` | **Pendiente de entrenamiento** (sin dataset suficiente). Respaldo: Gemini Vision si está configurado; si no, 503. |
| Clasificador de enfermedad | CNN (transfer learning, supervisado) | `disease_classifier.keras` + `disease_classes.json` | **Pendiente de entrenamiento** |
| Segmentación de lesión | U-Net (supervisado) | `disease_segmentation.keras` + `segmentation_metadata.json` | **Pendiente de entrenamiento**. Respaldo: heurística de color HSV (`heuristica_color`), etiquetada como aproximada. |
| Intenciones de Flora | TF-IDF + LogisticRegression (supervisado) | `intent_classifier.joblib` + `intent_metadata.json` | **Entrenado** (versión `intents-20261101`) — rendimiento modesto, ver abajo |
| Flora (generación) | Gemini (externo) | — | Activo si `AI_API_KEY` está configurada |

## Métricas

| Modelo | Métricas evaluadas | Dónde se guardan |
|---|---|---|
| Clasificación visual | Accuracy, Precision, Recall, F1-score, matriz de confusión | `models/metrics/` |
| Segmentación | IoU, Dice, Precision, Recall (global y media por imagen) | `models/metrics/segmentation_metrics.json` |
| Intenciones | Accuracy, Precision, Recall, F1-score, matriz de confusión | `models/metrics/intents_holdout_*`, `intents_cv_*` |

### Intenciones (valores reales medidos)

| Evaluación | Accuracy | Precision (macro) | Recall (macro) | F1 (macro) |
|---|---|---|---|---|
| Hold-out 25 % (36 frases) | 0,639 | 0,676 | 0,658 | 0,655 |
| Validación cruzada 5 pliegues | 0,590 | 0,609 | 0,589 | 0,593 |

El corpus es pequeño (144 frases) y escrito a mano, por lo que la métrica es baja y se documenta como advertencia en los metadatos. Por eso los umbrales son conservadores: la intención solo se usa si la confianza ≥ 0,50 y el rechazo local de `FUERA_DE_DOMINIO` exige ≥ 0,80; en caso contrario Flora usa el filtro de Gemini como antes. **Ampliar el corpus con consultas reales mejorará el resultado.**

## Política de confianza

- Planta con confianza < `UMBRAL_PLANTA` → "Planta no reconocida".
- Enfermedad con confianza < `UMBRAL_ENFERMEDAD` → "Enfermedad no determinada" / "Resultado no concluyente".
- Si el modelo U-Net no existe, la API lo indica (`segmentacion.aproximada = true`, `/diagnostico/estado` → `pendiente_de_entrenamiento`).
- No se usan valores aleatorios ni resultados fijos para simular IA.

## Reentrenar

```
cd backend
python -m ml.train --backbone mobilenetv2 --epochs 10 --fine-tune-epochs 5     # clasificación (requiere dataset)
python -m ml.segmentation.train_segmentation --epochs 40                      # U-Net (requiere pares imagen/máscara)
python -m ml.intents.train_intent_classifier                                  # intenciones
```
