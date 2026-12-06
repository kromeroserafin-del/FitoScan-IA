"""API JWT para iniciar y ampliar seguimientos de cultivo independientes."""
from datetime import datetime, timezone
import json
import logging
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.routes.clima import consulta_out
from app.models.climate import ConsultaClimatica
from app.api.deps import get_current_user
from app.core.security import decode_access_token
from app.db.database import get_db
from app.models.seguimiento import RegistroSeguimiento, SeguimientoCultivo, Tratamiento
from app.models.diagnosis import Diagnostico
from app.models.user import Usuario
from app.schemas.seguimiento import (
    RegistroSeguimientoOut,
    SeguimientoOut,
    SeguimientoUpdate,
    TratamientoCreate,
    TratamientoOut,
)
from app.services.diagnosis_service import (
    DiagnosticoNoDisponible,
    a_salida,
    diagnosticar,
    guardar_diagnostico,
)
from app.services.followup_service import NO_CONCLUYENTE, calcular_evolucion, evolucion_inicial, variacion_area

logger = logging.getLogger("fitoscan.seguimiento")
router = APIRouter(prefix="/seguimiento", tags=["Seguimiento de cultivo"])
FORMATOS_PERMITIDOS = {"image/jpeg", "image/png", "image/jpg"}
TAMANO_MAXIMO_BYTES = 10 * 1024 * 1024
DIRECTORIO_IMAGENES = Path(__file__).resolve().parents[3] / "uploads" / "seguimientos"


async def _leer_imagen_subida(imagen: UploadFile) -> bytes:
    if imagen.content_type not in FORMATOS_PERMITIDOS:
        raise HTTPException(status_code=400, detail="Formato de imagen no soportado")
    contenido = await imagen.read(TAMANO_MAXIMO_BYTES + 1)
    if len(contenido) > TAMANO_MAXIMO_BYTES:
        raise HTTPException(status_code=413, detail="La imagen supera los 10 MB")
    return contenido


async def _analizar_imagen(imagen: UploadFile) -> tuple[bytes, dict]:
    contenido = await _leer_imagen_subida(imagen)
    try:
        resultado = await diagnosticar(
            contenido,
            "image/png" if imagen.content_type == "image/png" else "image/jpeg",
        )
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err
    except DiagnosticoNoDisponible as err:
        logger.error("Análisis de seguimiento no disponible: %s", err.detalle_tecnico)
        raise HTTPException(status_code=503, detail=str(err)) from err
    return contenido, resultado


def _guardar_archivo(usuario_id: int, contenido: bytes, content_type: str) -> tuple[str, Path]:
    extension = ".png" if content_type == "image/png" else ".jpg"
    nombre = f"{uuid4().hex}{extension}"
    directorio = DIRECTORIO_IMAGENES / str(usuario_id)
    directorio.mkdir(parents=True, exist_ok=True)
    ruta = directorio / nombre
    ruta.write_bytes(contenido)
    return nombre, ruta


def _guardar_mascara(usuario_id: int, resultado: dict, clave: str = "overlay_png") -> tuple[str | None, Path | None]:
    """Guarda la imagen con la zona afectada resaltada, si hubo segmentación."""
    seg = resultado.get("segmentacion")
    if not seg or not seg.get(clave):
        return None, None
    nombre = f"{uuid4().hex}_seg.png"
    directorio = DIRECTORIO_IMAGENES / str(usuario_id)
    directorio.mkdir(parents=True, exist_ok=True)
    ruta = directorio / nombre
    ruta.write_bytes(seg[clave])
    return nombre, ruta


def _datos_area(resultado: dict) -> tuple[float | None, str | None]:
    seg = resultado.get("segmentacion")
    return (seg["area_afectada"], seg["metodo"]) if seg else (None, None)


def _recomendaciones_json(recomendaciones: list[str]) -> str:
    return json.dumps(recomendaciones, ensure_ascii=False)


def _lista_recomendaciones(contenido: str) -> list[str]:
    recomendaciones = json.loads(contenido)
    if not isinstance(recomendaciones, list) or not all(isinstance(item, str) for item in recomendaciones):
        raise ValueError("Las recomendaciones guardadas no tienen un formato válido")
    return recomendaciones


