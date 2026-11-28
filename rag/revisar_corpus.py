from pathlib import Path
from pypdf import PdfReader

BASE = Path(__file__).resolve().parent
CORPUS = BASE / "corpus"
SALIDA = BASE / "resumen_corpus.txt"
CLAVES = {
    "tabaco": ["tabaco", "tobacco", "fumar", "smoking"],
    "presion": ["presión arterial", "hipertensión", "blood pressure", "hypertension"],
    "glucosa": ["glucosa", "diabetes", "glucose"],
    "peso": ["obesidad", "sobrepeso", "obesity", "overweight"],
    "alimentacion": ["alimentación", "dieta", "diet"],
    "actividad": ["actividad física", "physical activity"],
}


def marcadores(reader, items, nivel=0):
    for item in items:
        if isinstance(item, list):
            yield from marcadores(reader, item, nivel + 1)
        elif nivel < 3:
            try:
                pagina = reader.get_destination_page_number(item) + 1
            except Exception:
                pagina = "?"
            yield f"{'  ' * nivel}- {item.title} (pág. {pagina})"


lineas = []
for pdf in sorted(CORPUS.glob("*.pdf")):
    print(f"Revisando {pdf.name}...")
    reader = PdfReader(pdf)
    textos = [(p.extract_text() or "") for p in reader.pages]
    sin_texto = [i for i, t in enumerate(textos, 1) if len(t.strip()) < 50]

    lineas.append(f"\n===== {pdf.name} =====")
    lineas.append(f"Páginas: {len(textos)} | Casi sin texto: {len(sin_texto)}")

    try:
        indice = list(marcadores(reader, reader.outline))
    except Exception:
        indice = []

    if indice:
        lineas.append("Marcadores:")
        lineas.extend(indice)
    else:
        lineas.append("Sin marcadores. Primeras 12 páginas:")
        for i, t in enumerate(textos[:12], 1):
            lineas.append(f"--- pág. {i} ---\n{t[:1500]}")

    lineas.append("Páginas por tema (número de página del PDF):")
    for tema, palabras in CLAVES.items():
        conteo = {
            i: sum(t.lower().count(p) for p in palabras)
            for i, t in enumerate(textos, 1)
        }
        top = sorted((i for i in conteo if conteo[i]), key=lambda i: -conteo[i])[:15]
        lineas.append(f"  {tema}: {sorted(top)}")

if lineas:
    SALIDA.write_text("\n".join(lineas), encoding="utf-8")
    print(f"Listo: {SALIDA}")
else:
    print("No encontré PDF en la carpeta 'corpus'.")
