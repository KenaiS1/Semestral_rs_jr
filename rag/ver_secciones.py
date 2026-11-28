import logging
import re
from pathlib import Path
from pypdf import PdfReader

logging.getLogger("pypdf").setLevel(logging.ERROR)

BASE = Path(__file__).resolve().parent
PDF = BASE / "corpus" / "directrices-evaluacion-manejo-riesgo-cv-oms.pdf"
paginas = PdfReader(PDF).pages
lineas = []

# Índice completo
for n in (3, 4):
    lineas.append(f"=== ÍNDICE, pág. PDF {n} ===\n{paginas[n - 1].extract_text()}")

# Inicio y posibles títulos de las partes II y III (págs. PDF 31 a 78)
for n in range(31, 79):
    texto = paginas[n - 1].extract_text() or ""
    titulos = [
        l.strip() for l in texto[500:].splitlines()
        if re.match(r"\s*(\d{1,2}\.\s+[A-ZÁÉÍÓÚ]|CUADRO|Cuadro \d)", l)
    ]
    lineas.append(f"\n=== pág. PDF {n} ===\n{texto[:500]}")
    if titulos:
        lineas.append("TÍTULOS: " + " | ".join(titulos))

(BASE / "secciones_oms.txt").write_text("\n".join(lineas), encoding="utf-8")
print("Listo: secciones_oms.txt")
