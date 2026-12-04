import pandas as pd
from pathlib import Path

carpeta = Path("datos/procesados")
entrada = carpeta / "vinculos_expediente_vuf_integrados.csv"
salida = carpeta / "auditoria_vinculos_validos.csv"

df = pd.read_csv(entrada, dtype=str, keep_default_na=False, encoding="utf-8-sig")

marcadores = {"", "-", "--", "---", "N/A", "NA", "NULL", "NONE"}

def valido(valor):
    return str(valor).strip().upper() not in marcadores

df["expediente_valido"] = df["expediente"].apply(valido)
df["vuf_valido"] = df["vuf"].apply(valido)

df["calidad_registro"] = "VINCULO_CON_AMBOS_IDENTIFICADORES"
df.loc[~df["expediente_valido"], "calidad_registro"] = "SIN_EXPEDIENTE"
df.loc[~df["vuf_valido"], "calidad_registro"] = "SIN_VUF"
df.loc[
    ~df["expediente_valido"] & ~df["vuf_valido"],
    "calidad_registro"
] = "SIN_AMBOS_IDENTIFICADORES"

df.to_csv(salida, index=False, encoding="utf-8-sig")

validos = df[
    df["expediente_valido"] & df["vuf_valido"]
]

print("Filas conservadas:", len(df))
print("Vínculos con ambos identificadores:", len(validos))
print("Expedientes distintos:", validos["expediente"].nunique())
print("VUF distintos:", validos["vuf"].nunique())
print("\nClasificación:")
print(df["calidad_registro"].value_counts().to_string())
print("\nArchivo generado:", salida)
