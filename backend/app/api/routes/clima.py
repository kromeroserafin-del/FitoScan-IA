"""Endpoint de inteligencia climática (Open-Meteo)."""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.database import get_db
from app.models.climate import ConsultaClimatica
from app.models.seguimiento import SeguimientoCultivo
from app.models.user import Usuario
from app.schemas.climate import ClimaConsultaIn, ClimaRespuestaOut, ConsultaClimaticaOut
from app.services.climate_service import obtener_clima

router = APIRouter(prefix="/clima", tags=["Clima"])


@router.get("/actual", response_model=ClimaRespuestaOut)
async def clima_actual(
    lat: float = Query(..., ge=-90, le=90),
    lon: float = Query(..., ge=-180, le=180),
    cultivo: str | None = Query(default=None, max_length=120),
    dias: int = Query(default=3, ge=1, le=7),
    _: Usuario = Depends(get_current_user),
):
    try:
        return await obtener_clima(lat, lon, cultivo, dias)
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"No se pudo consultar el clima: {exc}") from exc


@router.get("/cultivo/{id_seguimiento}", response_model=ClimaRespuestaOut)
async def clima_por_cultivo(
    id_seguimiento: int,
    dias: int = Query(default=3, ge=1, le=7),
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(get_current_user),
):
    seguimiento = db.query(SeguimientoCultivo).filter(
        SeguimientoCultivo.id_seguimiento == id_seguimiento,
        SeguimientoCultivo.id_usuario == usuario.id,
        SeguimientoCultivo.archivado_en.is_(None),
    ).first()
    if not seguimiento:
        raise HTTPException(status_code=404, detail="Cultivo/seguimiento no encontrado")
    lat = getattr(seguimiento, "latitud", None)
    lon = getattr(seguimiento, "longitud", None)
    if lat is None or lon is None:
        raise HTTPException(status_code=400, detail="El cultivo no tiene ubicación registrada. Edita la ficha y agrega latitud/longitud.")
    try:
        return await obtener_clima(float(lat), float(lon), seguimiento.planta, dias)
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"No se pudo consultar el clima: {exc}") from exc


_PERFILES = {
    "tomate": (29.4, 12.8, None, "floración y cuajado", "Iowa State University Extension",
               "https://yardandgarden.extension.iastate.edu/faq/my-tomato-plants-are-flowering-arent-setting-fruit-why"),
    "pimiento": (32.2, 15.6, 21.1, "crecimiento", "University of Minnesota Extension",
                 "https://extension.umn.edu/garden-and-home/yard-and-garden/gardening-in-minnesota/growing-peppers"),
}


def _evaluar(datos: ClimaRespuestaOut) -> dict:
    perfil = _PERFILES.get((datos.cultivo or "").lower())
    dias = [d for d in datos.pronostico if d.temperatura_min_c is not None and d.temperatura_max_c is not None]
    if not perfil or not dias:
        return {
            "titulo": "Información insuficiente",
            "detalle": "La evaluación térmica requiere máximas y mínimas y un perfil documentado (tomate o pimiento).",
        }
    maxima, minima, limite_noche, etapa, institucion, url = perfil
    fuera = sum(d.temperatura_max_c > maxima or d.temperatura_min_c < minima
                or (limite_noche is not None and d.temperatura_min_c > limite_noche) for d in dias)
    helada = any(d.temperatura_min_c <= 0 for d in dias)
    aptitud = "poco favorables" if helada or fuera == len(dias) else "moderadamente favorables" if fuera else "favorables"
    noche = f" hasta {limite_noche} °C" if limite_noche is not None else ""
    detalle = (f"Evaluación térmica para {etapa}. Máximas de hasta {maxima} °C y mínimas desde {minima} °C{noche}. "
               f"Días fuera de los umbrales: {fuera} de {len(dias)}.")
    if helada:
        detalle += " Se prevé al menos una mínima de 0 °C o menos."
    return {"titulo": f"Condiciones {aptitud}", "detalle": detalle, "institucion": institucion, "fuente_url": url}


def consulta_out(fila: ConsultaClimatica) -> ConsultaClimaticaOut:
    return ConsultaClimaticaOut(
        id=fila.id, fecha=fila.creado_en, ubicacion=fila.ubicacion, cultivo_id=fila.cultivo_id,
        **fila.resultado,
    )


@router.post("/consultas", response_model=ConsultaClimaticaOut, status_code=201)
async def guardar_consulta(datos: ClimaConsultaIn, db: Session = Depends(get_db),
                           usuario: Usuario = Depends(get_current_user)):
    origen = None
    cultivo_id = datos.cultivo_id
    if datos.consulta_origen_id is not None:
        origen = db.query(ConsultaClimatica).filter_by(
            id=datos.consulta_origen_id, usuario_id=usuario.id,
        ).first()
        if origen is None:
            raise HTTPException(status_code=404, detail="Consulta climática no encontrada.")
        anterior = consulta_out(origen)
        if (datos.latitud, datos.longitud) != (anterior.resultado.latitud, anterior.resultado.longitud):
            raise HTTPException(status_code=409, detail="Las coordenadas no corresponden a la consulta original.")
        cultivo_id = origen.cultivo_id
    if cultivo_id is not None:
        cultivo = db.query(SeguimientoCultivo).filter_by(
            id_seguimiento=cultivo_id, id_usuario=usuario.id, archivado_en=None,
        ).first()
        if cultivo is None or (datos.latitud, datos.longitud) != (cultivo.latitud, cultivo.longitud):
            if origen is None:
                raise HTTPException(status_code=404 if cultivo is None else 409, detail="No se encontró el cultivo en esta ubicación.")
            cultivo_id = None
    try:
        datos_clima = ClimaRespuestaOut.model_validate(await obtener_clima(
            datos.latitud, datos.longitud, datos.cultivo, datos.dias_pronostico, forzar=origen is not None,
        ))
    except Exception as exc:
        raise HTTPException(status_code=503, detail="No se pudo consultar el clima.") from exc
    datos_clima.latitud, datos_clima.longitud = datos.latitud, datos.longitud
    fila = ConsultaClimatica(
        usuario_id=usuario.id, cultivo_id=cultivo_id, ubicacion=datos.ubicacion.strip(),
        resultado={
            "resultado": datos_clima.model_dump(mode="json"),
            "evaluacion": _evaluar(datos_clima),
            "dias_pronostico": datos.dias_pronostico,
        },
    )
    db.add(fila)
    db.commit()
    return consulta_out(fila)


@router.get("/consultas/{consulta_id}", response_model=ConsultaClimaticaOut)
def recuperar_consulta(consulta_id: int, db: Session = Depends(get_db), usuario: Usuario = Depends(get_current_user)):
    fila = db.query(ConsultaClimatica).filter_by(id=consulta_id, usuario_id=usuario.id).first()
    if fila is None:
        raise HTTPException(status_code=404, detail="Consulta climática no encontrada.")
    return consulta_out(fila)
