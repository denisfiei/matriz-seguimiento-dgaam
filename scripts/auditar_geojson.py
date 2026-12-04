import json
import pandas as pd
from pathlib import Path
from collections import Counter

with open("dashboard/static/geo/distritos.geojson", encoding="utf-8") as f:
    geo = json.load(f)

cat = pd.read_csv(
    "datos/catalogos/ubigeo_inei.csv",
    sep=";",
    dtype=str,
    encoding="utf-8-sig"
)

codigos_inei = set(cat["UBIGEO_INEI"].str.strip())
features = geo["features"]

codigos_geo = [
    str(x["properties"].get("ubigeo", "")).strip()
    for x in features
]

print("=== CONTROL DE CÓDIGOS ===")
print("Elementos GeoJSON:", len(features))
print("Códigos únicos:", len(set(codigos_geo)))
print("Códigos repetidos:", len(codigos_geo) - len(set(codigos_geo)))

adicionales = set(codigos_geo) - codigos_inei
faltantes = codigos_inei - set(codigos_geo)

print("\nCódigos adicionales:", adicionales)
print("Códigos INEI faltantes:", faltantes)

print("\n=== DETALLE DE ELEMENTOS ADICIONALES ===")
for x in features:
    p = x["properties"]
    if str(p.get("ubigeo", "")).strip() in adicionales:
        print(json.dumps(p, ensure_ascii=False, indent=2))

print("\n=== GEOMETRÍAS ===")
print(Counter(x.get("geometry", {}).get("type") for x in features))

print("\n=== ADVERTENCIAS Y PROVISIONALES ===")
print("Provisionales:", sum(
    bool(x["properties"].get("ubigeo_provisional"))
    for x in features
))
print("Con advertencia:", sum(
    bool(x["properties"].get("advertencia"))
    for x in features
))
