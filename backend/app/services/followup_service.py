"""
Comparación determinista de la evolución de un cultivo entre dos observaciones sucesivas (t0 -> t1 -> t2...).

Resultados posibles: Mejorando, Sin cambios significativos, Empeorando, Saludable, No concluyente.

Criterio:
1. Si la observación actual no tiene gravedad determinada (o la anterior tampoco) -> No concluyente.
2. Si la planta actual está sana -> Saludable.
3. Si ambas observaciones tienen % de área afectada medido con U-Net, se compara
   el área: un cambio de al menos `umbral` puntos porcentuales es mejora/empeoramiento; menos es "sin cambios
   significativos". Áreas de métodos distintos no son comparables.
4. En otro caso se compara la gravedad (Baja < Media < Alta).
"""
from app.core.config import settings

MEJORANDO = "Mejorando"
SIN_CAMBIOS = "Sin cambios significativos"
EMPEORANDO = "Empeorando"
SALUDABLE = "Saludable"
NO_CONCLUYENTE = "No concluyente"

EVOLUCIONES = (MEJORANDO, SIN_CAMBIOS, EMPEORANDO, SALUDABLE, NO_CONCLUYENTE)
# "Sin cambios" es la etiqueta anterior; sigue existiendo en datos ya guardados.
SIN_CAMBIOS_LEGADO = "Sin cambios"


def _nivel(gravedad: str | None) -> int | None:
    valor = (gravedad or "").strip().lower()
    if valor in {"ninguna", "sana", "saludable"}:
        return 0
    return {"baja": 1, "media": 2, "alta": 3}.get(valor)


def evolucion_inicial(gravedad: str) -> str:
    """Etiqueta del primer registro (t0), que no tiene observación previa con la cual compararse."""
    nivel = _nivel(gravedad)
    if nivel is None:
        return NO_CONCLUYENTE
    return SALUDABLE if nivel == 0 else SIN_CAMBIOS


def calcular_evolucion(
    gravedad_anterior: str,
    gravedad_actual: str,
    area_anterior: float | None = None,
    area_actual: float | None = None,
    metodo_anterior: str | None = None,
    metodo_actual: str | None = None,
    umbral: float | None = None,
) -> str:
    anterior, actual = _nivel(gravedad_anterior), _nivel(gravedad_actual)
    if actual == 0:
        return SALUDABLE
    if actual is None or anterior is None:
        return NO_CONCLUYENTE

    cambio = variacion_area(area_anterior, area_actual, metodo_anterior, metodo_actual)
    if cambio is not None:
        umbral = settings.SEGUIMIENTO_UMBRAL_CAMBIO_AREA if umbral is None else umbral
        if cambio >= umbral:
            return EMPEORANDO
        if cambio <= -umbral:
            return MEJORANDO
        return SIN_CAMBIOS

    if actual == anterior:
        return SIN_CAMBIOS
    return MEJORANDO if actual < anterior else EMPEORANDO


def variacion_area(area_anterior: float | None, area_actual: float | None,
                   metodo_anterior: str | None, metodo_actual: str | None) -> float | None:
    """Cambio en puntos porcentuales (negativo = reducción), solo si las áreas son comparables."""
    if area_anterior is None or area_actual is None or metodo_anterior != "unet" or metodo_actual != "unet":
        return None
    return round(area_actual - area_anterior, 2)
