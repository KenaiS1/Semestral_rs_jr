"""API REST del proyecto: consultas RAG y modelo de riesgo de ACV."""
import json
import logging
import os
import secrets
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal, Optional

import joblib
import pandas as pd
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Security
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import APIKeyHeader
from pydantic import BaseModel, ConfigDict, Field

from rag import rag

AQUI = Path(__file__).resolve().parent
log = logging.getLogger("uvicorn.error")
recursos = {}


# ---------- Contratos (Pydantic v2) ----------
class Entrada(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ConsultaEntrada(Entrada):
    pregunta: str = Field(min_length=3, max_length=500,
                          examples=["¿Qué beneficios tiene dejar de fumar?"])


class Cita(BaseModel):
    chunk_id: str
    texto_citado: str
    offset_inicio: int
    offset_fin: int
    seccion_id: str
    documento: str
    anio_original: int
    pagina_pdf_inicio: int
    pagina_pdf_fin: int


class Recuperado(BaseModel):
    chunk_id: str
    distancia: float


class ConsultaSalida(BaseModel):
    estado: Literal["respondida", "sin_evidencia", "bloqueada", "emergencia"]
    respuesta: str
    citas: list[Cita]
    recuperados: list[Recuperado]
    rechazadas: list[str]
    aviso: str


class PacienteEntrada(Entrada):
    age: float = Field(ge=0, le=120)
    avg_glucose_level: float = Field(gt=0, le=600)
    bmi: Optional[float] = Field(default=None, gt=0, le=120)
    hypertension: Literal[0, 1]
    heart_disease: Literal[0, 1]
    gender: str
    ever_married: str
    work_type: str
    Residence_type: str
    smoking_status: str


class RiesgoSalida(BaseModel):
    probabilidad: float = Field(ge=0, le=1)
    prioridad: Literal["baja", "media", "alta"]
    modelo: str
    aviso: str


# ---------- Arranque: carga una vez, sin reindexar ni reentrenar ----------
@asynccontextmanager
async def ciclo_de_vida(app: FastAPI):
    if not os.getenv("API_KEY"):
        raise RuntimeError("Falta la variable de entorno API_KEY.")
    rag.cargar()
    recursos["modelo"] = joblib.load(AQUI / "modelo_acv.pkl")
    recursos["metricas"] = json.loads(
        (AQUI / "metricas_modelo.json").read_text(encoding="utf-8"))
    yield
    recursos.clear()


# ---------- Seguridad ----------
cabecera = APIKeyHeader(name="X-API-Key", auto_error=False)


def verificar_clave(clave: Optional[str] = Security(cabecera)):
    esperada = os.getenv("API_KEY", "")
    if not clave or not esperada or not secrets.compare_digest(clave.encode(), esperada.encode()):
        raise HTTPException(401, "API key ausente o inválida.")


def categorias_validas():
    """Lee del modelo entrenado los valores permitidos de cada columna categórica."""
    pre = recursos["modelo"].named_steps["pre"]
    for nombre, transformador, columnas in pre.transformers_:
        if nombre == "cat":
            return {col: {str(v): v for v in valores}
                    for col, valores in zip(columnas, transformador.categories_)}
    raise RuntimeError("El modelo no tiene el preprocesado 'cat'.")


# ---------- Rutas versionadas ----------
v1 = APIRouter(prefix="/api/v1", dependencies=[Depends(verificar_clave)])


@v1.post("/consultas", response_model=ConsultaSalida, tags=["RAG"])
def consultar(entrada: ConsultaEntrada):
    r = rag.responder(entrada.pregunta)
    if r["estado"] == "error_llm":
        log.error("Error del LLM: %s", r["respuesta"])
        raise HTTPException(502, "No se pudo obtener respuesta del modelo de lenguaje.")
    return r


@v1.get("/categorias", tags=["Modelo ACV"])
def categorias() -> dict[str, list[str]]:
    return {col: sorted(valores) for col, valores in categorias_validas().items()}


@v1.post("/riesgo", response_model=RiesgoSalida, tags=["Modelo ACV"])
def riesgo(paciente: PacienteEntrada):
    datos = paciente.model_dump()
    for columna, permitidos in categorias_validas().items():
        if datos[columna] not in permitidos:
            raise HTTPException(
                422, f"Valor inválido en '{columna}'. Permitidos: {sorted(permitidos)}")
        datos[columna] = permitidos[datos[columna]]
    if datos["bmi"] is None:
        datos["bmi"] = float("nan")  # lo completa el imputador del pipeline

    prob = float(recursos["modelo"].predict_proba(pd.DataFrame([datos]))[0, 1])
    m = recursos["metricas"]
    if prob >= m["alta"]["umbral"]:
        prioridad = "alta"
    elif prob >= m["media_o_alta"]["umbral"]:
        prioridad = "media"
    else:
        prioridad = "baja"
    return {"probabilidad": round(prob, 4), "prioridad": prioridad, "modelo": m["modelo"],
            "aviso": "Estimación académica. No es un diagnóstico."}


# ---------- Aplicación ----------
app = FastAPI(title="API de riesgo de ACV y RAG", version="1.0.0", lifespan=ciclo_de_vida)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in
                   os.getenv("CORS_ORIGINS", "http://localhost:8501").split(",") if o.strip()],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "X-API-Key"],
)
app.include_router(v1)


@app.get("/health", tags=["Estado"])
def salud():
    return {"estado": "ok"}
