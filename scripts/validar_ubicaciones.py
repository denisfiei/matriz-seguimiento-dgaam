import runpy, contextlib, io, unicodedata, re
import pandas as pd
from pathlib import Path
from collections import Counter

with contextlib.redirect_stdout(io.StringIO()):
    g = runpy.run_path("scripts/diagnostico_datos.py")

leer = g["leer_excel"]
base = Path("datos/originales")

def norm(s):
    s = unicodedata.normalize("NFKD", str(s or "").strip().upper())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s)

ub = pd.read_csv("datos/catalogos/ubigeo_inei.csv", sep=";", dtype=str)
catalogo = {
    tuple(norm(x) for x in fila)
    for fila in ub[["DEPARTAMENTO", "PROVINCIA", "DISTRITO"]].values
}

for archivo, hoja, inicio in [
    ("APROBADOS.xlsx", "FORMALIZADOS", 5),
    ("FORMALIZADOS.xlsx", "FORMALIZADOS", 5),
]:
    filas = leer(base / archivo)[hoja]
    total = validos = 0
    errores = Counter()

    for n, c in filas:
        if n < inicio or not c.get(1, "").strip():
            continue
        total += 1
        geo = tuple(norm(c.get(i, "")) for i in (8, 9, 10))
        if geo in catalogo:
            validos += 1
        else:
            errores[geo] += 1

    print(f"\n{archivo}: {validos}/{total} reconocidas")
    print("Ubicaciones diferentes:", sum(errores.values()))
    for geo, cantidad in errores.most_common(12):
        print(f"  {geo}: {cantidad}")

filas = leer(base / "DESAPROBADOS.xlsx")["Sheet1"]
total = validos = vacios = 0
errores = Counter()

for n, c in filas:
    if n < 2:
        continue
    total += 1
    bruto = c.get(8, "").strip()
    partes = re.split(r"\s+-\s+", bruto)

    if not bruto:
        vacios += 1
    elif len(partes) == 3 and tuple(norm(x) for x in partes) in catalogo:
        validos += 1
    else:
        errores[bruto] += 1

print(f"\nDESAPROBADOS: {validos}/{total} reconocidas; {vacios} vacías")
print("Ubicaciones diferentes:", sum(errores.values()))
for geo, cantidad in errores.most_common(12):
    print(f"  {geo}: {cantidad}")