def _registro_out(registro: RegistroSeguimiento, cambio: float | None) -> RegistroSeguimientoOut:
    return RegistroSeguimientoOut(
        id_registro=registro.id_registro,
        fecha=registro.fecha,
        imagen=f"/api/seguimiento/{registro.id_seguimiento}/imagen/{registro.id_registro}",
        estado_actual=registro.estado_actual,
        diagnostico_actual=registro.diagnostico_actual,
        gravedad_actual=registro.gravedad_actual,
        confianza_actual=registro.confianza_actual,
        observaciones=registro.observaciones,
        explicacion=registro.explicacion,
        recomendaciones=_lista_recomendaciones(registro.recomendaciones),
        area_afectada=registro.area_afectada,
        metodo_area=registro.metodo_area,
        mascara=(f"/api/seguimiento/{registro.id_seguimiento}/mascara/{registro.id_registro}"
                 if registro.archivo_mascara else None),
        variacion_area=cambio,
        evolucion=registro.evolucion,
    )


def _comparables(anterior: Diagnostico | None, actual: Diagnostico | None) -> bool:
    return bool(anterior and actual and anterior.archivo_mascara_binaria and actual.archivo_mascara_binaria
                and anterior.version_segmentacion and anterior.version_segmentacion == actual.version_segmentacion
                and anterior.planta_id is not None and anterior.planta_id == actual.planta_id)


