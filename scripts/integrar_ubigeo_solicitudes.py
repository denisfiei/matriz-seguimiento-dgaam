from pathlib import Path
import pandas as pd
import re
import unicodedata

base = Path("datos/procesados")
catalogo_path = Path("datos/catalogos/ubigeo_inei.csv")

df = pd.read_csv(base / "historial_solicitudes_fuente.csv", dtype=str, encoding="utf-8-sig").fillna("")
ub = pd.read_csv(catalogo_path, sep=";", dtype=str, encoding="utf-8-sig").fillna("")

def normalizar(x):
    x = str(x).strip().upper()
    x = unicodedata.normalize("NFKD", x)
    x = "".join(c for c in x if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", x).strip()

for c in ["departamento", "provincia", "distrito"]:
    if c not in df.columns:
        df[c] = ""

# DESAPROBADOS tiene ubicación en una sola columna.
for i, r in df.iterrows():
    if not (r["departamento"] or r["provincia"] or r["distrito"]):
        partes = [x.strip() for x in r.get("ubigeo_dm_original", "").split(" - ")]
        if len(partes) == 3:
            df.at[i, "departamento"] = partes[0]
            df.at[i, "provincia"] = partes[1]
            df.at[i, "distrito"] = partes[2]

ub["clave"] = (
    ub["DEPARTAMENTO"].map(normalizar) + "|" +
    ub["PROVINCIA"].map(normalizar) + "|" +
    ub["DISTRITO"].map(normalizar)
)

df["clave_ubigeo"] = (
    df["departamento"].map(normalizar) + "|" +
    df["provincia"].map(normalizar) + "|" +
    df["distrito"].map(normalizar)
)

mapa = ub.drop_duplicates("clave").set_index("clave")["UBIGEO_INEI"].to_dict()
df["ubigeo_inei"] = df["clave_ubigeo"].map(mapa).fillna("")
df["estado_ubigeo"] = df["ubigeo_inei"].apply(
    lambda x: "COINCIDENCIA_EXACTA" if x else "PENDIENTE_REVISION"
)

df.to_csv(base / "historial_solicitudes_con_ubigeo.csv", index=False, encoding="utf-8-sig")

pendientes = (
    df[df["estado_ubigeo"] == "PENDIENTE_REVISION"]
    [["estado_fuente", "solicitud_id_extraido", "departamento", "provincia", "distrito", "ubigeo_dm_original"]]
    .drop_duplicates()
)
pendientes.to_csv(base / "ubigeos_pendientes_revision.csv", index=False, encoding="utf-8-sig")

print("REGISTROS:", len(df))
print("Coincidencias exactas:", int(df["ubigeo_inei"].ne("").sum()))
print("Pendientes:", int(df["ubigeo_inei"].eq("").sum()))
print("\nPor fuente:")
print(df.groupby("estado_fuente")["estado_ubigeo"].value_counts().to_string())
print("\nArchivos generados:")
print("historial_solicitudes_con_ubigeo.csv")
print("ubigeos_pendientes_revision.csv")
