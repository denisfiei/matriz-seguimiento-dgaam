from pathlib import Path
import pandas as pd
import unicodedata
import re

base = Path("datos/procesados")
p = base / "historial_solicitudes_con_ubigeo.csv"
eqp = Path("datos/catalogos/equivalencias_ubigeo.csv")

df = pd.read_csv(p, dtype=str, encoding="utf-8-sig").fillna("")
eq = pd.read_csv(eqp, dtype=str, encoding="utf-8-sig").fillna("")

def norm(x):
    x = unicodedata.normalize("NFKD", str(x).upper().strip())
    x = "".join(c for c in x if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", x).strip()

eq = eq[eq["estado_validacion"].str.upper().eq("VALIDADA")].copy()

mapa = {}
for _, r in eq.iterrows():
    origen = "|".join(norm(r[c]) for c in [
        "departamento_origen", "provincia_origen", "distrito_origen"
    ])
    destino = "|".join(norm(r[c]) for c in [
        "departamento_inei", "provincia_inei", "distrito_inei"
    ])
    mapa[origen] = (destino, r["ubigeo_inei"])

aplicadas = 0
for i, r in df[df["estado_ubigeo"] == "PENDIENTE_REVISION"].iterrows():
    clave = "|".join(norm(r[c]) for c in [
        "departamento", "provincia", "distrito"
    ])
    if clave in mapa:
        destino, ubigeo = mapa[clave]
        df.at[i, "ubigeo_inei"] = ubigeo
        df.at[i, "estado_ubigeo"] = "COINCIDENCIA_POR_EQUIVALENCIA_VALIDADA"
        aplicadas += 1

df.to_csv(base / "historial_solicitudes_con_ubigeo.csv", index=False, encoding="utf-8-sig")

pend = df[df["estado_ubigeo"] == "PENDIENTE_REVISION"]
pend.to_csv(base / "ubigeos_pendientes_revision.csv", index=False, encoding="utf-8-sig")

print("Equivalencias aplicadas:", aplicadas)
print("Coincidencias exactas:", (df["estado_ubigeo"] == "COINCIDENCIA_EXACTA").sum())
print("Por equivalencia validada:", (df["estado_ubigeo"] == "COINCIDENCIA_POR_EQUIVALENCIA_VALIDADA").sum())
print("Pendientes:", len(pend))
print("\nPendientes por ubicación:")
print(pend.groupby(["departamento", "provincia", "distrito"]).size().sort_values(ascending=False).head(20).to_string())
