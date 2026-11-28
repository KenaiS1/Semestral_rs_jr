# Orquestación de eventos

Esta carpeta contiene el publicador de eventos de la API y contratos JSON para conectarlo manualmente con n8n, un webhook propio o un gateway. La integración es opcional: sin `ORCHESTRATION_WEBHOOK_URL`, la API no envía eventos.

## Eventos publicados

- `consulta.procesada`: incluye solo el estado RAG y la cantidad de citas. No incluye la pregunta ni la respuesta.
- `riesgo.calculado`: incluye prioridad, probabilidad y nombre del modelo. No incluye datos del paciente.

Cada POST contiene `event_id`, `event_type`, `occurred_at` y `data`. Los encabezados `X-Event-Id` y `X-Event-Signature` llevan el identificador y la firma HMAC-SHA256 sobre los bytes exactos del cuerpo.

## Conectar n8n manualmente

1. Crea en n8n un workflow con un nodo **Webhook** configurado para `POST` y copia su URL de producción.
2. En `.env` de la raíz configura `ORCHESTRATION_WEBHOOK_URL` y `ORCHESTRATION_WEBHOOK_SECRET` con un secreto compartido aleatorio.
3. Configura el workflow para validar `X-Event-Signature` como HMAC-SHA256 del cuerpo sin procesar. Rechaza solicitudes sin firma válida.
4. Añade una regla por `event_type` y `data`; por ejemplo, continúa solo si `event_type` es `riesgo.calculado` y `data.prioridad` es `alta`.
5. Conecta las acciones (notificación o sistema de gestión) con credenciales guardadas en n8n, no en el JSON del workflow.
6. Prueba una entrega válida, una firma inválida y el caso en que n8n no esté disponible.

La entrega es de mejor esfuerzo: corre en segundo plano, tiene timeout de 5 segundos y un fallo no invalida la respuesta de la API. Para no perder eventos durante caídas, añade una cola persistente o patrón outbox con reintentos e idempotencia por `event_id`.

## Contratos

- `schemas/event.schema.json`: envoltura común.
- `schemas/consulta-procesada.schema.json`: objeto `data` de consulta.
- `schemas/riesgo-calculado.schema.json`: objeto `data` del cálculo académico.
