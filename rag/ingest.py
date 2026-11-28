"""Extrae secciones de la guía OMS, crea chunks y los indexa en ChromaDB."""
import json
import logging
import re
import unicodedata
from pathlib import Path

import chromadb
from pypdf import PdfReader
from sentence_transformers import SentenceTransformer

logging.getLogger("pypdf").setLevel(logging.ERROR)

AQUI = Path(__file__).resolve().parent
PDF = AQUI / "corpus" / "directrices-evaluacion-manejo-riesgo-cv-oms.pdf"
DIR_SECCIONES = AQUI / "data" / "secciones"
ARCHIVO_CHUNKS = AQUI / "data" / "chunks.jsonl"
DIR_CHROMA = AQUI / "chroma_db"
COLECCION = "guias_riesgo_cv"
MODELO = "intfloat/multilingual-e5-small"
TAMANO = 900    # caracteres por chunk
SOLAPE = 150    # caracteres repetidos entre chunks seguidos


def titulo(texto, numero=None):
    """Patrón de un título al inicio de línea (puede ocupar dos líneas)."""
    palabras = r"\s+".join(map(re.escape, texto.split()))
    if numero:
        palabras = rf"(?:{re.escape(numero)}\.?\s*)?" + palabras
    return rf"(?m)^[ \t]*{palabras}[ \t]*$"


# (id, nombre, pág. PDF inicial, título inicial, pág. PDF final, título siguiente, menciona fármacos)
SECCIONES = [
    ("tabaco", "Tabaco", 41, titulo("Tabaco", "1.1"),
     43, titulo("Régimen alimentario", "1.2"), True),
    ("alimentacion", "Régimen alimentario", 43, titulo("Régimen alimentario", "1.2"),
     49, titulo("Actividad física", "1.3"), False),
    ("actividad", "Actividad física", 49, titulo("Actividad física", "1.3"),
     51, titulo("Peso corporal", "1.4"), False),
    ("peso", "Peso corporal", 51, titulo("Peso corporal", "1.4"),
     52, titulo("Alcohol", "1.5"), False),
    ("presion", "Disminución de la presión arterial y metas",
     56, titulo("Disminución de la presión arterial", "4"),
     58, titulo("Elección del tratamiento farmacológico inicial"), True),
    ("glucosa", "Control de la glucemia", 72, titulo("Control de la glucemia", "7"),
     74, titulo("Tratamiento con ácido acetilsalicílico", "8"), True),
]


def limpiar_pagina(texto):
    texto = unicodedata.normalize("NFKC", texto or "")
    lineas = []
    for linea in texto.splitlines():
        s = linea.strip()
        # Encabezados repetidos y números de página sueltos
        if re.fullmatch(r"PARTE\s*3\s+Base de las recomendaciones.*?\d{1,3}", s):
            continue
        if re.fullmatch(r"\d{0,3}\s*Prevención de las enfermedades cardiovasculares\s*\d{0,3}", s):
            continue
        if re.fullmatch(r"\d{1,3}", s):
            continue
        lineas.append(linea.rstrip())
    return "\n".join(lineas)


def buscar(paginas, num, patron):
    """Busca un título en la página indicada. Devuelve el match o None."""
    return re.search(patron, paginas[num])


def extraer(paginas, ini, m_ini, fin, m_fin):
    """Une el texto entre dos títulos y recuerda dónde empieza cada página."""
    texto, marcas = "", []
    for num in range(ini, fin + 1):
        desde = m_ini.start() if num == ini else 0
        hasta = m_fin.start() if num == fin else len(paginas[num])
        trozo = paginas[num][desde:hasta]
        trozo = re.sub(r"(?<=[a-záéíóúñ])-[ \t]*\n(?=[a-záéíóúñ])", "", trozo)
        trozo = " ".join(trozo.split())
        if not trozo:
            continue
        if texto:
            texto += " "
        marcas.append((len(texto), num))
        texto += trozo
    return texto, marcas


