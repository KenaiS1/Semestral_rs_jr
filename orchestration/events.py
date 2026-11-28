"""Publicación opcional de eventos hacia n8n u otro receptor HTTP."""
import hashlib
import hmac
import json
import logging
import os
import urllib.error
import urllib.request
from datetime import datetime, timezone
from uuid import uuid4

log = logging.getLogger("uvicorn.error")


def publicar_evento(tipo: str, datos: dict) -> None:
    """Envía un evento firmado; los fallos se registran y no afectan la API."""
    destino = os.getenv("ORCHESTRATION_WEBHOOK_URL", "").strip()
    if not destino:
        return
    secreto = os.getenv("ORCHESTRATION_WEBHOOK_SECRET", "")
    if not secreto:
        log.error("Webhook configurado sin ORCHESTRATION_WEBHOOK_SECRET; evento omitido.")
        return
    evento = {"event_id": str(uuid4()), "event_type": tipo,
              "occurred_at": datetime.now(timezone.utc).isoformat(), "data": datos}
    cuerpo = json.dumps(evento, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    firma = hmac.new(secreto.encode("utf-8"), cuerpo, hashlib.sha256).hexdigest()
    solicitud = urllib.request.Request(
        destino, data=cuerpo,
        headers={"Content-Type": "application/json", "X-Event-Id": evento["event_id"],
                 "X-Event-Signature": f"sha256={firma}"}, method="POST")
    try:
        with urllib.request.urlopen(solicitud, timeout=5) as respuesta:
            if respuesta.status >= 300:
                log.warning("Webhook respondió con estado HTTP %s.", respuesta.status)
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        log.warning("No se pudo entregar el evento %s: %s", tipo, error)
