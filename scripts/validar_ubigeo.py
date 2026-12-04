import pandas as pd
from pathlib import Path

base = Path("datos/originales")
ub = pd.read_csv("datos/catalogos/ubigeo_inei.csv", sep=";", dtype=str)
ub = ub.apply(lambda c: c.str.strip())

catalogo = set(ub["UBIGEO_INEI"])

for archivo in ["APROBADOS.xlsx", "FORMALIZADOS.xlsx"]:
    df = pd.read_excel(base / archivo, sheet_name="FORMALIZADOS", header=3, dtype=str)
    df.columns = df.columns.astype(str).str.strip()
    claves = ["Departamento", "Provincia", "Distrito"]
    geo = df[claves].fillna("").apply(lambda c: c.str.strip().str.upper())
    ref = ub.copy()
    for c in claves:
        ref[c] = ref[c.upper()].str.strip().str.upper()
    validos = set(map(tuple, ref[claves].values))
    encontrados = sum(tuple(x) in validos for x in geo.values)
    print(f"{archivo}: {encontrados}/{len(df)} ubicaciones reconocidas por INEI")

df = pd.read_excel(base / "DESAPROBADOS.xlsx", header=0, dtype=str)
col = "Ubigeo DM"
codigos = df[col].fillna("").str.strip()
validos = codigos.isin(catalogo)
print(f"\nDESAPROBADOS: {validos.sum()}/{len(df)} códigos encontrados en INEI")
print("Ejemplos de códigos no reconocidos:", codigos[~validos].drop_duplicates().head(10).tolist())
