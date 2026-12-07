"""Endpoint del chatbot agrícola inteligente, con memoria de conversación."""
import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import update
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.api.deps import get_current_user
from app.core.config import settings
from app.db.database import get_db
from app.models.chat import ConsultaChatbot
from app.models.diagnosis import Diagnostico
from app.models.seguimiento import SeguimientoCultivo
from app.models.user import Usuario
from app.schemas.chat import ConversacionOut, TurnoChatOut, EstadoChatbotResponse, MensajeChatRequest, MensajeChatResponse
from app.services import intent_service
from app.services.diagnosis_service import a_salida
from app.services.ai_service import (
    MAX_MENSAJES_MEMORIA,
    MENSAJE_FUERA_DE_DOMINIO,
    AIServiceNotConfigured,
    AIServiceUnavailable,
    ai_service,
    detectar_proveedor,
    esta_configurado,
)

logger = logging.getLogger("fitoscan.chatbot")
router = APIRouter(prefix="/chatbot", tags=["Chatbot"])

MENSAJE_NO_CONFIGURADO = (
    "El asistente de IA todavía no está configurado. Abre el archivo backend/.env, pega tu clave en "
    "AI_API_KEY (puedes obtener una gratis en https://aistudio.google.com/apikey) y reinicia el servidor."
)


@router.get("/estado", response_model=EstadoChatbotResponse)
def estado_chatbot():
    """Permite al frontend saber si el servidor está encendido y si la IA está configurada."""
    return EstadoChatbotResponse(
        servidor=True,
        ia_configurada=esta_configurado(),
        proveedor=detectar_proveedor(),
        modelo=settings.AI_MODEL.split(",")[0].strip(),
        clasificador_intenciones=intent_service.disponible(),
        version_clasificador=intent_service.estado()["version"],
    )


def _contexto_diagnostico(db: Session, usuario: Usuario, diagnostico_id: int | None) -> dict | None:
    consulta = db.query(Diagnostico).filter(Diagnostico.usuario_id == usuario.id)
    if diagnostico_id is not None:
        consulta = consulta.filter(Diagnostico.id == diagnostico_id)
    ultimo = consulta.order_by(Diagnostico.creado_en.desc(), Diagnostico.id.desc()).first()
    if not ultimo:
        if diagnostico_id is not None:
            raise HTTPException(status_code=404, detail="No se encontró el diagnóstico solicitado.")
        return None
    return a_salida(ultimo).model_dump(mode="json", exclude={"referencia_seguimiento"})


def turnos_conversacion(db: Session, usuario_id: int, conversation_id: str):
    return db.query(ConsultaChatbot).filter_by(
        usuario_id=usuario_id, conversation_id=conversation_id,
    ).order_by(ConsultaChatbot.id).all()


def titulo_conversacion(texto: str) -> str:
    resumen = " ".join(texto.split())
    return resumen if len(resumen) <= 90 else resumen[:87].rstrip() + "…"


@router.get("/conversaciones/{conversation_id}", response_model=ConversacionOut)
def obtener_conversacion(conversation_id: str, db: Session = Depends(get_db),
                        usuario: Usuario = Depends(get_current_user)):
    turnos = turnos_conversacion(db, usuario.id, conversation_id)
    if not turnos:
        raise HTTPException(status_code=404, detail="Conversación no encontrada.")
    primero, ultimo = turnos[0], turnos[-1]
    return ConversacionOut(
        id=conversation_id, usuario_id=usuario.id, titulo=titulo_conversacion(primero.mensaje_usuario),
        creado_en=primero.creado_en, actualizado_en=ultimo.creado_en,
        diagnostico_id=ultimo.diagnostico_id, cultivo_id=ultimo.cultivo_id, contexto=ultimo.contexto,
        mensajes=[TurnoChatOut(mensaje=t.mensaje_usuario, respuesta=t.respuesta_ia, fecha=t.creado_en) for t in turnos],
    )


