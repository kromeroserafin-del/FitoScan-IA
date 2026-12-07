"""
Endpoint de diagnóstico por imagen. Flujo:
imagen subida -> modelo de planta + modelo de enfermedad (CNN) -> validación de confianza
-> gravedad -> explicación/recomendaciones (Flora sobre el resultado del CNN) -> historial.
"""
import asyncio
import logging
from contextlib import suppress
from datetime import timedelta
from hashlib import sha256
from pathlib import Path
from time import time
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Request, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import and_, case, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import settings
from app.core.security import create_access_token
from app.db.database import SessionLocal, get_db
from app.api.routes import seguimiento
from app.models.diagnosis import Diagnostico, TrabajoDiagnostico
from app.models.seguimiento import RegistroSeguimiento, SeguimientoCultivo
from app.models.user import Usuario
from app.schemas.diagnosis import DiagnosticoOut, EstadoModeloOut
from app.services import segmentation_service
from app.services.cnn_service import cnn_service
from app.services.diagnosis_service import DiagnosticoNoDisponible, a_salida, diagnosticar, guardar_diagnostico
from app.services.gemini_vision_service import gemini_vision_disponible

logger = logging.getLogger("fitoscan.diagnostico")

router = APIRouter(prefix="/diagnostico", tags=["Diagnóstico"])

FORMATOS_PERMITIDOS = {"image/jpeg", "image/png", "image/jpg"}
TAMANO_MAXIMO_BYTES = 10 * 1024 * 1024
TIEMPO_TRABAJO = 300
RETENCION_TRABAJO = 7 * 86400
VIGENCIA_TRABAJO = 40
_trabajo_activo = asyncio.Lock()


@router.get("/estado", response_model=EstadoModeloOut)
@router.get("/modelo", response_model=EstadoModeloOut, include_in_schema=False)
def estado_modelo(usuario: Usuario = Depends(get_current_user)):
    """Estado del diagnóstico: `disponible` es True si hay CNN local o Gemini Vision."""
    estado = cnn_service.estado()
    gemini = gemini_vision_disponible()
    estado["fuente_activa"] = "cnn" if estado["disponible"] else ("gemini_vision" if gemini else "ninguna")
    estado["gemini_vision"] = gemini
    estado["segmentacion"] = segmentation_service.estado()
    estado["disponible"] = estado["disponible"] or gemini
    return EstadoModeloOut(**estado)


async def _leer_foto(imagen: UploadFile) -> bytes:
    if imagen.content_type not in FORMATOS_PERMITIDOS:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Formato de imagen no soportado")

    contenido = await imagen.read(TAMANO_MAXIMO_BYTES + 1)
    if len(contenido) > TAMANO_MAXIMO_BYTES:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="La imagen supera los 10 MB")
    return contenido


async def _analizar_foto(contenido: bytes, tipo: str) -> dict:
    try:
        return await diagnosticar(contenido, "image/png" if tipo == "image/png" else "image/jpeg")
    except ValueError as err:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(err))
    except DiagnosticoNoDisponible as err:
        logger.error("Diagnóstico no disponible: %s", err.detalle_tecnico)
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(err))


def _guardar_resultado(db: Session, usuario_id: int, resultado: dict, contenido: bytes, tipo: str,
                       trabajo: TrabajoDiagnostico | None = None) -> Diagnostico:
    diagnostico = guardar_diagnostico(db, usuario_id, resultado)
    imagen_guardada = mascara_guardada = binaria_guardada = None
    try:
        diagnostico.archivo_imagen, imagen_guardada = seguimiento._guardar_archivo(usuario_id, contenido, tipo)
        diagnostico.archivo_mascara, mascara_guardada = seguimiento._guardar_mascara(usuario_id, resultado)
        diagnostico.archivo_mascara_binaria, binaria_guardada = seguimiento._guardar_mascara(usuario_id, resultado, "mascara_png")
        if trabajo is not None:
            trabajo.estado = "completado"
            trabajo.diagnostico_id = diagnostico.id
            trabajo.motivo_segmentacion = resultado.get("motivo_segmentacion")
            trabajo.vence_en = time() + RETENCION_TRABAJO
        db.commit()
    except Exception:
        db.rollback()
        for ruta in (imagen_guardada, mascara_guardada, binaria_guardada):
            if ruta:
                ruta.unlink(missing_ok=True)
        raise
    db.refresh(diagnostico)
    return diagnostico


