"""Endpoints del historial unificado del usuario autenticado."""
from datetime import datetime, time

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session, aliased, joinedload

from app.api.deps import get_current_user
from app.db.database import get_db
from app.api.routes.chatbot import titulo_conversacion
from app.models.climate import ConsultaClimatica
from app.models.chat import ConsultaChatbot
from app.models.diagnosis import Diagnostico, calcular_estado
from app.models.seguimiento import (
    RegistroSeguimiento,
    SeguimientoCultivo,
    SeguimientoCultivoLegacy,
    Tratamiento,
)
from app.services.diagnosis_service import PLANTA_NO_RECONOCIDA, a_salida
from app.models.user import Usuario
from app.schemas.activity import ActividadOut
from app.schemas.diagnosis import DiagnosticoOut

router = APIRouter(prefix="/historial", tags=["Historial"])

LIMITE_REGISTROS = 500


def _diagnosticos_del_usuario(db: Session, usuario: Usuario) -> list[Diagnostico]:
    return (
        db.query(Diagnostico)
        .options(joinedload(Diagnostico.planta), joinedload(Diagnostico.recomendaciones))
        .filter(Diagnostico.usuario_id == usuario.id)
        .order_by(Diagnostico.creado_en.desc())
        .limit(LIMITE_REGISTROS)
        .all()
    )


@router.get("/", response_model=list[DiagnosticoOut])
def obtener_historial(db: Session = Depends(get_db), usuario: Usuario = Depends(get_current_user)):
    return [a_salida(d) for d in _diagnosticos_del_usuario(db, usuario)]