def _detalle(db: Session, seguimiento: SeguimientoCultivo) -> SeguimientoOut:
    registros = (
        db.query(RegistroSeguimiento)
        .filter(RegistroSeguimiento.id_seguimiento == seguimiento.id_seguimiento)
        .order_by(RegistroSeguimiento.fecha.asc(), RegistroSeguimiento.id_registro.asc())
        .all()
    )
    tratamientos = (
        db.query(Tratamiento)
        .filter(
            Tratamiento.id_usuario == seguimiento.id_usuario,
            Tratamiento.id_seguimiento == seguimiento.id_seguimiento,
        )
        .order_by(Tratamiento.fecha_aplicacion.asc(), Tratamiento.id_tratamiento.asc())
        .all()
    )
    actual = registros[-1]
    resultados = {d.id: d for d in db.query(Diagnostico).filter(
        Diagnostico.id.in_([r.diagnostico_id for r in registros]),
        Diagnostico.usuario_id == seguimiento.id_usuario,
    )}
    cambios = [None]
    for anterior, siguiente in zip(registros, registros[1:]):
        cambio = variacion_area(anterior.area_afectada, siguiente.area_afectada,
                               anterior.metodo_area, siguiente.metodo_area) if (
            siguiente.foto_equivalente is True
            and _comparables(resultados.get(anterior.diagnostico_id), resultados.get(siguiente.diagnostico_id))
        ) else None
        cambios.append(cambio)
    cambio_total = None
    evolucion_total = evolucion_inicial(actual.gravedad_actual)
    if len(registros) > 1:
        evolucion_total = NO_CONCLUYENTE
        if registros[0].diagnostico_id == seguimiento.id_diagnostico_inicial and all(
            cambio is not None for cambio in cambios[1:]
        ):
            cambio_total = variacion_area(seguimiento.area_inicial, actual.area_afectada,
                                         seguimiento.metodo_area_inicial, actual.metodo_area)
            evolucion_total = calcular_evolucion(
                seguimiento.gravedad_inicial, actual.gravedad_actual, seguimiento.area_inicial, actual.area_afectada,
                seguimiento.metodo_area_inicial, actual.metodo_area)
    salidas = [_registro_out(registro, cambio) for registro, cambio in zip(registros, cambios)]
    for salida in salidas[1:]:
        if salida.variacion_area is None:
            salida.evolucion = NO_CONCLUYENTE
    diagnostico_inicial = db.get(Diagnostico, seguimiento.id_diagnostico_inicial)
    consulta = db.query(ConsultaClimatica).filter_by(
        usuario_id=seguimiento.id_usuario, cultivo_id=seguimiento.id_seguimiento,
    ).order_by(ConsultaClimatica.id.desc()).first()
    return SeguimientoOut(
        consulta_climatica=consulta_out(consulta) if consulta else None,
        id_seguimiento=seguimiento.id_seguimiento,
        planta=seguimiento.planta,
        fecha_inicio=seguimiento.fecha_inicio,
        imagen_inicial=f"/api/seguimiento/{seguimiento.id_seguimiento}/imagen/inicial",
        area_inicial=seguimiento.area_inicial,
        metodo_area_inicial=seguimiento.metodo_area_inicial,
        mascara_inicial=(f"/api/seguimiento/{seguimiento.id_seguimiento}/mascara/inicial"
                         if seguimiento.archivo_mascara_inicial else None),
        area_actual=actual.area_afectada,
        metodo_area_actual=actual.metodo_area,
        variacion_area_total=cambio_total,
        evolucion_total=evolucion_total,
        estado_inicial=seguimiento.estado_inicial,
        diagnostico_inicial=seguimiento.diagnostico_inicial,
        gravedad_inicial=seguimiento.gravedad_inicial,
        confianza_inicial=seguimiento.confianza_inicial,
        explicacion_inicial=seguimiento.explicacion_inicial,
        recomendaciones_iniciales=_lista_recomendaciones(seguimiento.recomendaciones_iniciales),
        observaciones=seguimiento.observaciones,
        estado_actual=actual.estado_actual,
        diagnostico_actual=actual.diagnostico_actual,
        gravedad_actual=actual.gravedad_actual,
        confianza_actual=actual.confianza_actual,
        evolucion=salidas[-1].evolucion,
        explicacion_actual=actual.explicacion,
        recomendaciones_actuales=_lista_recomendaciones(actual.recomendaciones),
        registros=salidas,
        tratamientos=[
            TratamientoOut(
                id_tratamiento=tratamiento.id_tratamiento,
                fecha=tratamiento.fecha_aplicacion,
                tratamiento=tratamiento.tratamiento,
                producto=tratamiento.producto,
                dosis=tratamiento.dosis,
                costo=tratamiento.costo,
                observaciones=tratamiento.observaciones,
                resultado=tratamiento.resultado,
                impacto=tratamiento.impacto,
            )
            for tratamiento in tratamientos
        ],
        nombre_ficha=getattr(seguimiento, "nombre_ficha", None),
        variedad=getattr(seguimiento, "variedad", None),
        ubicacion=getattr(seguimiento, "ubicacion", None),
        latitud=getattr(seguimiento, "latitud", None),
        longitud=getattr(seguimiento, "longitud", None),
        id_diagnostico_inicial=seguimiento.id_diagnostico_inicial,
        nombre_cientifico=diagnostico_inicial.nombre_cientifico if diagnostico_inicial else None,
        proxima_revision=seguimiento.proxima_revision,
        fecha_siembra=getattr(seguimiento, "fecha_siembra", None),
        notas_cultivo=getattr(seguimiento, "notas_cultivo", None),
        estado_ficha=getattr(seguimiento, "estado_ficha", None) or "activo",
    )


def _seguimiento_propietario(db: Session, id_seguimiento: int, usuario_id: int, incluir_archivados: bool = False) -> SeguimientoCultivo:
    seguimiento = (
        db.query(SeguimientoCultivo)
        .filter(
            SeguimientoCultivo.id_seguimiento == id_seguimiento,
            SeguimientoCultivo.id_usuario == usuario_id,
        )
        .first()
    )
    if not seguimiento or (seguimiento.archivado_en and not incluir_archivados):
        raise HTTPException(status_code=404, detail="No se encontró el seguimiento")
    return seguimiento