def dividir(texto):
    inicio = 0
    while inicio < len(texto):
        fin = min(inicio + TAMANO, len(texto))
        if fin < len(texto):
            corte = texto.rfind(" ", inicio + TAMANO // 2, fin)
            if corte != -1:
                fin = corte
        yield inicio, fin
        if fin == len(texto):
            break
        siguiente = fin - SOLAPE
        espacio = texto.find(" ", siguiente, fin)
        inicio = espacio + 1 if espacio != -1 else siguiente


def pagina_en(marcas, posicion):
    return [num for desde, num in marcas if desde <= posicion][-1]


def main():
    reader = PdfReader(PDF)
    necesarias = {n for s in SECCIONES for n in range(s[2], s[4] + 1)}
    paginas = {n: limpiar_pagina(reader.pages[n - 1].extract_text()) for n in sorted(necesarias)}

    encontrados, errores = [], []
    for sid, nombre, ini, pat_ini, fin, pat_fin, farmacos in SECCIONES:
        m_ini = buscar(paginas, ini, pat_ini)
        m_fin = buscar(paginas, fin, pat_fin)
        for m, num in ((m_ini, ini), (m_fin, fin)):
            if m is None:
                errores.append((sid, num))
        if m_ini and m_fin:
            encontrados.append((sid, nombre, ini, m_ini, fin, m_fin, farmacos))

    if errores:
        for sid, num in errores:
            print(f"\n[ERROR] '{sid}': no encontré un título en la pág. PDF {num}. Texto:")
            print(paginas[num])
        raise SystemExit("No se indexó nada. Copia estos errores para ajustar los títulos.")

    DIR_SECCIONES.mkdir(parents=True, exist_ok=True)
    chunks = []
    for sid, nombre, ini, m_ini, fin, m_fin, farmacos in encontrados:
        texto, marcas = extraer(paginas, ini, m_ini, fin, m_fin)
        # Los offsets de cada chunk se refieren a este archivo
        (DIR_SECCIONES / f"{sid}.txt").write_text(texto, encoding="utf-8")
        for i, (a, b) in enumerate(dividir(texto), 1):
            pag_a, pag_b = pagina_en(marcas, a), pagina_en(marcas, b - 1)
            chunks.append({
                "id": f"oms2007-{sid}-{i:03d}",
                "texto": texto[a:b],
                "metadata": {
                    "documento": PDF.name,
                    "organizacion": "OMS (traducción OPS)",
                    "anio_original": 2007,
                    "anio_traduccion": 2010,
                    "seccion_id": sid,
                    "seccion": nombre,
                    "pagina_pdf_inicio": pag_a,
                    "pagina_pdf_fin": pag_b,
                    "offset_inicio": a,
                    "offset_fin": b,
                    "menciona_farmacos": farmacos,
                },
            })
        print(f"{sid}: {len(texto)} caracteres, págs. PDF {ini}-{pagina_en(marcas, len(texto) - 1)}")

    ARCHIVO_CHUNKS.write_text(
        "".join(json.dumps(c, ensure_ascii=False) + "\n" for c in chunks), encoding="utf-8")

    print(f"\nCargando {MODELO}...")
    modelo = SentenceTransformer(MODELO)
    # Los modelos E5 esperan los prefijos "passage: " y "query: "
    vectores = modelo.encode(
        [f"passage: {c['texto']}" for c in chunks],
        normalize_embeddings=True, show_progress_bar=True)

    cliente = chromadb.PersistentClient(path=str(DIR_CHROMA))
    try:
        cliente.delete_collection(COLECCION)  # evita restos de ejecuciones anteriores
    except Exception:
        pass
    coleccion = cliente.create_collection(COLECCION, metadata={"hnsw:space": "cosine"})
    coleccion.add(
        ids=[c["id"] for c in chunks],
        documents=[c["texto"] for c in chunks],
        metadatas=[c["metadata"] for c in chunks],
        embeddings=vectores.tolist(),
    )
    print(f"\nIndexados {coleccion.count()} chunks en {DIR_CHROMA.name}/")

    for consulta in ["¿Qué beneficios tiene dejar de fumar?",
                     "¿Cuánta actividad física se recomienda?",
                     "¿Cómo influye la sal en la presión arterial?"]:
        vector = modelo.encode([f"query: {consulta}"], normalize_embeddings=True)
        r = coleccion.query(query_embeddings=vector.tolist(), n_results=3)
        print(f"\nCONSULTA: {consulta}")
        for cid, meta, doc in zip(r["ids"][0], r["metadatas"][0], r["documents"][0]):
            print(f"  [{cid}] pág. PDF {meta['pagina_pdf_inicio']}: {doc[:150]}...")


if __name__ == "__main__":
    main()