@router.get("/actividad", response_model=list[ActividadOut])
def obtener_actividad(
    tipo: str = Query("todo", pattern="^(todo|diagnosticos|flora|clima|seguimientos|tratamientos)$"),
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(get_current_user),
):
    """Actividad del usuario autenticado, más reciente primero. Filtra por `tipo`."""
    actividad: list[ActividadOut] = []
    diagnosticos = (
        _diagnosticos_del_usuario(db, usuario)
        if tipo in ("todo", "diagnosticos", "seguimientos", "tratamientos")
        else []
    )
    diagnosticos_por_id = {d.id: d for d in diagnosticos}
    seguimientos_actuales = (
        db.query(SeguimientoCultivo)
        .filter(SeguimientoCultivo.id_usuario == usuario.id)
        .all()
        if tipo in ("seguimientos", "tratamientos")
        else []
    )
    seguimientos_por_id = {s.id_seguimiento: s for s in seguimientos_actuales}

    if tipo in ("todo", "diagnosticos"):
        con_foto = {
            fila[0]
            for fila in db.query(RegistroSeguimiento.diagnostico_id).join(SeguimientoCultivo).filter(
                SeguimientoCultivo.id_usuario == usuario.id,
                RegistroSeguimiento.diagnostico_id.in_([d.id for d in diagnosticos]),
                RegistroSeguimiento.archivo_imagen != "",
            )
        }
        for d in diagnosticos:
            actividad.append(ActividadOut(
                tipo="diagnostico",
                id=d.id,
                fecha=d.creado_en,
                imagen_url=f'/diagnostico/{d.id}/imagen' if d.archivo_imagen or d.id in con_foto else None,
                planta=d.planta.nombre_comun if d.planta else PLANTA_NO_RECONOCIDA,
                nombre_cientifico=d.nombre_cientifico,
                confianza_planta=d.confianza_planta,
                enfermedad=d.enfermedad,
                confianza_enfermedad=d.confianza_enfermedad if d.confianza_enfermedad is not None else (d.confianza or 0) / 100,
                gravedad=d.gravedad,
                estado=d.estado or calcular_estado(d.enfermedad),
                explicacion=d.explicacion or "",
                recomendaciones=[r.texto for r in d.recomendaciones],
            ))

    if tipo in ("todo", "flora"):
        grupos = (
            db.query(func.min(ConsultaChatbot.id).label("primero"), func.max(ConsultaChatbot.id).label("ultimo"))
            .filter_by(usuario_id=usuario.id)
            .group_by(ConsultaChatbot.conversation_id)
            .order_by(func.max(ConsultaChatbot.id).desc())
            .limit(LIMITE_REGISTROS).subquery()
        )
        primero, ultimo = aliased(ConsultaChatbot), aliased(ConsultaChatbot)
        for inicio, cierre in db.query(primero, ultimo).select_from(grupos).join(
            primero, primero.id == grupos.c.primero,
        ).join(ultimo, ultimo.id == grupos.c.ultimo):
            actividad.append(ActividadOut(
                tipo="consulta", id=inicio.id, fecha=cierre.creado_en, referencia=inicio.conversation_id,
                titulo=titulo_conversacion(inicio.mensaje_usuario), resumen=cierre.mensaje_usuario[:240],
            ))

    if tipo in ("todo", "clima"):
        filas = db.query(ConsultaClimatica).filter_by(usuario_id=usuario.id).order_by(
            ConsultaClimatica.creado_en.desc(), ConsultaClimatica.id.desc(),
        ).limit(LIMITE_REGISTROS)
        for fila in filas:
            datos = fila.resultado["resultado"]
            ubicacion = fila.ubicacion or f'{datos["latitud"]:.5f}, {datos["longitud"]:.5f}'
            actividad.append(ActividadOut(
                tipo="clima", id=fila.id, fecha=fila.creado_en, titulo=ubicacion,
                resumen=" · ".join(filter(None, (datos.get("cultivo"), fila.resultado["evaluacion"]["titulo"]))),
            ))

    if tipo == "seguimientos":
        todos_registros = (
            db.query(RegistroSeguimiento)
            .join(SeguimientoCultivo, RegistroSeguimiento.id_seguimiento == SeguimientoCultivo.id_seguimiento)
            .filter(SeguimientoCultivo.id_usuario == usuario.id)
            .order_by(RegistroSeguimiento.id_registro.asc())
            .all()
        )
        anterior_por_id = {}
        ultimo_por_seguimiento = {}
        for fila in todos_registros:
            anterior_por_id[fila.id_registro] = ultimo_por_seguimiento.get(fila.id_seguimiento)
            ultimo_por_seguimiento[fila.id_seguimiento] = fila
        registros = list(reversed(todos_registros[-LIMITE_REGISTROS:]))
        for registro in registros:
            seguimiento = seguimientos_por_id[registro.id_seguimiento]
            anterior = anterior_por_id[registro.id_registro]
            actividad.append(ActividadOut(
                tipo="seguimiento",
                id=registro.id_registro,
                id_seguimiento=seguimiento.id_seguimiento,
                fecha=registro.fecha,
                planta=seguimiento.planta,
                enfermedad_anterior=anterior.diagnostico_actual if anterior else seguimiento.diagnostico_inicial,
                enfermedad_actual=registro.diagnostico_actual,
                gravedad_anterior=anterior.gravedad_actual if anterior else seguimiento.gravedad_inicial,
                gravedad_actual=registro.gravedad_actual,
                estado_actual=registro.estado_actual,
                confianza_actual=registro.confianza_actual,
                evolucion=registro.evolucion,
                observaciones=registro.observaciones,
                imagen_url=registro.imagen,
            ))

        anteriores = (
            db.query(SeguimientoCultivoLegacy)
            .filter(
                SeguimientoCultivoLegacy.id_usuario == usuario.id,
                ~SeguimientoCultivoLegacy.id_diagnostico.in_(
                    db.query(SeguimientoCultivo.id_diagnostico_inicial).filter_by(id_usuario=usuario.id),
                ),
            )
            .order_by(SeguimientoCultivoLegacy.fecha.desc())
            .limit(LIMITE_REGISTROS)
            .all()
        )
        for registro in anteriores:
            diagnostico = diagnosticos_por_id.get(registro.id_diagnostico)
            actividad.append(ActividadOut(
                tipo="seguimiento",
                id=registro.id_seguimiento,
                fecha=registro.fecha,
                id_diagnostico=registro.id_diagnostico,
                planta=diagnostico.planta.nombre_comun if diagnostico and diagnostico.planta else PLANTA_NO_RECONOCIDA,
                enfermedad_anterior=diagnostico.enfermedad if diagnostico else None,
                enfermedad_actual=registro.enfermedad_actual,
                gravedad_anterior=registro.gravedad_anterior,
                gravedad_actual=registro.gravedad_actual,
                estado_actual=registro.estado_cultivo,
                confianza_actual=registro.confianza_actual,
                evolucion=registro.evolucion,
                observaciones=registro.observaciones,
            ))

    if tipo == "tratamientos":
        tratamientos = (
            db.query(Tratamiento)
            .filter(Tratamiento.id_usuario == usuario.id)
            .order_by(Tratamiento.fecha_aplicacion.desc(), Tratamiento.id_tratamiento.desc())
            .limit(LIMITE_REGISTROS)
            .all()
        )
        for tratamiento in tratamientos:
            diagnostico = diagnosticos_por_id.get(tratamiento.id_diagnostico)
            actividad.append(ActividadOut(
                tipo="tratamiento",
                id=tratamiento.id_tratamiento,
                id_seguimiento=tratamiento.id_seguimiento,
                fecha=datetime.combine(tratamiento.fecha_aplicacion, time.min),
                id_diagnostico=tratamiento.id_diagnostico,
                planta=(
                    seguimientos_por_id[tratamiento.id_seguimiento].planta
                    if tratamiento.id_seguimiento in seguimientos_por_id
                    else diagnostico.planta.nombre_comun if diagnostico and diagnostico.planta else None
                ),
                enfermedad_anterior=(
                    seguimientos_por_id[tratamiento.id_seguimiento].diagnostico_inicial
                    if tratamiento.id_seguimiento in seguimientos_por_id
                    else diagnostico.enfermedad if diagnostico else None
                ),
                producto=tratamiento.producto,
                dosis=tratamiento.dosis,
                costo=tratamiento.costo,
                fecha_aplicacion=tratamiento.fecha_aplicacion,
                observaciones=tratamiento.observaciones,
                resultado=tratamiento.resultado,
                impacto=tratamiento.impacto,
            ))

    actividad.sort(key=lambda a: a.fecha, reverse=True)
    return actividad