@router.post("/iniciar", response_model=SeguimientoOut, status_code=status.HTTP_201_CREATED)
async def iniciar_seguimiento(
    imagen: UploadFile | None = File(default=None),
    observaciones: str = Form(""),
    diagnostico_id: int | None = Form(default=None, gt=0),
    referencia_diagnostico: str | None = Form(default=None, max_length=2048),
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(get_current_user),
):
    """Inicia un seguimiento con una imagen nueva o con el diagnóstico de esa misma imagen."""
    if referencia_diagnostico is not None:
        if imagen is None:
            raise HTTPException(status_code=400, detail="Selecciona la imagen del diagnóstico.")
        contenido = await _leer_imagen_subida(imagen)
        referencia = decode_access_token(referencia_diagnostico) or {}
        if (referencia.get("uso") != "iniciar_seguimiento"
            or referencia.get("usuario") != usuario.id
            or referencia.get("imagen_sha256") != sha256(contenido).hexdigest()
            or referencia.get("tipo_imagen") != imagen.content_type):
            raise HTTPException(status_code=400, detail="La referencia venció o no corresponde a esta imagen.")
        diagnostico_id = referencia["diagnostico"]

    if diagnostico_id is None:
        if imagen is None:
            raise HTTPException(status_code=400, detail="Selecciona una imagen.")
        contenido, resultado = await _analizar_imagen(imagen)
        diagnostico_inicial = guardar_diagnostico(db, usuario.id, resultado)
    else:
        # La escritura adquiere el bloqueo también en SQLite antes de buscar un cultivo existente.
        db.execute(update(Diagnostico).where(
            Diagnostico.id == diagnostico_id, Diagnostico.usuario_id == usuario.id,
        ).values(id=Diagnostico.id))
        diagnostico_inicial = db.query(Diagnostico).filter_by(id=diagnostico_id, usuario_id=usuario.id).first()
        if diagnostico_inicial is None:
            raise HTTPException(status_code=404, detail="No se encontró el diagnóstico.")
        existente = db.query(SeguimientoCultivo).filter_by(
            id_usuario=usuario.id, id_diagnostico_inicial=diagnostico_id,
        ).order_by(SeguimientoCultivo.archivado_en.asc().nulls_first(), SeguimientoCultivo.id_seguimiento).first()
        if existente:
            if existente.archivado_en:
                raise HTTPException(status_code=409, detail="Este diagnóstico ya tiene un cultivo archivado.")
            return _detalle(db, existente)
        resultado = a_salida(diagnostico_inicial).model_dump()
        if not diagnostico_inicial.archivo_imagen and referencia_diagnostico is None:
            raise HTTPException(status_code=409, detail="La fotografía original no está disponible.")

    archivo = archivo_mascara = archivo_binario = None
    try:
        nombre_imagen = diagnostico_inicial.archivo_imagen
        nombre_mascara = diagnostico_inicial.archivo_mascara
        if not nombre_imagen:
            nombre_imagen, archivo = _guardar_archivo(usuario.id, contenido, imagen.content_type)
            nombre_mascara, archivo_mascara = _guardar_mascara(usuario.id, resultado)
            diagnostico_inicial.archivo_imagen = nombre_imagen
            diagnostico_inicial.archivo_mascara = nombre_mascara
            diagnostico_inicial.archivo_mascara_binaria, archivo_binario = _guardar_mascara(usuario.id, resultado, "mascara_png")
        area, metodo_area = _datos_area(resultado)
        seguimiento = SeguimientoCultivo(
            id_usuario=usuario.id,
            planta=resultado["planta"],
            id_diagnostico_inicial=diagnostico_inicial.id,
            imagen_inicial="",
            archivo_imagen_inicial=nombre_imagen,
            estado_inicial=resultado["estado"],
            diagnostico_inicial=resultado["enfermedad"],
            gravedad_inicial=resultado["gravedad"],
            confianza_inicial=resultado["confianza_enfermedad"],
            explicacion_inicial=resultado["explicacion"],
            recomendaciones_iniciales=_recomendaciones_json(resultado["recomendaciones"]),
            observaciones=observaciones.strip() or None,
            area_inicial=area,
            metodo_area_inicial=metodo_area,
            archivo_mascara_inicial=nombre_mascara,
        )
        db.add(seguimiento)
        db.flush()
        seguimiento.imagen_inicial = f"/api/seguimiento/{seguimiento.id_seguimiento}/imagen/inicial"
        registro = RegistroSeguimiento(
            id_seguimiento=seguimiento.id_seguimiento,
            diagnostico_id=diagnostico_inicial.id,
            imagen=seguimiento.imagen_inicial,
            archivo_imagen=nombre_imagen,
            estado_actual=resultado["estado"],
            diagnostico_actual=resultado["enfermedad"],
            gravedad_actual=resultado["gravedad"],
            confianza_actual=resultado["confianza_enfermedad"],
            evolucion=evolucion_inicial(resultado["gravedad"]),
            observaciones=observaciones.strip() or None,
            explicacion=resultado["explicacion"],
            recomendaciones=_recomendaciones_json(resultado["recomendaciones"]),
            area_afectada=area,
            metodo_area=metodo_area,
            archivo_mascara=nombre_mascara,
        )
        db.add(registro)
        db.commit()
    except (OSError, SQLAlchemyError, ValueError):
        db.rollback()
        for ruta in (archivo, archivo_mascara, archivo_binario):
            if ruta:
                ruta.unlink(missing_ok=True)
        logger.exception("No se pudo iniciar el seguimiento del usuario %s", usuario.id)
        raise
    db.refresh(seguimiento)
    return _detalle(db, seguimiento)


