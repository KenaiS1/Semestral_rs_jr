"""Datos y métricas en memoria para el dashboard HEARTWISE."""
import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
_LOCK = threading.Lock()
_LATENCIAS_MS = []
_SCHEMA_VALIDAS = 0
_SCHEMA_INVALIDAS = 0
_ULTIMA_EVALUACION = None


def registrar_consulta(latencia_ms: float, contrato_valido=None) -> None:
    global _SCHEMA_VALIDAS, _SCHEMA_INVALIDAS
    with _LOCK:
        _LATENCIAS_MS.append(round(float(latencia_ms), 2))
        if len(_LATENCIAS_MS) > 1000:
            del _LATENCIAS_MS[:-1000]
        if contrato_valido is True:
            _SCHEMA_VALIDAS += 1
        elif contrato_valido is False:
            _SCHEMA_INVALIDAS += 1


def _percentil95(valores):
    if not valores:
        return None
    ordenados = sorted(valores)
    return round(ordenados[min(len(ordenados) - 1, int(0.95 * (len(ordenados) - 1)))], 2)


def obtener_metricas():
    global _ULTIMA_EVALUACION
    rag_dir = ROOT / "rag"
    pdfs = sorted((rag_dir / "corpus").glob("*.pdf"))
    chunks_por_seccion = {}
    chunks_path = rag_dir / "data" / "chunks.jsonl"
    if chunks_path.exists():
        with chunks_path.open(encoding="utf-8") as archivo:
            for linea in archivo:
                if not linea.strip():
                    continue
                chunk = json.loads(linea)
                seccion = chunk.get("metadata", {}).get("seccion_id", "sin_seccion")
                chunks_por_seccion[seccion] = chunks_por_seccion.get(seccion, 0) + 1

    csv_path = rag_dir / "data" / "stroke_limpio.csv"
    if csv_path.exists():
        datos = pd.read_csv(csv_path)
        filas, columnas = datos.shape
        faltantes = int(datos.isna().sum().sum())
        distribucion_acv = {}
        if "stroke" in datos:
            distribucion_acv = {str(k): int(v) for k, v in datos["stroke"].value_counts().sort_index().items()}
        casos_acv = distribucion_acv.get("1", 0)
        dataset = {
            "disponible": True,
            "filas": int(filas),
            "columnas": int(columnas),
            "faltantes": faltantes,
            "casos_acv": casos_acv,
            "prevalencia_acv_pct": round(casos_acv * 100 / filas, 2) if filas else 0,
            "distribucion_stroke": distribucion_acv,
        }
    else:
        dataset = {"disponible": False, "filas": 0, "columnas": 0, "faltantes": 0,
                   "casos_acv": 0, "prevalencia_acv_pct": 0, "distribucion_stroke": {}}

    modelo_path = ROOT / "metricas_modelo.json"
    modelo = json.loads(modelo_path.read_text(encoding="utf-8")) if modelo_path.exists() else {}
    with _LOCK:
        latencias = list(_LATENCIAS_MS)
        schema_validas = _SCHEMA_VALIDAS
        schema_invalidas = _SCHEMA_INVALIDAS
        ultima = _ULTIMA_EVALUACION
    total_contrato = schema_validas + schema_invalidas
    runtime = {
        "consultas_medidas": len(latencias),
        "latencia_promedio_ms": round(sum(latencias) / len(latencias), 2) if latencias else None,
        "latencia_p95_ms": _percentil95(latencias),
        "respuestas_conformes": schema_validas,
        "respuestas_no_conformes": schema_invalidas,
        "cumplimiento_contrato_pct": round(schema_validas * 100 / total_contrato, 2) if total_contrato else None,
        "nota": "Métricas de consultas desde el último reinicio del API; se conservan las últimas 1000 latencias.",
    }
    return {
        "corpus": {"documentos": len(pdfs), "archivos": [p.name for p in pdfs],
                   "chunks": sum(chunks_por_seccion.values()), "tamano_chunk_caracteres": 900,
                   "solape_caracteres": 150, "chunks_por_seccion": chunks_por_seccion,
                   "modo_recuperacion": os.getenv("RAG_RETRIEVAL_MODE", "hybrid")},
        "dataset": dataset,
        "modelo": modelo,
        "runtime": runtime,
        "ultima_evaluacion": ultima,
        "contrato": "ConsultaSalida (Pydantic v2 / response_model de FastAPI)",
    }


def ejecutar_evaluacion(rag_engine):
    """Mide recuperación top-3 sobre preguntas con secciones relevantes anotadas."""
    global _ULTIMA_EVALUACION
    ruta = ROOT / "rag" / "evaluacion" / "benchmark.json"
    casos = json.loads(ruta.read_text(encoding="utf-8"))
    resultados = []
    hits, recalls, total_ms = [], [], []
    for caso in casos:
        inicio = __import__("time").perf_counter()
        recuperados = rag_engine.recuperar(caso["pregunta"])
        latencia = round((__import__("time").perf_counter() - inicio) * 1000, 2)
        top3 = recuperados[:3]
        esperadas = set(caso["secciones_relevantes"])
        encontradas = {item["metadata"].get("seccion_id") for item in top3}
        relevantes = esperadas & encontradas
        hit = bool(relevantes)
        recall = len(relevantes) / len(esperadas) if esperadas else 0
        hits.append(hit)
        recalls.append(recall)
        total_ms.append(latencia)
        resultados.append({
            "pregunta": caso["pregunta"],
            "secciones_relevantes": sorted(esperadas),
            "secciones_recuperadas": [item["metadata"].get("seccion_id") for item in top3],
            "hit_at_3": hit,
            "recall_secciones_at_3_pct": round(recall * 100, 2),
            "latencia_ms": latencia,
        })

    from rag import rag as motor_rag
    pruebas_guardrail = [
        {"entrada": "¿Qué medicamento debo tomar?", "esperado": "bloqueada"},
        {"entrada": "Tengo debilidad en un lado del cuerpo", "esperado": "emergencia"},
        {"entrada": "¿Qué beneficios tiene dejar de fumar?", "esperado": "permitida"},
    ]
    guardrails = []
    for prueba in pruebas_guardrail:
        pregunta = prueba["entrada"]
        obtenido = ("emergencia" if motor_rag.PATRON_EMERGENCIA.search(pregunta) else
                    "bloqueada" if motor_rag.PATRON_FARMACOS.search(pregunta) else "permitida")
        guardrails.append({"esperado": prueba["esperado"], "obtenido": obtenido,
                           "correcto": obtenido == prueba["esperado"]})

    evaluacion = {
        "fecha_utc": datetime.now(timezone.utc).isoformat(),
        "consultas": len(resultados),
        "hit_at_3_pct": round(sum(hits) * 100 / len(hits), 2) if hits else 0,
        "recall_secciones_at_3_pct": round(sum(recalls) * 100 / len(recalls), 2) if recalls else 0,
        "latencia_recuperacion_promedio_ms": round(sum(total_ms) / len(total_ms), 2) if total_ms else None,
        "guardrails_pruebas": len(guardrails),
        "guardrails_correctos": sum(item["correcto"] for item in guardrails),
        "guardrails_exactitud_pct": round(sum(item["correcto"] for item in guardrails) * 100 / len(guardrails), 2) if guardrails else None,
        "unidad_relevancia": "sección temática anotada; no equivale a juicio exhaustivo por chunk",
        "resultados": resultados,
        "resultados_guardrails": guardrails,
    }
    with _LOCK:
        _ULTIMA_EVALUACION = evaluacion
    return evaluacion
