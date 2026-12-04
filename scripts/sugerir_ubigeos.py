import runpy, contextlib, io, unicodedata, re
import pandas as pd
from pathlib import Path
from collections import Counter
from difflib import SequenceMatcher

with contextlib.redirect_stdout(io.StringIO()):
    g = runpy.run_path("scripts/diagnostico_datos.py")

leer = g["leer_excel"]
base = Path("datos/originales")

def norm(s):
    s = unicodedata.normalize("NFKD", str(s or "").strip().upper())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s)

ub = pd.read_csv("datos/catalogos/ubigeo_inei.csv", sep=";", dtype=str)
catalogo = [
    tuple(norm(x) for x in fila)
    for fila in ub[["DEPARTAMENTO", "PROVINCIA", "DISTRITO"]].values
]

pendientes = Counter()

for archivo, hoja, inicio in [
    ("APROBADOS.xlsx", "FORMALIZADOS", 5),
    ("FORMALIZADOS.xlsx", "FORMALIZADOS", 5),
]:
    for n, c in leer(base / archivo)[hoja]:
        if n < inicio or not c.get(1, "").strip():
            continue
        geo = tuple(norm(c.get(i, "")) for i in (8, 9, 10))
        if geo not in catalogo:
            pendientes[geo] += 1

for n, c in leer(base / "DESAPROBADOS.xlsx")["Sheet1"]:
    if n < 2:
        continue
    partes = re.split(r"\s+-\s+", c.get(8, "").strip())
    if len(partes) != 3:
        continue
    geo = tuple(norm(x) for x in partes)
    if geo not in catalogo:
        pendientes[geo] += 1

print("UBICACIONES PENDIENTES Y POSIBLES COINCIDENCIAS")
print("================================================")

for geo, cantidad in pendientes.most_common():
    depto, provincia, distrito = geo
    candidatos = []

    for reg in catalogo:
        if reg[0] != depto:
            continue
        if reg[1] != provincia:
            continue

        similitud = SequenceMatcher(None, distrito, reg[2]).ratio()
        if similitud >= 0.55:
            candidatos.append((similitud, reg[2]))

    candidatos.sort(reverse=True)

    print(f"\n{cantidad} registros | {' - '.join(geo)}")
    if candidatos:
        for score, nombre in candidatos[:3]:
            print(f"  Posible distrito: {nombre} ({score:.0%})")
    else:
        print("  Sin candidato dentro del mismo departamento y provincia")