@router.post("/{id_seguimiento}/registro", response_model=SeguimientoOut, status_code=status.HTTP_201_CREATED)
async def agregar_registro(
    id_seguimiento: int,
    imagen: UploadFile = File(...),
    observaciones: str = Form(""),
    foto_equivalente: bool = Form(False),
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(get_current_user),
):
    seguimiento = _seguimiento_propietario(db, id_seguimiento, usuario.id)
    registros_previos = (
        db.query(RegistroSeguimiento)
        .filter(RegistroSeguimiento.id_seguimiento == id_seguimiento)
        .order_by(RegistroSeguimiento.fecha.desc(), RegistroSeguimiento.id_registro.desc())
        .first()
    )
    if not registros_previos:
        raise HTTPException(status_code=409, detail="El seguimiento no contiene un diagnóstico inicial")

    contenido, resultado = await _analizar_imagen(imagen)
    diagnostico_actual = guardar_diagnostico(db, usuario.id, resultado)
    archivo = archivo_mascara = archivo_binario = None
    try:
        nombre_imagen, archivo = _guardar_archivo(usuario.id, contenido, imagen.content_type or "")
        nombre_mascara, archivo_mascara = _guardar_mascara(usuario.id, resultado)
        diagnostico_actual.archivo_imagen = nombre_imagen
        diagnostico_actual.archivo_mascara = nombre_mascara
        diagnostico_actual.archivo_mascara_binaria, archivo_binario = _guardar_mascara(usuario.id, resultado, "mascara_png")
        area, metodo_area = _datos_area(resultado)
        anterior = db.get(Diagnostico, registros_previos.diagnostico_id)
        comparable = foto_equivalente and _comparables(anterior, diagnostico_actual) and (
            variacion_area(registros_previos.area_afectada, area, registros_previos.metodo_area, metodo_area) is not None
        )
        evolucion = calcular_evolucion(
            registros_previos.gravedad_actual, resultado["gravedad"],
            registros_previos.area_afectada, area, registros_previos.metodo_area, metodo_area,
        ) if comparable else NO_CONCLUYENTE
        registro = RegistroSeguimiento(
            id_seguimiento=seguimiento.id_seguimiento,
            diagnostico_id=diagnostico_actual.id,
            foto_equivalente=comparable,
            imagen="",
            archivo_imagen=nombre_imagen,
            estado_actual=resultado["estado"],
            diagnostico_actual=resultado["enfermedad"],
            gravedad_actual=resultado["gravedad"],
            confianza_actual=resultado["confianza_enfermedad"],
            evolucion=evolucion,
            observaciones=observaciones.strip() or None,
            explicacion=resultado["explicacion"],
            recomendaciones=_recomendaciones_json(resultado["recomendaciones"]),
            area_afectada=area,
            metodo_area=metodo_area,
            archivo_mascara=nombre_mascara,
        )
        db.add(registro)
        db.flush()
        registro.imagen = f"/api/seguimiento/{seguimiento.id_seguimiento}/imagen/{registro.id_registro}"

        tratamientos_pendientes = (
            db.query(Tratamiento)
            .filter(
                Tratamiento.id_usuario == usuario.id,
                Tratamiento.id_seguimiento == id_seguimiento,
                Tratamiento.id_registro.is_(None),
            )
            .order_by(Tratamiento.fecha_aplicacion.desc(), Tratamiento.id_tratamiento.desc())
            .all()
        )
        for tratamiento_pendiente in tratamientos_pendientes:
            tratamiento_pendiente.id_registro = registro.id_registro
            tratamiento_pendiente.id_diagnostico = diagnostico_actual.id
            tratamiento_pendiente.resultado = f"{resultado['enfermedad']} ({resultado['gravedad']})"
            tratamiento_pendiente.impacto = evolucion
        db.commit()
    except (OSError, SQLAlchemyError, ValueError):
        db.rollback()
        for ruta in (archivo, archivo_mascara, archivo_binario):
            if ruta:
                ruta.unlink(missing_ok=True)
        logger.exception("No se pudo agregar un registro al seguimiento %s", id_seguimiento)
        raise
    db.refresh(seguimiento)
    return _detalle(db, seguimiento)


