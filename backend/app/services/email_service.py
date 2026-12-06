"""Envío de correos por SMTP. Si SMTP_HOST no está configurado, no envía nada."""
import logging
import smtplib
from email.message import EmailMessage

from app.core.config import settings

logger = logging.getLogger("fitoscan.email")


def smtp_configurado() -> bool:
    return bool(settings.SMTP_HOST.strip())


def enviar_correo(destino: str, asunto: str, cuerpo: str) -> bool:
    """Devuelve True si el correo fue entregado al servidor SMTP."""
    if not smtp_configurado():
        return False

    mensaje = EmailMessage()
    mensaje["Subject"] = asunto
    mensaje["From"] = settings.SMTP_FROM or settings.SMTP_USER or settings.SUPPORT_EMAIL
    mensaje["To"] = destino
    mensaje.set_content(cuerpo)

    try:
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as servidor:
            servidor.starttls()
            if settings.SMTP_USER:
                servidor.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
            servidor.send_message(mensaje)
        return True
    except (smtplib.SMTPException, OSError) as err:
        logger.error("No se pudo enviar el correo a %s: %s", destino, err)
        return False
