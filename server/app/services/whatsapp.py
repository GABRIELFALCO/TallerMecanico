import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from fastapi import HTTPException

from app.config import get_settings


def ensure_whatsapp_configured() -> None:
    settings = get_settings()
    if not settings.whatsapp_access_token or not settings.whatsapp_phone_number_id:
        raise HTTPException(status_code=503, detail="El envío seguro por WhatsApp aún no está configurado.")


def send_authentication_code(phone: str, code: str) -> None:
    """Envía un código con una plantilla AUTHENTICATION aprobada de Meta."""
    settings = get_settings()
    ensure_whatsapp_configured()
    url = (
        f"https://graph.facebook.com/{settings.whatsapp_graph_api_version}/"
        f"{settings.whatsapp_phone_number_id}/messages"
    )
    payload = {
        "messaging_product": "whatsapp",
        "to": phone,
        "type": "template",
        "template": {
            "name": settings.whatsapp_otp_template,
            "language": {"code": settings.whatsapp_template_language},
            "components": [
                {"type": "body", "parameters": [{"type": "text", "text": code}]},
                {
                    "type": "button",
                    "sub_type": "url",
                    "index": "0",
                    "parameters": [{"type": "text", "text": code}],
                },
            ],
        },
    }
    request = Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {settings.whatsapp_access_token}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=15) as response:
            if response.status >= 300:
                raise HTTPException(status_code=502, detail="Meta no pudo enviar el código de WhatsApp.")
    except HTTPError as exc:
        # No se propaga el cuerpo de Meta: puede contener datos operativos sensibles.
        raise HTTPException(status_code=502, detail="Meta rechazó el envío del código. Revisa la plantilla y la cuenta de WhatsApp.") from exc
    except (TimeoutError, URLError) as exc:
        raise HTTPException(status_code=502, detail="No se pudo conectar con el servicio de WhatsApp. Inténtalo de nuevo.") from exc