@router.post("/mensaje", response_model=MensajeChatResponse)
async def enviar_mensaje(
    datos: MensajeChatRequest,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(get_current_user),
):
    conversation_id = datos.conversation_id or str(datos.nueva_conversacion_id or uuid.uuid4())
    mensaje = (datos.mensaje or "").strip()
    if not mensaje:
        return MensajeChatResponse(respuesta="Escribe tu consulta, por favor.", conversation_id=conversation_id, error=True)

    turnos = turnos_conversacion(db, usuario.id, conversation_id)
    ultimo = turnos[-1] if turnos else None
    if datos.nueva_conversacion_id and not datos.conversation_id and ultimo:
        if turnos[0].mensaje_usuario != mensaje:
            raise HTTPException(status_code=409, detail="Esta conversación ya fue iniciada.")
        return MensajeChatResponse(respuesta=turnos[0].respuesta_ia, conversation_id=conversation_id)
    if datos.conversation_id is not None and ultimo is None:
        raise HTTPException(status_code=404, detail="Conversación no encontrada.")
    diagnostico_id = ultimo.diagnostico_id if ultimo else datos.diagnostico_id
    cultivo_id = ultimo.cultivo_id if ultimo else datos.cultivo_id
    contexto_diagnostico = ultimo.contexto if ultimo else None
    if not ultimo:
        cultivo = None
        if cultivo_id is not None:
            cultivo = db.query(SeguimientoCultivo).filter_by(
                id_seguimiento=cultivo_id, id_usuario=usuario.id, archivado_en=None,
            ).first()
            if cultivo is None:
                raise HTTPException(status_code=404, detail="Cultivo no encontrado.")
            diagnostico_id = diagnostico_id or cultivo.id_diagnostico_inicial
        if diagnostico_id is not None:
            contexto_diagnostico = _contexto_diagnostico(db, usuario, diagnostico_id)
        if cultivo is not None:
            from app.api.routes.seguimiento import _detalle

            ficha = _detalle(db, cultivo)
            contexto_diagnostico["cultivo"] = ficha.model_dump(mode="json", include={
                "nombre_ficha", "variedad", "ubicacion", "estado_actual", "diagnostico_actual",
                "observaciones", "notas_cultivo", "tratamientos", "recomendaciones_actuales",
            })

    # TF-IDF + Regresión Logística -> intención + confianza (None si el modelo no está disponible)
    intencion = await run_in_threadpool(intent_service.clasificar, mensaje)

    try:
        # La memoria de la IA se separa por usuario para que nadie lea conversaciones ajenas.
        respuesta = await ai_service.responder(
            mensaje, f"{usuario.id}:{conversation_id}", contexto_diagnostico if diagnostico_id is not None else None, intencion,
            historial_persistido=[
                m for turno in turnos[-(MAX_MENSAJES_MEMORIA // 2):] for m in (
                    {"role": "user", "content": turno.mensaje_usuario},
                    {"role": "assistant", "content": turno.respuesta_ia},
                )
            ],
        )
    except AIServiceNotConfigured:
        return MensajeChatResponse(respuesta=MENSAJE_NO_CONFIGURADO, conversation_id=conversation_id, error=True)
    except AIServiceUnavailable as err:
        logger.error("Chatbot: la API de IA no respondió (%s)", err)
        return MensajeChatResponse(respuesta=err.mensaje_usuario, conversation_id=conversation_id, error=True)

    if ultimo is not None:
        db.execute(update(ConsultaChatbot).where(
            ConsultaChatbot.id == turnos[0].id,
            ConsultaChatbot.usuario_id == usuario.id,
        ).values(mensaje_usuario=ConsultaChatbot.mensaje_usuario))
        ultimo_id = db.query(ConsultaChatbot.id).filter_by(
            usuario_id=usuario.id, conversation_id=conversation_id,
        ).order_by(ConsultaChatbot.id.desc()).limit(1).scalar()
        if ultimo_id != ultimo.id:
            raise HTTPException(status_code=409, detail="La conversación recibió otro mensaje. Vuelve a abrirla para continuar.")

    db.add(
        ConsultaChatbot(
            usuario_id=usuario.id,
            conversation_id=conversation_id,
            diagnostico_id=diagnostico_id,
            cultivo_id=cultivo_id,
            contexto=contexto_diagnostico if diagnostico_id is not None else {"tipo": "agricola"},
            mensaje_usuario=mensaje,
            respuesta_ia=respuesta,
            intencion=intencion["intencion"] if intencion else None,
            confianza_intencion=intencion["confianza"] if intencion else None,
        )
    )
    db.commit()

    origen = "local" if respuesta == MENSAJE_FUERA_DE_DOMINIO and intencion and \
        intencion["intencion"] == "FUERA_DE_DOMINIO" and intencion["confianza"] >= settings.UMBRAL_FUERA_DOMINIO \
        else "gemini"
    return MensajeChatResponse(
        respuesta=respuesta, conversation_id=conversation_id, origen=origen,
        intencion=intencion["intencion"] if intencion else None,
        confianza_intencion=intencion["confianza"] if intencion else None,
    )
