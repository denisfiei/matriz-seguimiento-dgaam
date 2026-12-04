import runpy, contextlib, io, unicodedata, re
import pandas as pd
from pathlib import Path

with contextlib.redirect_stdout(io.StringIO()):
    g = runpy.run_path("scripts/diagnostico_datos.py")

leer = g["leer_excel"]
base = Path("datos/originales")

def normalizar(s):
    s = str(s or "").strip().upper()
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s)

ub = pd.read_csv("datos/catalogos/ubigeo_inei.csv", sep=";", dtype=str)
catalogo_geo = {
    tuple(normalizar(x) for x in fila)
    for fila in ub[["DEPARTAMENTO", "PROVINCIA", "DISTRITO"]].values
}
catalogo_codigos = set(ub["UBIGEO_INEI"].str.strip())

for archivo, hoja, inicio in [
    ("APROBADOS.xlsx", "FORMALIZADOS", 5),
    ("FORMALIZADOS.xlsx", "FORMALIZADOS", 5),
]:
    filas = leer(base / archivo)[hoja]
    total = validos = vacios = 0
    ejemplos = []

    for n, c in filas:
        if n < inicio or not c.get(1, "").strip():
            continue
        total += 1
        geo = tuple(normalizar(c.get(i, "")) for i in (8, 9, 10))
        if not all(geo):
            vacios += 1
        elif geo in catalogo_geo:
            validos += 1
        elif len(ejemplos) < 8:
            ejemplos.append(geo)

    print(f"\n{archivo}: {validos}/{total} reconocidas; {vacios} vacías")
    print("Ejemplos no reconocidos:", ejemplos)

filas = leer(base / "DESAPROBADOS.xlsx")["Sheet1"]
total = validos = vacios = 0
ejemplos = []

for n, c in filas:
    if n < 2:
        continue
    total += 1
    bruto = c.get(8, "").strip()
    digitos = re.sub(r"\D", "", bruto)

    if not bruto:
        vacios += 1
    elif digitos in catalogo_codigos:
        validos += 1
    elif len(ejemplos) < 10:
        ejemplos.append(bruto)

print(f"\nDESAPROBADOS: {validos}/{total} códigos reconocidos; {vacios} vacíos")
print("Ejemplos de códigos no reconocidos:", ejemplos)
