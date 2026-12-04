import json
import pandas as pd
from pathlib import Path

geo_path = Path("dashboard/static/geo/distritos.geojson")
ubigeo_path = Path("datos/catalogos/ubigeo_inei.csv")

with geo_path.open("r", encoding="utf-8") as f:
    geo = json.load(f)

catalogo = pd.read_csv(ubigeo_path, sep=";", dtype=str, encoding="utf-8-sig")

print("=== ESTRUCTURA GEOJSON ===")
print("Tipo:", geo.get("type"))
print("Cantidad de elementos:", len(geo.get("features", [])))

features = geo.get("features", [])
if features:
    propiedades = features[0].get("properties", {})
    print("Propiedades:", list(propiedades.keys()))
    print("Primera muestra:", propiedades)

    print("\n=== POSIBLES CAMPOS UBIGEO ===")
    for campo in propiedades:
        valores = [str(x.get("properties", {}).get(campo, "")) for x in features[:10]]
        if any("ubigeo" in campo.lower() or "id" in campo.lower() or "codigo" in campo.lower() for _ in [0]):
            print(campo, "->", valores)

print("\n=== COMPARACIÓN DE CÓDIGOS ===")
campos = list(features[0].get("properties", {}).keys()) if features else []
for campo in campos:
    valores = {
        str(x.get("properties", {}).get(campo, "")).strip().zfill(6)
        for x in features
    }
    coincidencias = set(catalogo["UBIGEO_INEI"]) & valores
    if len(coincidencias) > 100:
        print("Campo candidato:", campo)
        print("Códigos distintos:", len(valores))
        print("Coincidencias con INEI:", len(coincidencias))
        print("Faltantes del catálogo:", len(set(catalogo["UBIGEO_INEI"]) - valores))