@router.post("/analizar", response_model=DiagnosticoOut)
async def analizar_imagen(
    imagen: UploadFile = File(...),
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(get_current_user),
):
    contenido = await _leer_foto(imagen)
    resultado = await _analizar_foto(contenido, imagen.content_type)
    diagnostico = _guardar_resultado(db, usuario.id, resultado, contenido, imagen.content_type)
    salida = a_salida(diagnostico, resultado["advertencias"], resultado["area_afectada"], resultado.get("segmentacion"))
    salida.motivo_segmentacion = resultado.get("motivo_segmentacion")
    salida.referencia_seguimiento = create_access_token({
        "uso": "iniciar_seguimiento",
        "usuario": usuario.id,
        "diagnostico": diagnostico.id,
        "imagen_sha256": sha256(contenido).hexdigest(),
        "tipo_imagen": imagen.content_type,
    }, timedelta(hours=2))
    return salida


def _estado_trabajo(trabajo: TrabajoDiagnostico, usuario_id: int) -> dict:
    if trabajo is None or trabajo.usuario_id != usuario_id:
        raise HTTPException(status_code=404, detail="Solicitud de diagnóstico no encontrada.")
    if trabajo.estado == "procesando" and trabajo.vence_en <= time():
        return {"estado": "interrumpido", "error": "El análisis se interrumpió. Puedes reintentarlo con la misma foto."}
    return {"estado": trabajo.estado, "diagnostico_id": trabajo.diagnostico_id,
            "error": trabajo.error, "motivo_segmentacion": trabajo.motivo_segmentacion}


async def _ejecutar_trabajo(clave: str, contenido: bytes, tipo: str) -> None:
    async def renovar_vigencia() -> None:
        while True:
            await asyncio.sleep(10)
            try:
                with SessionLocal.begin() as db:
                    trabajo = db.get(TrabajoDiagnostico, clave)
                    if trabajo.estado != "procesando" or trabajo.vence_en <= time():
                        return
                    trabajo.vence_en = time() + VIGENCIA_TRABAJO
            except Exception:
                logger.exception("No se pudo renovar la vigencia del trabajo %s", clave)

    vigencia = asyncio.create_task(renovar_vigencia())
    try:
        try:
            resultado = await asyncio.wait_for(_analizar_foto(contenido, tipo), TIEMPO_TRABAJO)
            with SessionLocal() as db:
                trabajo = db.get(TrabajoDiagnostico, clave)
                if trabajo.vence_en > time():
                    _guardar_resultado(db, trabajo.usuario_id, resultado, contenido, tipo, trabajo)
            return
        except HTTPException as exc:
            mensaje = exc.detail
        except TimeoutError:
            mensaje = "El análisis agotó el tiempo disponible. Puedes reintentarlo."
        except Exception:
            logger.exception("Error en el trabajo de diagnóstico %s", clave)
            mensaje = "No se pudo completar el diagnóstico. Puedes reintentarlo."
        with SessionLocal.begin() as db:
            trabajo = db.get(TrabajoDiagnostico, clave)
            trabajo.estado = "interrumpido"
            trabajo.error = mensaje
            trabajo.vence_en = time() + RETENCION_TRABAJO
    finally:
        vigencia.cancel()
        with suppress(asyncio.CancelledError):
            await vigencia
        _trabajo_activo.release()


@router.put("/trabajos/{solicitud}", status_code=202)
async def iniciar_trabajo(
    solicitud: UUID, background_tasks: BackgroundTasks, imagen: UploadFile = File(...),
    db: Session = Depends(get_db), usuario: Usuario = Depends(get_current_user),
):
    clave = str(solicitud)
    anterior = db.get(TrabajoDiagnostico, clave)
    if anterior is not None:
        return _estado_trabajo(anterior, usuario.id)
    if _trabajo_activo.locked():
        raise HTTPException(status_code=503, detail="Hay un análisis en curso. Inténtalo nuevamente en unos momentos.")
    await _trabajo_activo.acquire()
    programado = False
    try:
        contenido = await _leer_foto(imagen)
        momento = time()
        db.query(TrabajoDiagnostico).filter(or_(
            and_(TrabajoDiagnostico.estado != "procesando", TrabajoDiagnostico.vence_en < momento),
            TrabajoDiagnostico.vence_en < momento - RETENCION_TRABAJO,
        )).delete()
        trabajo = TrabajoDiagnostico(id=clave, usuario_id=usuario.id, estado="procesando",
                                      vence_en=time() + VIGENCIA_TRABAJO)
        db.add(trabajo)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            return _estado_trabajo(db.get(TrabajoDiagnostico, clave), usuario.id)
        background_tasks.add_task(_ejecutar_trabajo, clave, contenido, imagen.content_type)
        programado = True
        return _estado_trabajo(trabajo, usuario.id)
    finally:
        if not programado:
            _trabajo_activo.release()