@router.post("/{id_seguimiento}/tratamiento", response_model=TratamientoOut, status_code=status.HTTP_201_CREATED)
def agregar_tratamiento(
    id_seguimiento: int,
    datos: TratamientoCreate,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(get_current_user),
):
    _seguimiento_propietario(db, id_seguimiento, usuario.id)
    ultimo_registro = (
        db.query(RegistroSeguimiento)
        .filter(RegistroSeguimiento.id_seguimiento == id_seguimiento)
        .order_by(RegistroSeguimiento.fecha.desc(), RegistroSeguimiento.id_registro.desc())
        .first()
    )
    if not ultimo_registro:
        raise HTTPException(status_code=409, detail="El seguimiento no contiene un diagnóstico inicial")

    tratamiento = Tratamiento(
        id_usuario=usuario.id,
        id_diagnostico=ultimo_registro.diagnostico_id,
        id_seguimiento=id_seguimiento,
        id_registro=None,
        tratamiento=datos.tratamiento,
        producto=datos.producto,
        dosis=datos.dosis,
        costo=datos.costo,
        fecha_aplicacion=datos.fecha,
        observaciones=datos.observaciones,
    )
    db.add(tratamiento)
    db.commit()
    db.refresh(tratamiento)
    return TratamientoOut(
        id_tratamiento=tratamiento.id_tratamiento,
        fecha=tratamiento.fecha_aplicacion,
        tratamiento=tratamiento.tratamiento,
        producto=tratamiento.producto,
        dosis=tratamiento.dosis,
        costo=tratamiento.costo,
        observaciones=tratamiento.observaciones,
        resultado=tratamiento.resultado,
        impacto=tratamiento.impacto,
    )


@router.get("/", response_model=list[SeguimientoOut])
@router.get("", response_model=list[SeguimientoOut], include_in_schema=False)
def listar_seguimientos(
    archivados: bool = False,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(get_current_user),
):
    seguimientos = (
        db.query(SeguimientoCultivo)
        .filter(
            SeguimientoCultivo.id_usuario == usuario.id,
            SeguimientoCultivo.archivado_en.is_not(None) if archivados else SeguimientoCultivo.archivado_en.is_(None),
        )
        .order_by(SeguimientoCultivo.fecha_inicio.desc())
        .limit(500)
        .all()
    )
    return [_detalle(db, seguimiento) for seguimiento in seguimientos]


