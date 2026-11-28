# Proyecto de riesgo cardiovascular

Monorepositorio con la API FastAPI en la raíz, el motor RAG en `rag/`, la interfaz web en `interfaz/` y la integración de eventos en `orchestration/`.

## Estructura

```text
.
├── api.py                 # API REST (FastAPI)
├── dashboard.py           # Métricas y benchmark del dashboard
├── modelo_acv.pkl         # Pipeline de predicción
├── metricas_modelo.json   # Métricas del modelo de ACV
├── rag/                   # Recuperación, corpus e índice Chroma
├── interfaz/              # Sitio servido por Nginx
├── orchestration/         # Eventos, contratos y guía n8n
├── api/                   # Entrenamiento del modelo
├── Dockerfile
└── docker-compose.yml
```

## Ejecutar

1. Copia `.env.example` a `.env` y configura claves propias para `API_KEY` y `GEMINI_API_KEY`.
2. Ejecuta `docker compose up -d --build`.
3. Abre `http://localhost:8080`, introduce la `API_KEY` y usa el chat RAG. En **Dashboard**, pulsa **Actualizar** y luego **Ejecutar benchmark**.
4. La documentación OpenAPI está en `http://localhost:8000/docs`.

El dashboard muestra conteos del corpus y dataset, métricas persistidas del modelo, latencia y conformidad del contrato de consulta desde el último arranque de la API. El benchmark mide Hit@3 y recall sobre secciones relevantes anotadas, además de casos básicos de guardrails. Es una evaluación pequeña por sección temática, no un juicio exhaustivo de relevancia por chunk.

## Orquestación opcional con n8n

Define `ORCHESTRATION_WEBHOOK_URL` y `ORCHESTRATION_WEBHOOK_SECRET` en `.env`; sigue la guía de `orchestration/README.md`. Usa una Test URL mientras el Webhook esté escuchando pruebas, o la Production URL con el workflow activo.

## Notas de persistencia y evaluación

El índice Chroma se incluye en `rag/chroma_db` y se carga sin reindexar al recibir consultas. Para reconstruirlo ejecuta `python rag/ingest.py`. La latencia del dashboard se reinicia al recrear el contenedor; el benchmark puede volver a ejecutarse desde la interfaz.

La recuperación predeterminada combina búsqueda vectorial densa y BM25 con Reciprocal Rank Fusion (RRF). Se configura con RAG_RETRIEVAL_MODE=hybrid; dense permite usar solo búsqueda vectorial. BM25 carga los fragmentos existentes de rag/data/chunks.jsonl y no necesita otra dependencia ni reindexar Chroma.

La interfaz incluye la vista Calcular riesgo. El formulario obtiene sus categorías válidas desde GET /api/v1/categorias y envía el cálculo a POST /api/v1/riesgo; la API key se mantiene solo en memoria de la pestaña.
