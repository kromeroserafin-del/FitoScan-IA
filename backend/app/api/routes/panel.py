"""Estadísticas del panel principal del usuario autenticado."""
from fastapi import APIRouter, Depends
from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.database import get_db
from app.models.chat import ConsultaChatbot
from app.models.diagnosis import Diagnostico
from app.models.seguimiento import RegistroSeguimiento, SeguimientoCultivo, SeguimientoCultivoLegacy
from app.models.user import Usuario
from app.schemas.activity import EstadisticasOut

router = APIRouter(prefix="/panel", tags=["Panel"])


@router.get("/estadisticas", response_model=EstadisticasOut)
def estadisticas(db: Session = Depends(get_db), usuario: Usuario = Depends(get_current_user)):
    propios = Diagnostico.usuario_id == usuario.id
    estado_legacy = or_(Diagnostico.estado.is_(None), Diagnostico.estado == "")
    enfermedad = func.lower(Diagnostico.enfermedad)
    es_sana_legacy = or_(enfermedad.like("%saludable%"), enfermedad.like("%sana%"))
    es_indeterminada_legacy = enfermedad.like("%no determinada%")
    es_sana = or_(Diagnostico.estado == "Planta sana", and_(estado_legacy, es_sana_legacy))
    es_afectada = or_(
        Diagnostico.estado == "Enfermedad detectada",
        and_(estado_legacy, ~es_sana_legacy, ~es_indeterminada_legacy),
    )

    total = db.query(func.count(Diagnostico.id)).filter(propios).scalar() or 0
    saludables = db.query(func.count(Diagnostico.id)).filter(propios, es_sana).scalar() or 0
    afectados = db.query(func.count(Diagnostico.id)).filter(propios, es_afectada).scalar() or 0
    plantas = db.query(func.count(func.distinct(Diagnostico.planta_id))).filter(propios).scalar() or 0
    consultas = (
        db.query(func.count(ConsultaChatbot.id)).filter(ConsultaChatbot.usuario_id == usuario.id).scalar() or 0
    )
    seguimientos_actuales = (
        db.query(func.count(SeguimientoCultivo.id_seguimiento))
        .filter(SeguimientoCultivo.id_usuario == usuario.id, SeguimientoCultivo.archivado_en.is_(None))
        .scalar()
        or 0
    )
    diagnosticos_con_expediente = db.query(SeguimientoCultivo.id_diagnostico_inicial).filter(
        SeguimientoCultivo.id_usuario == usuario.id,
    )
    anteriores_sin_expediente = (
        SeguimientoCultivoLegacy.id_usuario == usuario.id,
        ~SeguimientoCultivoLegacy.id_diagnostico.in_(diagnosticos_con_expediente),
    )
    seguimientos_anteriores = (
        db.query(func.count(func.distinct(SeguimientoCultivoLegacy.id_diagnostico)))
        .filter(*anteriores_sin_expediente)
        .scalar()
        or 0
    )
    seguimientos = seguimientos_actuales + seguimientos_anteriores

    plantas_en_mejora = 0
    plantas_en_observacion = 0
    actuales = (
        db.query(SeguimientoCultivo)
        .filter(SeguimientoCultivo.id_usuario == usuario.id, SeguimientoCultivo.archivado_en.is_(None))
        .all()
    )
    ultimos_registros = {}
    if actuales:
        registros = (
            db.query(RegistroSeguimiento)
            .filter(RegistroSeguimiento.id_seguimiento.in_([s.id_seguimiento for s in actuales]))
            .order_by(RegistroSeguimiento.fecha.desc(), RegistroSeguimiento.id_registro.desc())
            .all()
        )
        for registro in registros:
            ultimos_registros.setdefault(registro.id_seguimiento, registro)
    for seguimiento in actuales:
        registro = ultimos_registros.get(seguimiento.id_seguimiento)
        if registro and registro.evolucion == "Mejorando":
            plantas_en_mejora += 1
        elif registro and (
            registro.evolucion in ("Sin cambios", "Sin cambios significativos", "No concluyente")
            or registro.estado_actual == "Resultado no concluyente"
        ):
            plantas_en_observacion += 1

    anteriores = (
        db.query(SeguimientoCultivoLegacy)
        .filter(*anteriores_sin_expediente)
        .order_by(SeguimientoCultivoLegacy.fecha.desc())
        .all()
    )
    ultimos_anteriores = {}
    for seguimiento in anteriores:
        if seguimiento.id_diagnostico not in ultimos_anteriores:
            ultimos_anteriores[seguimiento.id_diagnostico] = seguimiento
    plantas_en_mejora += sum(1 for item in ultimos_anteriores.values() if item.evolucion == "Mejorando")
    plantas_en_observacion += sum(
        1 for item in ultimos_anteriores.values()
        if item.evolucion == "Sin cambios" or item.estado_cultivo == "Resultado no concluyente"
    )

    return EstadisticasOut(
        diagnosticos_realizados=total,
        plantas_registradas=plantas,
        diagnosticos_saludables=saludables,
        alertas_enfermedad=afectados,
        consultas_flora=consultas,
        seguimientos_realizados=seguimientos,
        cultivos_registrados=seguimientos_actuales,
        cultivos_en_mejora=plantas_en_mejora,
        plantas_en_observacion=plantas_en_observacion,
    )
