"""
Procesamiento de imágenes con OpenCV previo a la clasificación por los modelos CNN.

El MISMO preprocesamiento se usa en entrenamiento (ml/train.py) e inferencia, para evitar
desajustes. La normalización específica de cada backbone (EfficientNet / MobileNet) va dentro
del modelo guardado, por lo que aquí solo se entrega RGB float32 en el rango [0, 255].
"""
import cv2
import numpy as np

from app.core.config import settings


def leer_imagen_desde_bytes(contenido: bytes) -> np.ndarray:
    """Decodifica los bytes de la imagen subida a una matriz BGR de OpenCV."""
    arreglo = np.frombuffer(contenido, dtype=np.uint8)
    imagen = cv2.imdecode(arreglo, cv2.IMREAD_COLOR)
    if imagen is None:
        raise ValueError("No se pudo leer la imagen. Verifica el formato (JPG/PNG).")
    return imagen


def preparar_para_vision(contenido: bytes) -> tuple[bytes, str]:
    """Valida la imagen y la devuelve como JPEG (reducida si es muy grande) lista para un modelo multimodal."""
    imagen = leer_imagen_desde_bytes(contenido)
    alto, ancho = imagen.shape[:2]
    lado = max(alto, ancho)
    if lado > settings.GEMINI_VISION_MAX_SIDE:
        escala = settings.GEMINI_VISION_MAX_SIDE / lado
        imagen = cv2.resize(imagen, (int(ancho * escala), int(alto * escala)), interpolation=cv2.INTER_AREA)
    ok, buffer = cv2.imencode(".jpg", imagen, [cv2.IMWRITE_JPEG_QUALITY, 90])
    if not ok:
        raise ValueError("No se pudo procesar la imagen.")
    return buffer.tobytes(), "image/jpeg"


def leer_imagen_desde_archivo(ruta: str) -> np.ndarray:
    with open(ruta, "rb") as f:
        return leer_imagen_desde_bytes(f.read())


def imagen_a_rgb_redimensionada(imagen_bgr: np.ndarray, size: int | None = None) -> np.ndarray:
    """Redimensiona a (size, size) y convierte a RGB float32 [0, 255]. Forma (H, W, 3)."""
    size = size or settings.CNN_IMAGE_SIZE
    redimensionada = cv2.resize(imagen_bgr, (size, size), interpolation=cv2.INTER_AREA)
    return cv2.cvtColor(redimensionada, cv2.COLOR_BGR2RGB).astype("float32")


def preprocesar_para_cnn(imagen_bgr: np.ndarray, size: int | None = None) -> np.ndarray:
    """Tensor (1, H, W, 3) RGB float32 en [0, 255] listo para los modelos."""
    return np.expand_dims(imagen_a_rgb_redimensionada(imagen_bgr, size), axis=0)


def colores_foliares(imagen_bgr: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    hsv = cv2.cvtColor(imagen_bgr, cv2.COLOR_BGR2HSV)
    verde = cv2.inRange(hsv, (35, 40, 40), (95, 255, 255))
    anomalo = cv2.inRange(hsv, (8, 60, 40), (34, 255, 255))
    return verde, anomalo


def detectar_area_foliar(imagen_bgr: np.ndarray) -> float:
    """
    Estima el % de tejido foliar visible con coloración anómala (amarillo/marrón/necrótico)
    respecto al tejido vegetal visible (verde + anómalo). Ignora el fondo (suelo, cielo, macetas)
    en la medida de lo posible. Es una ESTIMACIÓN para apoyar la gravedad, no un diagnóstico.
    """
    verde, anomalo = colores_foliares(imagen_bgr)
    n_verde = cv2.countNonZero(verde)
    n_anomalo = cv2.countNonZero(anomalo)
    total = n_verde + n_anomalo
    if total == 0:
        return 0.0
    return round(100.0 * n_anomalo / total, 2)


def evaluar_calidad(imagen_bgr: np.ndarray) -> list[str]:
    """Advertencias de calidad (resolución, nitidez, iluminación) para pedir una imagen mejor."""
    avisos: list[str] = []
    alto, ancho = imagen_bgr.shape[:2]
    if min(alto, ancho) < 150:
        avisos.append("La resolución de la imagen es muy baja.")
    gris = cv2.cvtColor(imagen_bgr, cv2.COLOR_BGR2GRAY)
    if cv2.Laplacian(gris, cv2.CV_64F).var() < 40:
        avisos.append("La imagen parece desenfocada.")
    brillo = float(gris.mean())
    if brillo < 40:
        avisos.append("La imagen está demasiado oscura.")
    elif brillo > 220:
        avisos.append("La imagen está sobreexpuesta.")
    return avisos
