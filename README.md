# Proyecto de riesgo cardiovascular

Monorepositorio con la API FastAPI en la raíz, el motor y los recursos RAG en `rag/`, y la interfaz web en `interfaz/`.

## Estructura

```text
.
├── api.py                 # API REST (FastAPI)
├── modelo_acv.pkl         # Pipeline de predicción
├── metricas_modelo.json   # Umbrales y metadatos del modelo
├── rag/                   # Recuperación, generación, corpus e índice Chroma
├── interfaz/              # Sitio estático servido por Nginx
├── api/                   # Entrenamiento del modelo
├── Dockerfile
└── docker-compose.yml
```

## Ejecutar con Docker Compose

1. Copia `.env.example` a `.env` y configura `API_KEY` y `GEMINI_API_KEY`.
2. Ejecuta `docker compose up --build`.
3. Abre la interfaz en `http://localhost:8080` y la documentación en `http://localhost:8000/docs`.

La API valida `X-API-Key` en las rutas `/api/v1`. El índice RAG ya generado se incluye dentro de `rag/chroma_db`; para volver a generarlo ejecuta `python rag/ingest.py` en un entorno con las dependencias instaladas.

La interfaz consulta `/api/v1/consultas` y muestra las citas y páginas que devuelve el RAG. Al iniciar una consulta pide la `API_KEY`; la clave permanece en memoria mientras la pestaña está abierta y no se guarda en el historial. Las conversaciones se almacenan localmente en el navegador. El panel Dashboard deja las métricas de evaluación como pendientes hasta importar resultados calculados.

## Ejecutar la API localmente

Instala `requirements.txt`, define `API_KEY` y `GEMINI_API_KEY`, y ejecuta:

```bash
uvicorn api:app --reload
```