@router.get("/{id_seguimiento}/imagen/{registro}")
def obtener_imagen(
    id_seguimiento: int,
    registro: str,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(get_current_user),
):
    seguimiento = _seguimiento_propietario(db, id_seguimiento, usuario.id)
    if registro == "inicial":
        nombre_archivo = seguimiento.archivo_imagen_inicial
    else:
        try:
            id_registro = int(registro)
        except ValueError as err:
            raise HTTPException(status_code=404, detail="No se encontró el registro de imagen") from err
        fila = (
            db.query(RegistroSeguimiento)
            .filter(
                RegistroSeguimiento.id_registro == id_registro,
                RegistroSeguimiento.id_seguimiento == seguimiento.id_seguimiento,
            )
            .first()
        )
        if not fila:
            raise HTTPException(status_code=404, detail="No se encontró el registro de imagen")
        nombre_archivo = fila.archivo_imagen
    ruta_imagen = DIRECTORIO_IMAGENES / str(usuario.id) / nombre_archivo
    if not nombre_archivo or not ruta_imagen.is_file():
        raise HTTPException(status_code=404, detail="La imagen ya no está disponible")
    return FileResponse(ruta_imagen, headers={"Cache-Control": "private, no-store"})


@router.get("/{id_seguimiento}/mascara/{registro}")
def obtener_mascara(
    id_seguimiento: int,
    registro: str,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(get_current_user),
):
    """Imagen con la zona afectada resaltada (segmentación) de la observación indicada."""
    seguimiento = _seguimiento_propietario(db, id_seguimiento, usuario.id)
    if registro == "inicial":
        nombre_archivo = seguimiento.archivo_mascara_inicial
    else:
        try:
            id_registro = int(registro)
        except ValueError as err:
            raise HTTPException(status_code=404, detail="No se encontró el registro") from err
        fila = (
            db.query(RegistroSeguimiento)
            .filter(
                RegistroSeguimiento.id_registro == id_registro,
                RegistroSeguimiento.id_seguimiento == seguimiento.id_seguimiento,
            )
            .first()
        )
        nombre_archivo = fila.archivo_mascara if fila else None
    if not nombre_archivo:
        raise HTTPException(status_code=404, detail="Esta observación no tiene segmentación")
    ruta = DIRECTORIO_IMAGENES / str(usuario.id) / nombre_archivo
    if not ruta.is_file():
        raise HTTPException(status_code=404, detail="La segmentación ya no está disponible")
    return FileResponse(ruta, media_type="image/png")


@router.get("/{id_seguimiento}", response_model=SeguimientoOut)
def obtener_seguimiento(
    id_seguimiento: int,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(get_current_user),
):
    return _detalle(db, _seguimiento_propietario(db, id_seguimiento, usuario.id))


@router.patch("/{id_seguimiento}", response_model=SeguimientoOut)
def actualizar_seguimiento(
    id_seguimiento: int,
    datos: SeguimientoUpdate,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(get_current_user),
):
    seguimiento = _seguimiento_propietario(db, id_seguimiento, usuario.id)
    cambios = datos.model_dump(exclude_unset=True)
    latitud = cambios.get("latitud", seguimiento.latitud)
    longitud = cambios.get("longitud", seguimiento.longitud)
    if (latitud is None) != (longitud is None):
        raise HTTPException(status_code=422, detail="Indica ambas coordenadas o deja ambas vacías.")
    for campo, valor in cambios.items():
        if hasattr(seguimiento, campo):
            setattr(seguimiento, campo, valor)
    db.commit()
    db.refresh(seguimiento)
    return _detalle(db, seguimiento)


@router.delete("/{id_seguimiento}")
def eliminar_seguimiento(
    id_seguimiento: int,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(get_current_user),
):
    seguimiento = _seguimiento_propietario(db, id_seguimiento, usuario.id, incluir_archivados=True)
    if seguimiento.archivado_en is None:
        seguimiento.archivado_en = datetime.now(timezone.utc).replace(tzinfo=None)
        db.commit()
    return {"ok": True}


@router.post("/{id_seguimiento}/restaurar", response_model=SeguimientoOut)
def restaurar_seguimiento(
    id_seguimiento: int,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(get_current_user),
):
    seguimiento = _seguimiento_propietario(db, id_seguimiento, usuario.id, incluir_archivados=True)
    seguimiento.archivado_en = None
    db.commit()
    return _detalle(db, seguimiento)