@router.get("/trabajos/{solicitud}")
def consultar_trabajo(solicitud: UUID, db: Session = Depends(get_db), usuario: Usuario = Depends(get_current_user)):
    return _estado_trabajo(db.get(TrabajoDiagnostico, str(solicitud)), usuario.id)


def _recuperar(db: Session, usuario_id: int, diagnostico_id: int):
    diagnostico = db.query(Diagnostico).filter_by(id=diagnostico_id, usuario_id=usuario_id).first()
    if diagnostico is None:
        raise HTTPException(status_code=404, detail="Diagnóstico no encontrado.")
    cultivo = db.query(SeguimientoCultivo).filter_by(
        id_usuario=usuario_id, id_diagnostico_inicial=diagnostico_id,
    ).order_by(SeguimientoCultivo.archivado_en.asc().nulls_first(), SeguimientoCultivo.id_seguimiento).first()
    registro = db.query(RegistroSeguimiento).join(SeguimientoCultivo).filter(
        SeguimientoCultivo.id_usuario == usuario_id,
        RegistroSeguimiento.diagnostico_id == diagnostico_id,
    ).order_by(
        case((RegistroSeguimiento.archivo_imagen == "", 1), else_=0),
        RegistroSeguimiento.id_registro,
    ).first()
    if not cultivo and registro:
        cultivo = db.query(SeguimientoCultivo).filter_by(
            id_seguimiento=registro.id_seguimiento, id_usuario=usuario_id,
        ).first()
    return diagnostico, cultivo, registro


@router.get("/{diagnostico_id}", response_model=DiagnosticoOut)
def recuperar_diagnostico(diagnostico_id: int, db: Session = Depends(get_db), usuario: Usuario = Depends(get_current_user)):
    d, cultivo, registro = _recuperar(db, usuario.id, diagnostico_id)
    salida = a_salida(d)
    salida.seguimiento_id = cultivo.id_seguimiento if cultivo else None
    salida.seguimiento_archivado = bool(cultivo and cultivo.archivado_en)
    salida.tiene_imagen = bool(d.archivo_imagen or (registro and registro.archivo_imagen))
    salida.tiene_mascara = bool(
        settings.SEGMENTACION_DEVOLVER_MASCARA and salida.segmentacion
        and (d.archivo_mascara or (registro and registro.archivo_mascara))
    )
    return salida


@router.get("/{diagnostico_id}/imagen")
@router.get("/{diagnostico_id}/mascara", include_in_schema=False)
@router.get("/{diagnostico_id}/mascara-binaria")
def obtener_archivo(diagnostico_id: int, request: Request, db: Session = Depends(get_db),
                    usuario: Usuario = Depends(get_current_user)):
    d, _, registro = _recuperar(db, usuario.id, diagnostico_id)
    campo = {
        "mascara": "archivo_mascara", "mascara-binaria": "archivo_mascara_binaria",
    }.get(request.url.path.rsplit("/", 1)[-1], "archivo_imagen")
    if campo != "archivo_imagen" and not settings.SEGMENTACION_DEVOLVER_MASCARA:
        raise HTTPException(status_code=404, detail="La imagen de segmentación no está disponible.")
    nombre = getattr(d, campo) or (getattr(registro, campo, None) if registro else None)
    ruta = seguimiento.DIRECTORIO_IMAGENES / str(usuario.id) / nombre if nombre and Path(nombre).name == nombre else None
    if not ruta or not ruta.is_file():
        raise HTTPException(status_code=404, detail="El archivo original no está disponible.")
    return FileResponse(ruta, headers={"Cache-Control": "private, no-store"})
