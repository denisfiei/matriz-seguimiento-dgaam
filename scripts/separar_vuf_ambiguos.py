import pandas as pd
import re
from pathlib import Path

base = Path("datos/procesados")
d = pd.read_csv(base/"vuf_recuperados_clasificados.csv", dtype=str).fillna("")

def es_ambiguo(v):
    x = str(v).upper()
    return "SIGED" in x or re.search(r"\d(?:\.\d+)?E[+-]?\d+", x) is not None

d["clasificacion"] = d["vuf"].apply(
    lambda x: "REVISAR_REFERENCIA" if es_ambiguo(x) else "CANDIDATO_VUF"
)

d.to_csv(base/"vuf_recuperados_revision.csv", index=False, encoding="utf-8-sig")

print("VINCULOS POR CLASIFICACION:")
print(d.groupby("clasificacion").size().to_string())

print("\nSOLICITUDES UNICAS POR CLASIFICACION:")
print(d.groupby("clasificacion")["solicitud_numero_recuperada"].nunique().to_string())

print("\nCANDIDATOS NUEVOS:")
n = d[(d["clasificacion"] == "CANDIDATO_VUF") & (~d["existe_en_maestro"].str.lower().isin(["true", "1"]))]
print(n[["solicitud_numero_recuperada", "vuf", "expediente", "tipo_documento", "hoja_auditada"]].drop_duplicates().head(50).to_string(index=False))
