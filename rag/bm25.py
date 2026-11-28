"""BM25 léxico sobre los chunks persistidos del corpus."""
import json
import math
import re
import unicodedata
from collections import Counter
from functools import lru_cache
from pathlib import Path

CHUNKS_PATH = Path(__file__).resolve().parent / "data" / "chunks.jsonl"
TOKEN_RE = re.compile(r"[a-z0-9]+")
STOPWORDS = frozenset({
    "a", "al", "algo", "como", "con", "de", "del", "desde", "el", "ella",
    "en", "es", "esta", "este", "ha", "la", "las", "lo", "los", "mas",
    "mi", "muy", "no", "o", "para", "por", "que", "se", "sin", "su",
    "sus", "un", "una", "unas", "uno", "unos", "y"
})
K1 = 1.5
B = 0.75


def tokenizar(texto: str) -> list[str]:
    """Normaliza acentos y devuelve términos útiles para la búsqueda léxica."""
    normalizado = unicodedata.normalize("NFKD", texto.casefold())
    normalizado = "".join(c for c in normalizado if not unicodedata.combining(c))
    return [t for t in TOKEN_RE.findall(normalizado) if len(t) > 1 and t not in STOPWORDS]


@lru_cache(maxsize=1)
def _indice():
    documentos = []
    with CHUNKS_PATH.open(encoding="utf-8") as archivo:
        for linea in archivo:
            if linea.strip():
                documentos.append(json.loads(linea))
    tokenizados = [tokenizar(doc.get("texto", "")) for doc in documentos]
    total = len(documentos)
    frecuencias = Counter(term for tokens in tokenizados for term in set(tokens))
    idf = {
        term: math.log(1 + (total - frecuencia + 0.5) / (frecuencia + 0.5))
        for term, frecuencia in frecuencias.items()
    }
    promedio = sum(map(len, tokenizados)) / total if total else 0.0
    return documentos, tokenizados, idf, promedio


def buscar(pregunta: str, limite: int = 15) -> list[dict]:
    """Devuelve documentos con puntuación BM25 positiva, ordenados por relevancia."""
    documentos, tokenizados, idf, promedio = _indice()
    terminos = set(tokenizar(pregunta))
    if not terminos or not documentos:
        return []
    resultados = []
    for indice, tokens in enumerate(tokenizados):
        frecuencias = Counter(tokens)
        longitud = len(tokens)
        puntuacion = 0.0
        for termino in terminos:
            tf = frecuencias.get(termino, 0)
            if not tf:
                continue
            denominador = tf + K1 * (1 - B + B * longitud / promedio) if promedio else tf + K1
            puntuacion += idf[termino] * (tf * (K1 + 1) / denominador)
        if puntuacion > 0:
            doc = documentos[indice]
            resultados.append({
                "id": doc["id"],
                "texto": doc["texto"],
                "metadata": doc.get("metadata", {}),
                "bm25_score": puntuacion,
            })
    resultados.sort(key=lambda item: (-item["bm25_score"], item["id"]))
    return resultados[:max(0, limite)]